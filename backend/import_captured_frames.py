"""Replay real captured photos through the demo house detector into /frames.

    python import_captured_frames.py --dry-run     # report, write nothing
    python import_captured_frames.py               # persist

Every value written is real project data:

* the image is the original file in captured_frames, linked, never copied;
* capture_time is the timestamp in its file name (YYYYMMDD_HHMMSS.jpg);
* class and confidence come from models/house_segmentation.pt, unchanged;
* property_id is resolved against the existing properties table by exact,
  case-insensitive class name -- no property is created;
* latitude/longitude are NULL: these photos carry no GPS and no record of
  where they were taken exists, so nothing is invented.

The same DemoDetectionPersister rules as the live pipeline apply, driven by
the photo timestamps: min confidence, N consecutive photos, and one record
per sighting per class. Photos already in camera_frames are skipped.
"""

from __future__ import annotations

import argparse
import re
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import config
from database import db_cursor
from demo_persistence import DemoDetectionPersister

CAPTURE_NAME = re.compile(r"^(\d{8}_\d{6})\.jpg$", re.IGNORECASE)


class _Inline:
    def submit(self, fn, *args):
        from concurrent.futures import Future

        future = Future()
        try:
            future.set_result(fn(*args))
        except Exception as exc:  # pragma: no cover - surfaced by caller
            future.set_exception(exc)
        return future


class _Clock:
    t = 0.0

    def __call__(self):
        return self.t


@contextmanager
def _dry_run_cursor(commit=False):
    """Reads property resolution from the real DB; fakes the two inserts."""

    with db_cursor() as real:
        class Cursor:
            result = None

            def execute(self, sql, params):
                if "FROM properties" in sql:
                    real.execute(sql, params)
                    self.result = real.fetchone()
                else:
                    self.result = (None,)

            def fetchone(self):
                return self.result

        yield Cursor()


def already_imported() -> set:
    with db_cursor() as cursor:
        cursor.execute("SELECT image_name FROM camera_frames")
        return {row[0] for row in cursor.fetchall()}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0, help="max photos to scan")
    args = parser.parse_args(argv)

    import cv2

    from vision.building_detector import BuildingDetector

    frames_dir = Path(config.CAPTURED_FRAMES_DIR)
    photos = sorted(p for p in frames_dir.iterdir() if CAPTURE_NAME.match(p.name))
    done = already_imported()
    photos = [p for p in photos if p.name not in done]
    if args.limit:
        photos = photos[: args.limit]

    clock = _Clock()
    persister = DemoDetectionPersister(
        frames_dir=frames_dir,
        cursor_factory=_dry_run_cursor if args.dry_run else db_cursor,
        location_service=None,
        min_confidence=config.DEMO_PERSIST_MIN_CONFIDENCE,
        min_consecutive=config.DEMO_PERSIST_MIN_CONSECUTIVE,
        debounce_s=config.DEMO_PERSIST_DEBOUNCE_S,
        persist_building=config.DEMO_PERSIST_BUILDING,
        clock=clock,
        executor=_Inline(),
    )
    detector = BuildingDetector(
        model_path=getattr(
            config, "DEMO_MODEL", str(config.BASE_DIR / "models" / "house_segmentation.pt")
        ),
        confidence=float(getattr(config, "DEMO_CONFIDENCE", 0.25)),
    )

    print(f"{'DRY RUN: ' if args.dry_run else ''}scanning {len(photos)} photos "
          f"({len(done)} already in camera_frames)", flush=True)

    written = 0
    for index, photo in enumerate(photos, 1):
        captured = datetime.strptime(CAPTURE_NAME.match(photo.name).group(1), "%Y%m%d_%H%M%S")
        frame = cv2.imread(str(photo))
        if frame is None:
            continue
        _, detections = detector.detect(frame)
        clock.t = captured.timestamp()

        for future in persister.observe(frame, detections, when=captured, image_name=photo.name):
            result = future.result()
            if result is None:
                print(f"  FAILED {photo.name}: {persister.last_error}", flush=True)
                continue
            written += 1
            print(
                f"  {'would persist' if args.dry_run else 'persisted'} "
                f"frame={result['frame_id']} property_id={result['property_id']} "
                f"class={result['class_name']} conf={result['confidence']:.3f} "
                f"image={photo.name} time={captured}",
                flush=True,
            )
        if index % 200 == 0:
            print(f"  ... {index}/{len(photos)} scanned", flush=True)

    print(f"{'would write' if args.dry_run else 'wrote'} {written} records", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
