"""Persist meaningful demo house/property detections into the /frames flow.

The demo building pipeline detects every frame; this module decides which of
those detections deserve a database record and writes it into the existing
tables -- nothing new:

    camera_frames  one row per persisted house sighting (image saved to
                   captured_frames)
    detections     exactly one row per camera_frames row, linking it to a
                   property; status NULL, which GET /frames reports as
                   "Not Assessed"
    properties     read only -- a detected class name is matched against
                   properties.property_name; no property is ever created

Every house visible in a frame is handled independently. Two houses seen in
the same camera frame become two camera_frames + detections pairs sharing a
capture time, so frame_id and detection_id stay 1:1 and GET /frames (one row
per frame) shows each house on its own -- they are never collapsed into one
frame-level status.

Persistence rules, deliberately simple, applied per class:

* Take the highest-confidence box of each property class in the frame. The
  generic "Building" class names no property, so it is only used when
  ``persist_building`` is on and nothing more specific was detected.
* Require ``min_confidence`` and the class on ``min_consecutive`` processed
  frames in a row, so one spurious frame does not become a record.
* Deduplicate per class: a class is not persisted again until it has gone
  unseen for ``debounce_s``. A property that stays in view produces one row,
  not one row every few seconds.

While a class stays in view, its live boxes are tied to the record written
for that sighting (see ``annotate``), which is what lets the operator select
one box and change exactly that record.

Location comes from the existing LocationService. Only a fresh fix is used,
and a MOCK fix only when mock location was chosen explicitly -- otherwise the
coordinates are NULL rather than invented. Nothing here measures altitude.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional, Sequence

from location.base import SOURCE_MOCK

logger = logging.getLogger(__name__)

GENERIC_CLASS = "building"

#: URL prefix of the static mount in app.py; image_path is stored under it so
#: the frontend's ``${API_BASE}/${image_path}`` resolves directly.
STATIC_PREFIX = "captured_frames"

_RESOLVE_PROPERTY_SQL = """
    SELECT property_id, property_name
    FROM properties
    WHERE LOWER(property_name) = LOWER(%s)
    ORDER BY property_id
    LIMIT 1
"""

_INSERT_FRAME_SQL = """
    INSERT INTO camera_frames
        (image_name, image_path, capture_time,
         latitude, longitude, altitude, processed)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    RETURNING frame_id
"""

# status is left NULL on purpose: GET /frames reports it as "Not Assessed".
_INSERT_DETECTION_SQL = """
    INSERT INTO detections (frame_id, property_id, confidence, status)
    VALUES (%s, %s, %s, NULL)
    RETURNING detection_id
"""


def is_generic(class_name: str) -> bool:
    return (class_name or "").strip().lower() == GENERIC_CLASS


def class_key(class_name: str) -> str:
    return (class_name or "").strip().lower()


def select_detections(detections: Sequence, include_building: bool = False) -> list:
    """The highest-confidence box of each property class, best first.

    "Building" is considered only when ``include_building`` is set and no
    property-specific class was detected.
    """

    specific = [d for d in detections if not is_generic(d.class_name)]
    pool = specific or (list(detections) if include_building else [])

    best: dict = {}
    for detection in pool:
        key = class_key(detection.class_name)
        if key not in best or detection.confidence > best[key].confidence:
            best[key] = detection
    return sorted(best.values(), key=lambda d: d.confidence, reverse=True)


def select_detection(detections: Sequence, include_building: bool = False):
    """Highest-confidence property-class detection, or ``None``."""

    chosen = select_detections(detections, include_building)
    return chosen[0] if chosen else None


def _safe_name(class_name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "_", class_name or "unknown").strip("_") or "unknown"


class DemoDetectionPersister:
    """Throttles demo detections into camera_frames + detections rows."""

    def __init__(
        self,
        frames_dir: Path,
        cursor_factory: Callable,
        location_service=None,
        allow_mock_location: bool = False,
        min_confidence: float = 0.40,
        min_consecutive: int = 2,
        debounce_s: float = 10.0,
        persist_building: bool = False,
        jpeg_quality: int = 90,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = datetime.now,
        executor=None,
    ) -> None:
        self.frames_dir = Path(frames_dir)
        self.cursor_factory = cursor_factory
        self.location_service = location_service
        self.allow_mock_location = allow_mock_location
        self.min_confidence = min_confidence
        self.min_consecutive = max(1, int(min_consecutive))
        self.debounce_s = debounce_s
        self.persist_building = persist_building
        self.jpeg_quality = jpeg_quality
        self._clock = clock
        self._now = now
        self._executor = executor

        self._lock = threading.Lock()
        # class key -> consecutive processed frames it has been seen on
        self._streaks: dict = {}
        # class key -> last time it was seen at persistable confidence
        self._last_seen: dict = {}
        # class keys whose sighting has been (or is being) persisted
        self._active: set = set()
        # class key -> the record written for its current sighting
        self._sightings: dict = {}

        self.persisted = 0
        self.last_result: Optional[dict] = None
        self.last_error: Optional[str] = None

    # ------------------------------------------------------------------
    # Per-frame decision (called from the capture loop; must stay cheap)
    # ------------------------------------------------------------------

    def observe(
        self,
        frame,
        detections: Sequence,
        when: Optional[datetime] = None,
        image_name: Optional[str] = None,
    ):
        """Decide which houses in this frame are persisted.

        Returns one future per house handed to the writer (an empty list when
        nothing is persisted). Never touches the database or disk itself; the
        writes go to a single background worker so detection FPS is
        unaffected. ``when`` and ``image_name`` are for replaying
        already-captured photos (see import_captured_frames); the live loop
        passes neither.
        """

        candidates = [
            d for d in select_detections(detections, self.persist_building)
            if d.confidence >= self.min_confidence
        ]
        now = self._clock()
        ready = []

        with self._lock:
            self._expire(now)

            seen = set()
            for candidate in candidates:
                key = class_key(candidate.class_name)
                seen.add(key)
                self._streaks[key] = self._streaks.get(key, 0) + 1
                self._last_seen[key] = now

                if key in self._active or self._streaks[key] < self.min_consecutive:
                    continue
                self._active.add(key)
                ready.append(candidate)

            # A class missing from this frame starts its streak again.
            for key in list(self._streaks):
                if key not in seen:
                    del self._streaks[key]

        if not ready:
            return []

        when = when or self._now()
        if image_name is None and hasattr(frame, "copy"):
            frame = frame.copy()
        return [self._submit(frame, d, when, image_name) for d in ready]

    def _expire(self, now: float) -> None:
        for key in list(self._active):
            if now - self._last_seen.get(key, 0.0) > self.debounce_s:
                self._active.discard(key)
                self._sightings.pop(key, None)

    # ------------------------------------------------------------------
    # Live box <-> persisted record
    # ------------------------------------------------------------------

    def annotate(self, detections: Sequence[dict]) -> list:
        """Attach the persisted record of the current sighting to live boxes.

        Adds ``detection_id``, ``frame_id``, ``property_id`` and
        ``property_label``: all ``None`` until the sighting has been written,
        and ``property_id``/``property_label`` stay ``None`` for an unmatched
        class. Nothing is inferred from the class itself.
        """

        with self._lock:
            sightings = dict(self._sightings)

        annotated = []
        for detection in detections:
            record = sightings.get(class_key(detection.get("class_name")))
            annotated.append({
                **detection,
                "detection_id": record["detection_id"] if record else None,
                "frame_id": record["frame_id"] if record else None,
                "property_id": record["property_id"] if record else None,
                "property_label": record["property_label"] if record else None,
            })
        return annotated

    def _submit(self, frame, detection, when, image_name=None):
        if self._executor is None:
            self._executor = ThreadPoolExecutor(
                max_workers=1, thread_name_prefix="demo-persist"
            )
        return self._executor.submit(
            self._persist_logged, frame, detection, when, image_name
        )

    def _persist_logged(self, frame, detection, when, image_name=None):
        try:
            return self.persist(frame, detection, when, image_name)
        except Exception as exc:
            self.last_error = str(exc)
            logger.error("Demo detection persistence failed: %s", exc)
            return None

    # ------------------------------------------------------------------
    # The write itself (synchronous; also used for controlled validation)
    # ------------------------------------------------------------------

    def current_location(self):
        """(latitude, longitude) from a fresh, non-invented fix, else NULLs."""

        if self.location_service is None:
            return None, None
        try:
            fix = self.location_service.current_fix(allow_stale=False)
        except Exception as exc:
            logger.warning("Location unavailable for demo persistence: %s", exc)
            return None, None
        if fix is None:
            return None, None
        if fix.source == SOURCE_MOCK and not self.allow_mock_location:
            return None, None
        return fix.latitude, fix.longitude

    def save_image(self, frame, detection, when: datetime) -> str:
        """Write the frame as JPEG; returns the file name."""

        import cv2

        self.frames_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{when:%Y%m%d_%H%M%S}_{_safe_name(detection.class_name)}"
        name = f"{stem}.jpg"
        counter = 1
        while (self.frames_dir / name).exists():
            counter += 1
            name = f"{stem}_{counter}.jpg"

        ok = cv2.imwrite(
            str(self.frames_dir / name),
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality],
        )
        if not ok:
            raise RuntimeError(f"could not write {self.frames_dir / name}")
        return name

    def persist(
        self,
        frame,
        detection,
        when: Optional[datetime] = None,
        image_name: Optional[str] = None,
    ) -> dict:
        """Save the image and insert camera_frames + detections in one
        transaction. The image is removed again if the insert fails.

        With ``image_name`` the frame is an existing photo already in
        ``frames_dir``: it is linked as-is, never copied or deleted.
        """

        when = when or self._now()
        latitude, longitude = self.current_location()
        existing_image = image_name is not None
        if existing_image:
            if not (self.frames_dir / image_name).is_file():
                raise FileNotFoundError(self.frames_dir / image_name)
        else:
            image_name = self.save_image(frame, detection, when)
        image_path = f"{STATIC_PREFIX}/{image_name}"

        try:
            with self.cursor_factory(commit=True) as cursor:
                cursor.execute(_RESOLVE_PROPERTY_SQL, (detection.class_name,))
                row = cursor.fetchone()
                property_id = row[0] if row else None
                property_label = row[1] if row else None

                cursor.execute(
                    _INSERT_FRAME_SQL,
                    (image_name, image_path, when,
                     latitude, longitude, None, True),
                )
                frame_id = cursor.fetchone()[0]

                cursor.execute(
                    _INSERT_DETECTION_SQL,
                    (frame_id, property_id, float(detection.confidence)),
                )
                detection_id = cursor.fetchone()[0]
        except Exception:
            if not existing_image:
                try:
                    (self.frames_dir / image_name).unlink()
                except OSError:
                    pass
            raise

        result = {
            "frame_id": frame_id,
            "detection_id": detection_id,
            "property_id": property_id,
            "property_label": property_label,
            "class_name": detection.class_name,
            "confidence": float(detection.confidence),
            "image_name": image_name,
            "image_path": image_path,
            "latitude": latitude,
            "longitude": longitude,
        }
        with self._lock:
            key = class_key(detection.class_name)
            # Only a sighting still in progress is tied to live boxes.
            if key in self._active:
                self._sightings[key] = result
            self.persisted += 1
            self.last_result = result
            self.last_error = None
        logger.info(
            "Persisted demo detection %s (%.2f) as frame %s, property %s",
            detection.class_name, detection.confidence, frame_id, property_id,
        )
        return result

    def describe(self) -> dict:
        return {
            "persisted": self.persisted,
            "last": self.last_result,
            "last_error": self.last_error,
            "min_confidence": self.min_confidence,
            "min_consecutive": self.min_consecutive,
            "debounce_s": self.debounce_s,
            "persist_building": self.persist_building,
        }
