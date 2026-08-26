"""The capture loop: frames in, worker observations out.

Flow per frame::

    frame -> YOLO detects every person
          -> BoT-SORT tracks every person
          -> registry says which tracks are bound to a collector
          -> optional depth gives camera-relative XYZ
          -> location provider gives a coarse fix
          -> observation

Pedestrians are never hidden. They appear with
``is_authorized_picker: false`` and ``collector_id: null``. Only tracks with
a live RFID binding are authorised, and downstream collection logic is the
only consumer that should filter on that flag.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import List, Optional

from .camera import CameraUnavailable, FrameSource, build_source
from .depth_position import estimate_camera_position
from .detector import PersonCropWriter, PersonDetector
from .track_history import TrackHistory
from .types import PersonDetection
from .worker_registry import WorkerRegistry

logger = logging.getLogger(__name__)


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


class VisionPipeline:
    """Owns the camera thread and the current view of tracked people."""

    def __init__(
        self,
        settings,
        registry: WorkerRegistry,
        history: TrackHistory,
        location_service=None,
    ) -> None:
        self.settings = settings
        self.registry = registry
        self.history = history
        self.location_service = location_service

        self.source: Optional[FrameSource] = None
        self.detector = PersonDetector(
            model_path=settings.YOLO_MODEL,
            confidence=settings.YOLO_CONFIDENCE,
            tracker=settings.TRACKER_CONFIG,
        )
        self.crop_writer = PersonCropWriter(
            directory=settings.PERSON_CROP_DIR,
            interval_s=settings.PERSON_CROP_INTERVAL_S,
            min_confidence=settings.PERSON_CROP_MIN_CONFIDENCE,
            max_per_id=settings.PERSON_CROP_MAX_PER_ID,
            enabled=settings.SAVE_PERSON_CROPS,
        )

        self.running = False
        self.recording = False
        self.last_error: Optional[str] = None

        self._thread: Optional[threading.Thread] = None
        self._frame_lock = threading.Lock()
        self._latest_annotated = None
        self._latest_depth = None
        self._observations: List[dict] = []

        self.frames_processed = 0
        self.fps = 0.0
        self.started_at: Optional[float] = None

    # -- lifecycle --------------------------------------------------------

    @property
    def camera_connected(self) -> bool:
        return self.source is not None and self.source.is_open

    @property
    def depth_available(self) -> bool:
        return bool(
            self.settings.DEPTH_ENABLED
            and self.source is not None
            and self.source.depth_scale
            and self.source.intrinsics
        )

    def connect(self) -> dict:
        """Open the frame source. Raises :class:`CameraUnavailable` on failure."""

        if self.camera_connected:
            return self.describe_camera()

        self.source = build_source(
            backend=self.settings.CAMERA_BACKEND,
            width=self.settings.CAMERA_WIDTH,
            height=self.settings.CAMERA_HEIGHT,
            fps=self.settings.CAMERA_FPS,
            serial=self.settings.VISION_SERIAL,
            enable_color=self.settings.ENABLE_COLOR,
            enable_depth=self.settings.ENABLE_DEPTH,
            frame_timeout_ms=self.settings.FRAME_TIMEOUT_MS,
        )
        try:
            self.source.open()
            self.last_error = None
        except CameraUnavailable as exc:
            self.last_error = str(exc)
            self.source = None
            raise

        return self.describe_camera()

    def start(self) -> str:
        """Begin capture. Starts a fresh identity session.

        Track ids and worker bindings are invalidated together: BoT-SORT
        renumbers on restart, so a binding from the previous run would point
        at a different human.
        """

        if self.running:
            return self.registry.session_id

        if not self.camera_connected:
            self.connect()

        session_id = self.registry.start_session()
        self.detector.reset_tracker()
        self.history.clear()

        self.running = True
        self.recording = True
        self.frames_processed = 0
        self.started_at = time.time()

        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        logger.info("Capture started (session %s)", session_id)
        return session_id

    def stop(self) -> None:
        if not self.running:
            self.recording = False
            return
        self.running = False
        self.recording = False
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=3)
        self._thread = None
        self.fps = 0.0
        self.started_at = None
        logger.info("Capture stopped")

    def disconnect(self) -> None:
        self.stop()
        if self.source is not None:
            self.source.close()
        self.source = None
        with self._frame_lock:
            self._latest_annotated = None
            self._latest_depth = None
            self._observations = []

    # -- capture loop -----------------------------------------------------

    def _loop(self) -> None:
        previous = time.time()
        while self.running:
            try:
                color, depth = self.source.read()
                if color is None:
                    time.sleep(0.01)
                    continue

                now = time.time()
                annotated, detections = self.detector.detect(color)

                # Identity bookkeeping. touch() first so a track seen this
                # frame is not expired by the very next call.
                self.registry.touch(
                    [d.track_id for d in detections if d.track_id is not None],
                    now=now,
                )
                self.registry.expire(now=now)

                self.history.add(now, detections)
                self.crop_writer.maybe_save(color, detections, now=now)

                observations = self._build_observations(detections, depth, now)

                with self._frame_lock:
                    self._latest_annotated = annotated
                    self._latest_depth = depth
                    self._observations = observations

                self.frames_processed += 1

                if now > previous:
                    self.fps = round(1.0 / (now - previous), 2)
                previous = now

                if self.settings.VERBOSE_FRAME_LOGGING:
                    logger.debug(
                        "frame %d: %d person(s), %d authorised",
                        self.frames_processed,
                        len(observations),
                        sum(1 for o in observations if o["is_authorized_picker"]),
                    )

            except Exception as exc:
                self.last_error = repr(exc)
                logger.exception("Capture loop error: %s", exc)
                break

        logger.info("Capture thread exited")

    # -- observations -----------------------------------------------------

    def _build_observations(
        self,
        detections: List[PersonDetection],
        depth_image,
        now: float,
    ) -> List[dict]:
        session_id = self.registry.session_id
        location = None
        if self.location_service is not None:
            fix = self.location_service.current_fix()
            location = fix.to_dict() if fix else None

        intrinsics = self.source.intrinsics if self.source else None
        depth_scale = self.source.depth_scale if self.source else None

        observations: List[dict] = []
        for detection in detections:
            binding = self.registry.binding_for_track(detection.track_id, now=now)

            camera_position = None
            if self.settings.DEPTH_ENABLED:
                camera_position = estimate_camera_position(
                    bbox=detection.bbox,
                    depth_image=depth_image,
                    intrinsics=intrinsics,
                    depth_scale=depth_scale,
                    patch_radius=self.settings.DEPTH_PATCH_RADIUS,
                    min_m=self.settings.DEPTH_MIN_M,
                    max_m=self.settings.DEPTH_MAX_M,
                )

            observations.append(
                {
                    "session_id": session_id,
                    "timestamp": _iso(now),
                    "track_id": detection.track_id,
                    "bbox": list(detection.bbox),
                    "detection_confidence": round(detection.confidence, 3),
                    "is_authorized_picker": binding is not None,
                    "collector_id": binding.collector_id if binding else None,
                    "rfid_id": binding.rfid_id if binding else None,
                    "identity_confidence": binding.confidence if binding else None,
                    "camera_position_m": camera_position,
                    "location": location,
                }
            )

        return observations

    # -- accessors --------------------------------------------------------

    def observations(self) -> List[dict]:
        with self._frame_lock:
            return list(self._observations)

    def people(self) -> List[dict]:
        """Compact per-track view for the dashboard."""

        return [
            {
                "track_id": o["track_id"],
                "bbox": o["bbox"],
                "detection_confidence": o["detection_confidence"],
                "is_authorized_picker": o["is_authorized_picker"],
                "collector_id": o["collector_id"],
                "identity_confidence": o["identity_confidence"],
                "camera_position_m": o["camera_position_m"],
            }
            for o in self.observations()
        ]

    def jpeg_frame(self) -> Optional[bytes]:
        with self._frame_lock:
            frame = self._latest_annotated
        if frame is None:
            return None
        try:
            import cv2
        except Exception:  # pragma: no cover
            return None
        ok, buffer = cv2.imencode(".jpg", frame)
        return buffer.tobytes() if ok else None

    def describe_camera(self) -> dict:
        base = self.source.describe() if self.source else {
            "backend": self.settings.CAMERA_BACKEND,
            "open": False,
        }
        base["depth_available"] = self.depth_available
        base["last_error"] = self.last_error
        return base

    def stats(self) -> dict:
        duration = "00:00:00"
        if self.running and self.started_at:
            elapsed = int(time.time() - self.started_at)
            duration = (
                f"{elapsed // 3600:02}:"
                f"{(elapsed % 3600) // 60:02}:"
                f"{elapsed % 60:02}"
            )

        observations = self.observations()
        return {
            "camera": self.camera_connected,
            "recording": self.recording,
            "running": self.running,
            "fps": self.fps,
            "frames": self.frames_processed,
            "duration": duration,
            "resolution": f"{self.settings.CAMERA_WIDTH}x{self.settings.CAMERA_HEIGHT}",
            "people": len(observations),
            "authorized_pickers": sum(
                1 for o in observations if o["is_authorized_picker"]
            ),
            "session_id": self.registry.session_id,
            "backend": self.settings.CAMERA_BACKEND,
            "depth_available": self.depth_available,
            "detector_loaded": self.detector.loaded,
            "detector_error": self.detector.load_error,
            "last_error": self.last_error,
        }
