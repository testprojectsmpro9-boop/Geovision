"""Demo house detection -> camera_frames/detections persistence.

No database and no model: SQL goes to a scripted fake cursor, images to a
temporary directory, and the background worker is replaced by an inline one.
"""

from __future__ import annotations

import sys
import tempfile
import time
import unittest
from concurrent.futures import Future
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402

from demo_persistence import (  # noqa: E402
    STATIC_PREFIX,
    DemoDetectionPersister,
    select_detection,
    select_detections,
)
from location.base import SOURCE_MOCK, SOURCE_PHONE, LocationFix  # noqa: E402
from vision.building_detector import BuildingDetection  # noqa: E402


def det(name, confidence):
    return BuildingDetection(
        class_id=0, class_name=name, confidence=confidence, bbox=(1, 2, 3, 4)
    )


class FakeDB:
    """Records every statement; answers the three the persister issues."""

    def __init__(self, properties=None, fail_on=None):
        self.properties = {k.lower(): (v, k) for k, v in (properties or {}).items()}
        self.fail_on = fail_on
        self.statements = []
        self.commits = 0
        self._next_frame = 100
        self._next_detection = 500

    @contextmanager
    def cursor(self, commit=False):
        db = self

        class Cursor:
            result = None

            def execute(self, sql, params):
                db.statements.append((" ".join(sql.split()), params))
                if db.fail_on and db.fail_on in sql:
                    raise RuntimeError("simulated database failure")
                if "FROM properties" in sql:
                    match = db.properties.get(params[0].lower())
                    self.result = match
                elif "INSERT INTO camera_frames" in sql:
                    db._next_frame += 1
                    self.result = (db._next_frame,)
                elif "INSERT INTO detections" in sql:
                    db._next_detection += 1
                    self.result = (db._next_detection,)

            def fetchone(self):
                return self.result

        yield Cursor()
        if commit:
            self.commits += 1

    def inserts(self, table):
        return [s for s in self.statements if f"INSERT INTO {table}" in s[0]]


class InlineExecutor:
    def submit(self, fn, *args):
        future = Future()
        future.set_result(fn(*args))
        return future


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class FakeLocation:
    def __init__(self, fix):
        self.fix = fix

    def current_fix(self, allow_stale=True):
        return self.fix


FRAME = np.full((48, 64, 3), 120, dtype=np.uint8)
WHEN = datetime(2026, 9, 29, 12, 30, 45)


class PersisterCase(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.clock = FakeClock()

    def tearDown(self):
        self._tmp.cleanup()

    def make(self, db, **kwargs):
        options = dict(
            frames_dir=self.dir,
            cursor_factory=db.cursor,
            min_confidence=0.40,
            min_consecutive=2,
            debounce_s=10.0,
            clock=self.clock,
            now=lambda: WHEN,
            executor=InlineExecutor(),
        )
        options.update(kwargs)
        return DemoDetectionPersister(**options)


class SelectionTests(unittest.TestCase):

    def test_prefers_best_property_class_over_building(self):
        chosen = select_detection([det("Building", 0.95), det("Property001", 0.5),
                                   det("Shop4", 0.6)])
        self.assertEqual(chosen.class_name, "Shop4")

    def test_building_alone_is_ignored_by_default(self):
        self.assertIsNone(select_detection([det("Building", 0.95)]))

    def test_building_used_only_when_enabled_and_nothing_better(self):
        chosen = select_detection([det("Building", 0.95)], include_building=True)
        self.assertEqual(chosen.class_name, "Building")

    def test_no_detections(self):
        self.assertIsNone(select_detection([]))


class PersistHelperTests(PersisterCase):

    def test_matched_property_links_property_id(self):
        db = FakeDB(properties={"Property001": 7})
        result = self.make(db).persist(FRAME, det("Property001", 0.56), WHEN)

        self.assertEqual(result["property_id"], 7)
        self.assertEqual(result["property_label"], "Property001")
        self.assertEqual(result["frame_id"], 101)
        self.assertEqual(result["detection_id"], 501)
        self.assertEqual(db.commits, 1)

        # Detection row points at the new frame and the matched property.
        _, params = db.inserts("detections")[0]
        self.assertEqual(params, (101, 7, 0.56))

    def test_resolution_is_case_insensitive_exact(self):
        db = FakeDB(properties={"Property001": 7})
        result = self.make(db).persist(FRAME, det("PROPERTY001", 0.5), WHEN)
        self.assertEqual(result["property_id"], 7)

        sql, params = db.statements[0]
        self.assertIn("LOWER(property_name) = LOWER(%s)", sql)
        self.assertEqual(params, ("PROPERTY001",))

    def test_unmatched_class_stores_null_property_and_creates_nothing(self):
        db = FakeDB(properties={"House 1": 1})
        result = self.make(db).persist(FRAME, det("Shop4", 0.7), WHEN)

        self.assertIsNone(result["property_id"])
        _, params = db.inserts("detections")[0]
        self.assertIsNone(params[1])
        self.assertFalse(any("INSERT INTO properties" in s for s, _ in db.statements))
        self.assertFalse(any("UPDATE" in s for s, _ in db.statements))

    def test_status_is_left_null(self):
        db = FakeDB(properties={"Property001": 7})
        self.make(db).persist(FRAME, det("Property001", 0.56), WHEN)

        sql, params = db.inserts("detections")[0]
        self.assertIn("VALUES (%s, %s, %s, NULL)", sql)
        self.assertNotIn("Segregated", repr(params))

    def test_image_saved_under_static_path(self):
        db = FakeDB()
        result = self.make(db).persist(FRAME, det("Property001", 0.56), WHEN)

        self.assertEqual(result["image_name"], "20260929_123045_Property001.jpg")
        self.assertEqual(result["image_path"],
                         f"{STATIC_PREFIX}/20260929_123045_Property001.jpg")
        self.assertTrue((self.dir / result["image_name"]).is_file())

        _, params = db.inserts("camera_frames")[0]
        image_name, image_path, capture_time, lat, lon, alt, processed = params
        self.assertEqual(image_path, result["image_path"])
        self.assertEqual(capture_time, WHEN)
        self.assertIsNone(alt)
        self.assertTrue(processed)

    def test_same_second_does_not_overwrite_image(self):
        db = FakeDB()
        persister = self.make(db)
        first = persister.persist(FRAME, det("Property001", 0.56), WHEN)
        second = persister.persist(FRAME, det("Property001", 0.56), WHEN)
        self.assertNotEqual(first["image_name"], second["image_name"])

    def test_image_removed_when_insert_fails(self):
        db = FakeDB(fail_on="INSERT INTO detections")
        persister = self.make(db)
        with self.assertRaises(RuntimeError):
            persister.persist(FRAME, det("Property001", 0.56), WHEN)
        self.assertEqual(list(self.dir.iterdir()), [])


class ExistingPhotoTests(PersisterCase):
    """Replaying an already-captured photo links it; nothing is copied."""

    def test_links_existing_photo_with_its_capture_time(self):
        import cv2

        cv2.imwrite(str(self.dir / "20260801_112034.jpg"), FRAME)
        captured = datetime(2026, 8, 1, 11, 20, 34)
        db = FakeDB(properties={"Property001": 7})

        result = self.make(db).persist(
            FRAME, det("Property001", 0.56), captured, image_name="20260801_112034.jpg"
        )

        self.assertEqual(result["image_path"], f"{STATIC_PREFIX}/20260801_112034.jpg")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()),
                         ["20260801_112034.jpg"])
        _, params = db.inserts("camera_frames")[0]
        self.assertEqual(params[0], "20260801_112034.jpg")
        self.assertEqual(params[2], captured)

    def test_missing_photo_is_refused(self):
        db = FakeDB()
        with self.assertRaises(FileNotFoundError):
            self.make(db).persist(FRAME, det("Property001", 0.56), WHEN,
                                  image_name="nope.jpg")
        self.assertEqual(db.statements, [])

    def test_existing_photo_is_kept_when_insert_fails(self):
        import cv2

        cv2.imwrite(str(self.dir / "20260801_112034.jpg"), FRAME)
        db = FakeDB(fail_on="INSERT INTO detections")
        with self.assertRaises(RuntimeError):
            self.make(db).persist(FRAME, det("Property001", 0.56), WHEN,
                                  image_name="20260801_112034.jpg")
        self.assertTrue((self.dir / "20260801_112034.jpg").is_file())

    def test_observe_passes_capture_time_and_photo_through(self):
        import cv2

        cv2.imwrite(str(self.dir / "20260801_112034.jpg"), FRAME)
        captured = datetime(2026, 8, 1, 11, 20, 34)
        db = FakeDB()
        persister = self.make(db)
        for _ in range(2):
            futures = persister.observe(FRAME, [det("Property001", 0.6)],
                                        when=captured, image_name="20260801_112034.jpg")
        self.assertEqual(futures[0].result()["image_name"], "20260801_112034.jpg")
        self.assertEqual(db.inserts("camera_frames")[0][1][2], captured)


class LocationTests(PersisterCase):

    def fix(self, source):
        return LocationFix(latitude=12.3, longitude=76.6, accuracy_m=5.0,
                           source=source, timestamp=time.time())

    def test_fresh_phone_fix_is_stored(self):
        db = FakeDB()
        persister = self.make(db, location_service=FakeLocation(self.fix(SOURCE_PHONE)))
        result = persister.persist(FRAME, det("Property001", 0.5), WHEN)
        self.assertEqual((result["latitude"], result["longitude"]), (12.3, 76.6))

    def test_mock_fix_is_not_stored_unless_chosen(self):
        db = FakeDB()
        persister = self.make(db, location_service=FakeLocation(self.fix(SOURCE_MOCK)))
        result = persister.persist(FRAME, det("Property001", 0.5), WHEN)
        self.assertEqual((result["latitude"], result["longitude"]), (None, None))

        chosen = self.make(db, location_service=FakeLocation(self.fix(SOURCE_MOCK)),
                           allow_mock_location=True)
        result = chosen.persist(FRAME, det("Property001", 0.5), WHEN)
        self.assertEqual((result["latitude"], result["longitude"]), (12.3, 76.6))

    def test_no_fix_stores_nulls(self):
        db = FakeDB()
        persister = self.make(db, location_service=FakeLocation(None))
        result = persister.persist(FRAME, det("Property001", 0.5), WHEN)
        self.assertEqual((result["latitude"], result["longitude"]), (None, None))


class ObserveThrottleTests(PersisterCase):

    def test_needs_consecutive_frames(self):
        db = FakeDB()
        persister = self.make(db)
        self.assertEqual(persister.observe(FRAME, [det("Property001", 0.6)]), [])
        self.assertEqual(len(persister.observe(FRAME, [det("Property001", 0.6)])), 1)
        self.assertEqual(len(db.inserts("camera_frames")), 1)

    def test_below_confidence_never_persists(self):
        db = FakeDB()
        persister = self.make(db)
        for _ in range(5):
            persister.observe(FRAME, [det("Property001", 0.39)])
        self.assertEqual(db.inserts("camera_frames"), [])

    def test_continuous_sighting_persists_once(self):
        db = FakeDB()
        persister = self.make(db)
        for _ in range(60):  # a minute of frames, property always in view
            persister.observe(FRAME, [det("Property001", 0.6)])
            self.clock.t += 1.0
        self.assertEqual(len(db.inserts("camera_frames")), 1)

    def test_same_class_within_debounce_is_suppressed(self):
        db = FakeDB()
        persister = self.make(db)
        persister.observe(FRAME, [det("Property001", 0.6)])
        persister.observe(FRAME, [det("Property001", 0.6)])
        # Briefly out of view, back within the debounce window.
        persister.observe(FRAME, [])
        self.clock.t += 5.0
        persister.observe(FRAME, [det("Property001", 0.6)])
        persister.observe(FRAME, [det("Property001", 0.6)])
        self.assertEqual(len(db.inserts("camera_frames")), 1)

    def test_same_class_after_debounce_persists_again(self):
        db = FakeDB()
        persister = self.make(db)
        persister.observe(FRAME, [det("Property001", 0.6)])
        persister.observe(FRAME, [det("Property001", 0.6)])
        self.clock.t += 11.0
        persister.observe(FRAME, [det("Property001", 0.6)])
        persister.observe(FRAME, [det("Property001", 0.6)])
        self.assertEqual(len(db.inserts("camera_frames")), 2)

    def test_different_classes_are_independent(self):
        db = FakeDB()
        persister = self.make(db)
        for name in ("Property001", "Property001", "Property002", "Property002"):
            persister.observe(FRAME, [det(name, 0.6)])
        self.assertEqual(len(db.inserts("camera_frames")), 2)

    def test_building_only_frames_are_not_persisted(self):
        db = FakeDB()
        persister = self.make(db)
        for _ in range(5):
            persister.observe(FRAME, [det("Building", 0.9)])
        self.assertEqual(db.inserts("camera_frames"), [])

    def test_database_failure_does_not_raise_into_capture_loop(self):
        db = FakeDB(fail_on="INSERT INTO camera_frames")
        persister = self.make(db)
        persister.observe(FRAME, [det("Property001", 0.6)])
        (future,) = persister.observe(FRAME, [det("Property001", 0.6)])
        self.assertIsNone(future.result())
        self.assertIn("simulated", persister.last_error)
        self.assertEqual(list(self.dir.iterdir()), [])


class MultiHouseTests(PersisterCase):
    """Several houses in one frame are persisted and tracked independently."""

    def frame(self):
        return [det("Property002", 0.8), det("Shop9", 0.7), det("Property014", 0.6),
                det("Building", 0.95), det("Shop9", 0.5)]

    def test_select_detections_one_box_per_class_best_first(self):
        chosen = select_detections(self.frame())
        self.assertEqual([(d.class_name, d.confidence) for d in chosen],
                         [("Property002", 0.8), ("Shop9", 0.7), ("Property014", 0.6)])

    def test_each_house_gets_its_own_frame_and_detection(self):
        db = FakeDB(properties={"Property002": 11, "Shop9": 12})
        persister = self.make(db)
        persister.observe(FRAME, self.frame())
        futures = persister.observe(FRAME, self.frame())

        results = sorted((f.result() for f in futures), key=lambda r: r["class_name"])
        self.assertEqual([r["class_name"] for r in results],
                         ["Property002", "Property014", "Shop9"])
        # one camera_frames row and one detections row per house -- 1:1
        self.assertEqual(len(db.inserts("camera_frames")), 3)
        self.assertEqual(len(db.inserts("detections")), 3)
        self.assertEqual(len({r["frame_id"] for r in results}), 3)
        self.assertEqual(len({r["detection_id"] for r in results}), 3)
        by_class = {r["class_name"]: r for r in results}
        self.assertEqual(by_class["Property002"]["property_id"], 11)
        self.assertEqual(by_class["Shop9"]["property_id"], 12)
        self.assertIsNone(by_class["Property014"]["property_id"])
        # same capture time for the houses seen together
        self.assertEqual({p[2] for _, p in db.inserts("camera_frames")}, {WHEN})

    def test_live_boxes_resolve_to_their_own_record(self):
        db = FakeDB(properties={"Property002": 11, "Shop9": 12})
        persister = self.make(db)
        persister.observe(FRAME, self.frame())
        results = {f.result()["class_name"]: f.result()
                   for f in persister.observe(FRAME, self.frame())}

        boxes = persister.annotate([
            {"class_name": "Property002", "confidence": 0.8, "bbox": [0, 0, 5, 5]},
            {"class_name": "Shop9", "confidence": 0.7, "bbox": [6, 0, 9, 5]},
            {"class_name": "Property014", "confidence": 0.6, "bbox": [0, 6, 5, 9]},
            {"class_name": "Building", "confidence": 0.95, "bbox": [0, 0, 9, 9]},
        ])
        by_class = {b["class_name"]: b for b in boxes}

        for name in ("Property002", "Shop9", "Property014"):
            self.assertEqual(by_class[name]["detection_id"], results[name]["detection_id"])
            self.assertEqual(by_class[name]["frame_id"], results[name]["frame_id"])
        self.assertEqual(by_class["Property002"]["property_id"], 11)
        self.assertEqual(by_class["Shop9"]["property_label"], "Shop9")
        # unmatched: recorded, but no property is pretended
        self.assertIsNotNone(by_class["Property014"]["detection_id"])
        self.assertIsNone(by_class["Property014"]["property_id"])
        # generic Building is never persisted, so it has no record at all
        self.assertIsNone(by_class["Building"]["detection_id"])

    def test_box_is_unrecorded_until_its_sighting_is_written(self):
        persister = self.make(FakeDB())
        persister.observe(FRAME, [det("Property002", 0.8)])
        (box,) = persister.annotate([{"class_name": "Property002"}])
        self.assertIsNone(box["detection_id"])

    def test_sighting_mapping_ends_when_house_leaves_view(self):
        persister = self.make(FakeDB())
        persister.observe(FRAME, [det("Property002", 0.8)])
        persister.observe(FRAME, [det("Property002", 0.8)])
        self.clock.t += 11.0
        persister.observe(FRAME, [])
        (box,) = persister.annotate([{"class_name": "Property002"}])
        self.assertIsNone(box["detection_id"])

    def test_house_leaving_does_not_disturb_others(self):
        db = FakeDB()
        persister = self.make(db)
        persister.observe(FRAME, [det("Property002", 0.8), det("Shop9", 0.7)])
        persister.observe(FRAME, [det("Property002", 0.8), det("Shop9", 0.7)])
        # Shop9 leaves; Property002 stays in view for a minute.
        for _ in range(60):
            self.clock.t += 1.0
            persister.observe(FRAME, [det("Property002", 0.8)])
        (p2,) = persister.annotate([{"class_name": "Property002"}])
        (s9,) = persister.annotate([{"class_name": "Shop9"}])
        self.assertIsNotNone(p2["detection_id"])
        self.assertIsNone(s9["detection_id"])
        self.assertEqual(len(db.inserts("camera_frames")), 2)


if __name__ == "__main__":
    unittest.main()
