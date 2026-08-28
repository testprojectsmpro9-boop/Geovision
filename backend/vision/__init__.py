"""Camera perception and worker identity.

Module map::

    types.py           value objects, stdlib only
    camera.py          frame sources (RealSense, mock)
    detector.py        YOLO person detection + BoT-SORT tracking
    track_history.py   short time-indexed buffer of what was tracked
    rfid_binding.py    RFID tap -> which camera track tapped the reader
    worker_registry.py which tracks are currently authorised workers
    depth_position.py  optional camera-relative XYZ from RealSense depth
    pipeline.py        the capture loop that ties them together

The architectural rule the package exists to enforce: YOLO says "person",
RFID says "who", the evidence zone says "which track". Nobody is a garbage
worker for having been detected first.
"""

from .depth_position import (
    CameraIntrinsics,
    describe_person_depth,
    estimate_camera_position,
)
from .rfid_binding import RFIDBindingService, RFIDEvidenceZone, resolve_tap
from .track_history import TrackHistory
from .types import (
    BindingResolution,
    BindingStatus,
    PersonDetection,
    TrackCandidate,
    TrackSnapshot,
    WorkerBinding,
)
from .worker_registry import WorkerRegistry

__all__ = [
    "CameraIntrinsics",
    "describe_person_depth",
    "estimate_camera_position",
    "RFIDBindingService",
    "RFIDEvidenceZone",
    "resolve_tap",
    "TrackHistory",
    "BindingResolution",
    "BindingStatus",
    "PersonDetection",
    "TrackCandidate",
    "TrackSnapshot",
    "WorkerBinding",
    "WorkerRegistry",
]
