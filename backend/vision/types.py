"""Shared value objects for the vision subsystem.

Kept free of numpy, OpenCV, ultralytics and pyrealsense2 so that the
identity logic can be imported and tested with nothing installed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

BBox = Tuple[int, int, int, int]  # x1, y1, x2, y2 in image coordinates


@dataclass(frozen=True)
class PersonDetection:
    """One person in one frame.

    YOLO answers *only* "this is a person". It does not, and must not,
    decide that a person is a garbage worker -- that comes from RFID.
    """

    track_id: Optional[int]
    bbox: BBox
    confidence: float

    @property
    def area(self) -> float:
        x1, y1, x2, y2 = self.bbox
        return max(0, x2 - x1) * max(0, y2 - y1)

    def bottom_center(self) -> Tuple[float, float]:
        """Representative ground-contact point: ``u = (x1+x2)/2, v = y2``."""

        x1, _y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2.0, float(y2))

    def to_dict(self) -> dict:
        return {
            "track_id": self.track_id,
            "bbox": list(self.bbox),
            "detection_confidence": round(self.confidence, 3),
        }


@dataclass(frozen=True)
class TrackSnapshot:
    """Every person the tracker reported in a single frame, with a timestamp.

    An RFID tap arrives with its own timestamp and has to be matched against
    what the camera saw *around* that moment, so frames must be retained
    rather than only the latest one.
    """

    timestamp: float
    detections: Sequence[PersonDetection] = field(default_factory=tuple)


@dataclass
class WorkerBinding:
    """A resolved ``collector_id <-> track_id`` association."""

    collector_id: str
    rfid_id: str
    track_id: int
    session_id: str
    event_timestamp: float
    bound_at: float
    last_seen: float
    confidence: float
    status: str = "BOUND"

    def to_dict(self) -> dict:
        return {
            "collector_id": self.collector_id,
            "rfid_id": self.rfid_id,
            "track_id": self.track_id,
            "session_id": self.session_id,
            "event_timestamp": self.event_timestamp,
            "bound_at": self.bound_at,
            "last_seen": self.last_seen,
            "identity_confidence": round(self.confidence, 3),
            "status": self.status,
        }


class BindingStatus:
    """Outcomes of an RFID tap resolution. Never guess between them."""

    BOUND = "BOUND"
    AMBIGUOUS = "AMBIGUOUS"
    NO_TRACK_IN_READER_ZONE = "NO_TRACK_IN_READER_ZONE"
    NO_TRACK_DATA = "NO_TRACK_DATA"
    UNKNOWN_RFID = "UNKNOWN_RFID"
    EXPIRED = "EXPIRED"


@dataclass
class TrackCandidate:
    """A track considered for an RFID tap, with its evidence-zone overlap."""

    track_id: int
    overlap: float
    bbox: BBox

    def to_dict(self) -> dict:
        return {
            "track_id": self.track_id,
            "zone_overlap": round(self.overlap, 3),
            "bbox": list(self.bbox),
        }


@dataclass
class BindingResolution:
    """Result of trying to attribute one RFID tap to one camera track."""

    status: str
    track_id: Optional[int] = None
    confidence: float = 0.0
    candidates: List[TrackCandidate] = field(default_factory=list)
    reason: str = ""

    @property
    def candidate_track_ids(self) -> List[int]:
        return [candidate.track_id for candidate in self.candidates]

    def to_dict(self) -> dict:
        payload = {
            "status": self.status,
            "track_id": self.track_id,
            "confidence": round(self.confidence, 3),
            "candidate_track_ids": self.candidate_track_ids,
            "candidates": [candidate.to_dict() for candidate in self.candidates],
        }
        if self.reason:
            payload["reason"] = self.reason
        return payload
