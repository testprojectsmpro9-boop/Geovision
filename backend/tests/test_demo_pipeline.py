"""Demo building pipeline camera lifecycle, with the mock frame source.

Regression: connect() used to call build_source(settings) and then
source.start()/stop(), none of which exist, so POST /demo/connect always
returned 500. No model is loaded here -- only the camera lifecycle runs.
"""

from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
from vision.demo_pipeline import DemoBuildingPipeline  # noqa: E402


def _mock_settings():
    settings = types.SimpleNamespace(**{
        name: getattr(config, name)
        for name in dir(config)
        if name.isupper()
    })
    settings.CAMERA_BACKEND = "mock"
    settings.CAMERA_WIDTH = 320
    settings.CAMERA_HEIGHT = 240
    return settings


class DemoPipelineCameraTests(unittest.TestCase):

    def test_connect_opens_configured_source(self):
        demo = DemoBuildingPipeline(settings=_mock_settings())

        description = demo.connect()

        self.assertTrue(demo.camera_connected)
        self.assertTrue(demo.source.is_open)
        self.assertEqual(description["backend"], "mock")
        self.assertEqual(description["intrinsics"]["width"], 320)
        self.assertEqual(description["intrinsics"]["height"], 240)
        self.assertEqual(description["mode"], "building_demo")

    def test_disconnect_closes_source(self):
        demo = DemoBuildingPipeline(settings=_mock_settings())
        demo.connect()
        source = demo.source

        demo.disconnect()

        self.assertFalse(source.is_open)
        self.assertIsNone(demo.source)
        self.assertFalse(demo.camera_connected)

    def test_connect_is_idempotent(self):
        demo = DemoBuildingPipeline(settings=_mock_settings())
        demo.connect()
        source = demo.source

        demo.connect()

        self.assertIs(demo.source, source)


class DemoPipelinePersistenceHookTests(unittest.TestCase):

    def test_capture_loop_hands_detections_to_persister(self):
        import time

        from vision.building_detector import BuildingDetection

        detection = BuildingDetection(0, "Property001", 0.6, (1, 2, 3, 4))

        class StubDetector:
            model_path = "stub"
            confidence = 0.25

            def load(self):
                return object()

            def detect(self, frame):
                return frame, [detection]

        class RecordingPersister:
            def __init__(self):
                self.calls = []

            def observe(self, frame, detections):
                self.calls.append(list(detections))

            def describe(self):
                return {"persisted": 0}

        persister = RecordingPersister()
        demo = DemoBuildingPipeline(settings=_mock_settings(), persister=persister)
        demo.detector = StubDetector()

        demo.start()
        deadline = time.time() + 2.0
        while not persister.calls and time.time() < deadline:
            time.sleep(0.01)
        demo.disconnect()

        self.assertTrue(persister.calls)
        self.assertEqual(persister.calls[0], [detection])
        self.assertIn("persistence", demo.stats())


if __name__ == "__main__":
    unittest.main()
