"""Original GeoVision building/property detection demo pipeline."""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Optional

import cv2

from vision.camera import CameraUnavailable, build_source
from vision.building_detector import BuildingDetector

logger = logging.getLogger(__name__)


class DemoBuildingPipeline:
    """Camera pipeline for the original GeoVision building demo.

    This is intentionally separate from the WASTRAQ collector pipeline.
    """

    def __init__(self, settings, location_service=None, persister=None):
        self.settings = settings
        self.location_service = location_service
        # Optional; decides which detections become /frames records. Injected
        # so this vision module never imports the database layer.
        self.persister = persister

        model_path = getattr(
            settings,
            "DEMO_MODEL",
            str(
                Path(__file__).resolve().parents[1]
                / "models"
                / "house_segmentation.pt"
            ),
        )

        confidence = float(
            getattr(settings, "DEMO_CONFIDENCE", 0.25)
        )

        self.detector = BuildingDetector(
            model_path=model_path,
            confidence=confidence,
        )

        self.source = None

        self.camera_connected = False
        self.running = False

        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

        self._latest_annotated = None
        self._latest_detections = []

        self._frame_count = 0
        self._start_time = None

    # ------------------------------------------------------------------
    # Camera lifecycle
    # ------------------------------------------------------------------

    def connect(self):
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
        except Exception:
            self.source = None
            raise

        self.camera_connected = True

        logger.info("Demo camera connected")

        return self.describe_camera()

    def disconnect(self):
        self.stop()

        if self.source is not None:
            try:
                self.source.close()
            except Exception:
                logger.exception("Error stopping demo camera")

        self.source = None
        self.camera_connected = False

        logger.info("Demo camera disconnected")

    def start(self):
        if not self.camera_connected:
            self.connect()

        if self.running:
            return self.session_id

        self.detector.load()

        self.running = True
        self._frame_count = 0
        self._start_time = time.time()

        self._thread = threading.Thread(
            target=self._loop,
            name="demo-building-pipeline",
            daemon=True,
        )
        self._thread.start()

        logger.info("Demo building pipeline started")

        return self.session_id

    def stop(self):
        self.running = False

        thread = self._thread

        if thread and thread.is_alive():
            thread.join(timeout=2.0)

        self._thread = None

        logger.info("Demo building pipeline stopped")

    # ------------------------------------------------------------------
    # Capture loop
    # ------------------------------------------------------------------

    def _loop(self):
        while self.running:
            try:
                if self.source is None:
                    time.sleep(0.05)
                    continue

                color, depth = self.source.read()

                if color is None:
                    time.sleep(0.03)
                    continue

                annotated, detections = self.detector.detect(color)

                with self._lock:
                    self._latest_annotated = annotated
                    self._latest_detections = detections
                    self._frame_count += 1

                if self.persister is not None:
                    try:
                        self.persister.observe(annotated, detections)
                    except Exception:
                        logger.exception("Demo persistence observe failed")

            except Exception:
                logger.exception("Demo pipeline frame error")
                time.sleep(0.1)

    # ------------------------------------------------------------------
    # Stream
    # ------------------------------------------------------------------

    def jpeg_frame(self):
        with self._lock:
            frame = self._latest_annotated

            if frame is None:
                return None

            ok, encoded = cv2.imencode(
                ".jpg",
                frame,
                [cv2.IMWRITE_JPEG_QUALITY, 85],
            )

            if not ok:
                return None

            return encoded.tobytes()

    # ------------------------------------------------------------------
    # Detection information
    # ------------------------------------------------------------------

    def detections(self):
        """Latest boxes. With a persister, each box also carries the record
        its sighting was stored as (detection_id, frame_id, property_id,
        property_label -- None until stored, property fields None when
        unmatched), so the operator can act on exactly that record."""

        with self._lock:
            boxes = [
                {
                    "class_id": detection.class_id,
                    "class_name": detection.class_name,
                    "confidence": detection.confidence,
                    "bbox": list(detection.bbox),
                }
                for detection in self._latest_detections
            ]

        if self.persister is not None and hasattr(self.persister, "annotate"):
            boxes = self.persister.annotate(boxes)
        return boxes

    def frame_size(self):
        """[width, height] of the frame the boxes refer to, or None."""

        with self._lock:
            frame = self._latest_annotated
        if frame is None or not hasattr(frame, "shape"):
            return None
        return [int(frame.shape[1]), int(frame.shape[0])]

    def latest_detection(self):
        detections = self.detections()

        if not detections:
            return None

        return max(
            detections,
            key=lambda item: item["confidence"],
        )

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    @property
    def session_id(self):
        return (
            f"demo-{int(self._start_time)}"
            if self._start_time
            else None
        )

    @property
    def depth_available(self):
        return bool(
            self.source is not None
            and getattr(self.source, "depth_available", False)
        )

    def stats(self):
        elapsed = 0.001

        if self._start_time:
            elapsed = max(
                time.time() - self._start_time,
                0.001,
            )

        return {
            "mode": "building_demo",
            "camera_connected": self.camera_connected,
            "running": self.running,
            "frames": self._frame_count,
            "fps": round(self._frame_count / elapsed, 2),
            "detections": self.detections(),
            "latest_detection": self.latest_detection(),
            # bbox coordinates are in this frame's pixel space.
            "frame_size": self.frame_size(),
            "model": str(self.detector.model_path),
            "confidence": self.detector.confidence,
            "persistence": (
                self.persister.describe()
                if self.persister is not None
                else None
            ),
        }

    def describe_camera(self):
        if self.source is None:
            return {
                "connected": False,
                "backend": None,
            }

        try:
            description = self.source.describe()
        except Exception:
            description = {}

        if not isinstance(description, dict):
            description = {}

        description["connected"] = self.camera_connected
        description["mode"] = "building_demo"

        return description