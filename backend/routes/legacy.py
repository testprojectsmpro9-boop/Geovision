"""LEGACY / DEMO-ONLY endpoints.

``/frames``, ``/latest_detection`` and ``/detection/not-segregated`` are the
original proximity-based demo flow. They are kept because the existing
dashboard calls them, and quarantined here so it is obvious that nothing in
the worker-tracking pipeline depends on them.

Authoritative property association is WASTRAQ's, using surveyed PostGIS
geometry. Do not extend these.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException

from database import DatabaseUnavailable, db_cursor
from legacy_property_match import (
    SEARCH_RADIUS_M,
    legacy_confirmation,
    nearby_properties,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["legacy"])

_LEGACY_NOTE = (
    "LEGACY demo endpoint. Proximity matching is not authoritative WASTRAQ "
    "property association."
)


@router.get("/frames")
def get_frames():
    try:
        with db_cursor() as cursor:
            cursor.execute(
                """
                SELECT f.frame_id, f.image_name, f.image_path, f.capture_time,
                       d.property_id,
                       p.property_name AS property_label,
                       p.owner_name,
                       p.email,
                       p.phone_number,
                       COALESCE(p.latitude, f.latitude) AS latitude,
                       COALESCE(p.longitude, f.longitude) AS longitude,
                       f.altitude, f.processed,
                       -- NULL means nobody reported on this detection; it is
                       -- not evidence of segregation. Display only: the
                       -- stored value stays NULL.
                       COALESCE(d.status, 'Not Assessed') AS segregation_status,
                       d.detection_id
                FROM camera_frames f
                LEFT JOIN LATERAL (
                    SELECT detection_id, property_id, status, confidence
                    FROM detections
                    WHERE frame_id = f.frame_id
                    ORDER BY confidence DESC
                    LIMIT 1
                ) d ON TRUE
                LEFT JOIN properties p
                    ON p.property_id = d.property_id
                ORDER BY f.frame_id DESC
                """
            )
            rows = cursor.fetchall()
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("FRAMES ERROR: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return [
        {
            "frame_id": row[0],
            "image_name": row[1],
            "image_path": row[2],
            "capture_time": str(row[3]),
            "property_id": row[4],
            "property_label": row[5],
            "owner_name": row[6],
            "email": row[7],
            "phone_number": row[8],
            "latitude": row[9],
            "longitude": row[10],
            "altitude": row[11],
            "processed": row[12],
            "segregation_status": row[13],
            "detection_id": row[14],
        }
        for row in rows
    ]


@router.get("/latest_detection")
def latest_detection():
    """Latest stored frame plus nearby property candidates. Legacy."""

    try:
        with db_cursor() as cursor:
            cursor.execute(
                """
                SELECT frame_id, image_name, image_path, capture_time,
                       latitude, longitude, altitude
                FROM camera_frames
                WHERE latitude IS NOT NULL AND longitude IS NOT NULL
                ORDER BY frame_id DESC
                LIMIT 1
                """
            )
            frame = cursor.fetchone()
            if frame is None:
                return {}

            (
                frame_id,
                image_name,
                image_path,
                capture_time,
                latitude,
                longitude,
                altitude,
            ) = frame

            cursor.execute(
                """
                SELECT latitude, longitude
                FROM camera_frames
                WHERE latitude IS NOT NULL AND longitude IS NOT NULL
                ORDER BY frame_id DESC
                LIMIT 5
                """
            )
            readings = cursor.fetchall()

        if readings:
            latitudes = sorted(row[0] for row in readings)
            longitudes = sorted(row[1] for row in readings)
            latitude = latitudes[len(latitudes) // 2]
            longitude = longitudes[len(longitudes) // 2]

        candidates = nearby_properties(latitude, longitude)
        confirmation = legacy_confirmation.observe(candidates)

    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("LATEST DETECTION ERROR: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "frame_id": frame_id,
        "image_name": image_name,
        "image_path": image_path,
        "capture_time": str(capture_time),
        "gps": {
            "latitude": latitude,
            "longitude": longitude,
            "altitude": altitude,
            "smoothed": True,
            "samples": len(readings),
        },
        "building_detected": True,
        "search_radius": SEARCH_RADIUS_M,
        "candidates": candidates,
        "confirmation": confirmation,
        "note": _LEGACY_NOTE,
    }


@router.post("/detection/not-segregated")
def mark_not_segregated(
    frame_id: Optional[int] = None,
    property_id: Optional[int] = None,
    detection_id: Optional[int] = None,
):
    """Flag one detection as Not Segregated. Only ``status`` changes.

    * ``detection_id`` -- exact: updates that one detection row. Used for a
      house selected on the live view, where one frame may show several
      houses. ``frame_id``/``property_id`` may be passed alongside and must
      then match the row.
    * ``frame_id`` + ``property_id`` -- the original contract, unchanged.

    Either way the detection must already be linked to a property: an
    unmatched detection (property_id NULL) is refused with 409 rather than
    given a status against no property. property_id is never written here.
    """

    if detection_id is None and (frame_id is None or property_id is None):
        raise HTTPException(
            status_code=422,
            detail="Provide detection_id, or both frame_id and property_id.",
        )

    try:
        with db_cursor(commit=True) as cursor:
            if detection_id is not None:
                cursor.execute(
                    """
                    UPDATE detections
                    SET status = 'Not Segregated'
                    WHERE detection_id = %s
                      AND property_id IS NOT NULL
                      AND (%s::int IS NULL OR frame_id = %s)
                      AND (%s::int IS NULL OR property_id = %s)
                    RETURNING frame_id, property_id, status, detection_id
                    """,
                    (detection_id, frame_id, frame_id, property_id, property_id),
                )
                updated = cursor.fetchone()
                if updated is None:
                    cursor.execute(
                        "SELECT frame_id, property_id FROM detections "
                        "WHERE detection_id = %s",
                        (detection_id,),
                    )
                    existing = cursor.fetchone()
                    if existing is not None and existing[1] is None:
                        raise HTTPException(
                            status_code=409,
                            detail=(
                                f"Detection {detection_id} is unmatched (no "
                                "property_id); its status is not recorded "
                                "until it is linked to a real property."
                            ),
                        )
                    raise HTTPException(
                        status_code=404,
                        detail=f"No matching detection {detection_id}",
                    )
            else:
                cursor.execute(
                    """
                    UPDATE detections
                    SET status = 'Not Segregated'
                    WHERE frame_id = %s AND property_id = %s
                    RETURNING frame_id, property_id, status, detection_id
                    """,
                    (frame_id, property_id),
                )
                updated = cursor.fetchone()
                if updated is None:
                    raise HTTPException(
                        status_code=404,
                        detail=(
                            f"No detection found for frame {frame_id} "
                            f"and property {property_id}"
                        ),
                    )
    except HTTPException:
        raise
    except DatabaseUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.error("STATUS UPDATE ERROR: %s", exc)
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "success": True,
        "frame_id": updated[0],
        "property_id": updated[1],
        "status": updated[2],
        "detection_id": updated[3],
    }
