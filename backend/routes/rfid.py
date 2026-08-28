"""RFID tap ingestion, worker binding, and the resulting WASTRAQ events.

Current support level, stated plainly: **there is no RFID reader driver in
this repository.** Nothing here reads a serial port, a USB HID device or an
MQTT topic. Taps arrive as HTTP POSTs from whatever bridges the physical
reader. ``/integration/status`` reports ``rfid_available: false`` and
``rfid_mode: API_INGEST_ONLY`` so no one mistakes this for hardware
acquisition -- when a real reader is wired in, it posts to the same endpoint
and nothing below changes.
"""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter

import config
from integration import rfid_tap_event, worker_track_bound_event
from location.base import parse_timestamp
from schemas import RFIDEventIn
from services import (
    clip_buffer,
    integration_state,
    publisher,
    rfid_service,
    worker_registry,
)
from vision.types import BindingStatus

logger = logging.getLogger(__name__)

router = APIRouter(tags=["rfid"])


def _publish_evidence_ready(clip) -> None:
    """Callback fired once a clip file exists. Runs on the evidence thread."""

    if clip.status != "READY" or not clip.file_path:
        logger.info(
            "Evidence clip %s finished as %s; nothing published",
            clip.clip_id,
            clip.status,
        )
        return

    from integration import evidence_ready_event

    publisher.publish(
        evidence_ready_event(
            source_id=config.SOURCE_ID,
            clip_id=clip.clip_id,
            file_path=clip.file_path,
            start_time=clip.start_time,
            end_time=clip.end_time,
            track_id=clip.track_id,
            rfid_event_id=clip.rfid_event_id,
            frame_count=clip.frame_count,
            session_id=clip.session_id,
        )
    )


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

    Every outcome is forwarded to WASTRAQ as an ``RFID_TAP`` event --
    including the unresolved ones, with ``track_id: null`` and the candidate
    list attached. Ambiguity is data WASTRAQ needs, not a problem to hide.
    """

    try:
        timestamp = parse_timestamp(event.timestamp)
    except Exception:
        timestamp = time.time()

    result = rfid_service.handle_tap(event.uid, timestamp)
    bound = result["status"] == BindingStatus.BOUND
    result["resolved"] = bound

    # --- outbound: the tap itself ---------------------------------------
    tap_event = rfid_tap_event(
        source_id=config.RFID_SOURCE_ID,
        rfid_uid=event.uid,
        collector_id=result.get("collector_id"),
        track_id=result.get("track_id"),
        status=result["status"],
        timestamp=timestamp,
        candidate_track_ids=result.get("candidate_track_ids"),
        confidence=result.get("confidence", 0.0),
        session_id=worker_registry.session_id,
        reason=result.get("reason", ""),
    )
    publisher.publish(tap_event)
    integration_state.record_rfid(
        tap_event["event_id"], result["status"], when=timestamp
    )
    result["event_id"] = tap_event["event_id"]

    if not bound:
        return result

    # --- outbound: the binding it produced -------------------------------
    publisher.publish(
        worker_track_bound_event(
            source_id=config.SOURCE_ID,
            collector_id=result["collector_id"],
            rfid_uid=event.uid,
            track_id=result["track_id"],
            confidence=result.get("confidence", 0.0),
            session_id=result.get("session_id", worker_registry.session_id),
            timestamp=timestamp,
            rfid_event_id=tap_event["event_id"],
        )
    )

    # --- evidence --------------------------------------------------------
    if config.EVIDENCE_AUTO_ON_RFID:
        clip = clip_buffer.request_clip(
            trigger_time=timestamp,
            track_id=result["track_id"],
            rfid_event_id=tap_event["event_id"],
            session_id=worker_registry.session_id,
            on_ready=_publish_evidence_ready,
        )
        result["evidence"] = clip.to_dict()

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
