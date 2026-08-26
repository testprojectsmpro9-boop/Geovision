"""RFID tap ingestion and the resulting worker bindings."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter

from location.base import parse_timestamp
from schemas import RFIDEventIn
from services import rfid_service, worker_registry
from vision.types import BindingStatus

logger = logging.getLogger(__name__)

router = APIRouter(tags=["rfid"])


@router.post("/rfid/events")
def rfid_event(event: RFIDEventIn):
    """Attribute one RFID tap to a camera track.

    Returns one of:

    * ``BOUND`` -- collector and track resolved unambiguously
    * ``AMBIGUOUS`` -- several people in the reader zone; nothing bound
    * ``NO_TRACK_IN_READER_ZONE`` -- nobody was standing at the reader
    * ``NO_TRACK_DATA`` -- the camera was not running around that timestamp
    * ``UNKNOWN_RFID`` -- the tag is not assigned to a collector

    Always HTTP 200: an unresolved tap is a real, informative outcome, not a
    transport error, and the reader bridge should record it rather than
    retry it.
    """

    try:
        timestamp = parse_timestamp(event.timestamp)
    except Exception:
        timestamp = time.time()

    result = rfid_service.handle_tap(event.rfid_id, timestamp)
    result["resolved"] = result["status"] == BindingStatus.BOUND
    return result


@router.get("/rfid/zone")
def rfid_zone():
    """The configured evidence zone, so the dashboard can draw it."""

    return {
        "zone": rfid_service.zone.to_dict(),
        "valid": rfid_service.zone.is_valid(),
        "match_window_s": rfid_service.match_window_s,
        "min_overlap": rfid_service.min_overlap,
        "ambiguity_margin": rfid_service.ambiguity_margin,
    }


@router.get("/worker-bindings")
def worker_bindings():
    """Live ``collector_id <-> track_id`` bindings for this session."""

    worker_registry.expire()
    bindings = worker_registry.to_list()
    return {
        "session_id": worker_registry.session_id,
        "count": len(bindings),
        "grace_s": worker_registry.grace_s,
        "bindings": bindings,
    }


@router.delete("/worker-bindings/{collector_id}")
def release_binding(collector_id: str):
    """Manually release a binding, e.g. at end of shift."""

    released = worker_registry.release(collector_id)
    return {"released": released, "collector_id": collector_id}
