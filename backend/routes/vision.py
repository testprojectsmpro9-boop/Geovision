"""Camera lifecycle, tracked people, worker observations, MJPEG stream."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from services import pipeline, worker_registry
from stream import video_stream
from vision.camera import CameraUnavailable

logger = logging.getLogger(__name__)

router = APIRouter(tags=["vision"])


@router.post("/connect")
def connect():
    """Open the camera. Reports the negotiated profile on success."""

    try:
        camera = pipeline.connect()
    except CameraUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"camera": pipeline.camera_connected, "detail": camera}


@router.post("/start")
def start():
    """Begin capture under a fresh identity session."""

    try:
        session_id = pipeline.start()
    except CameraUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"recording": True, "session_id": session_id}


@router.post("/stop")
def stop():
    pipeline.stop()
    return {"recording": False}


@router.post("/disconnect")
def disconnect():
    pipeline.disconnect()
    return {"camera": False}


@router.get("/stats")
def stats():
    return pipeline.stats()


@router.get("/people")
def people():
    """Every tracked person, authorised or not.

    Pedestrians are included with ``is_authorized_picker: false``. Filtering
    them out is the caller's decision, not the pipeline's.
    """

    tracked = pipeline.people()
    return {
        "session_id": worker_registry.session_id,
        "count": len(tracked),
        "authorized_count": sum(1 for p in tracked if p["is_authorized_picker"]),
        "people": tracked,
    }


@router.get("/observations")
def observations():
    """Full worker observations, shaped for ingestion by WASTRAQ."""

    return {
        "session_id": worker_registry.session_id,
        "observations": pipeline.observations(),
    }


@router.get("/video_feed")
def video_feed():
    return video_stream.response()


@router.get("/camera")
def camera():
    return pipeline.describe_camera()
