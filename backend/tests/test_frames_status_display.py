"""GET /frames: an unreported detection is "Not Assessed", never "Segregated".

The route is called directly with db_cursor replaced by a fake cursor; no
database is touched. The fake cannot evaluate SQL, so the default itself is
asserted on the statement text, and the stored values on the passthrough.
"""

from __future__ import annotations

import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import routes.legacy as legacy  # noqa: E402


def frame_row(frame_id, status, detection_id):
    # Column order of the /frames SELECT.
    return (
        frame_id, f"{frame_id}.jpg", f"captured_frames/{frame_id}.jpg",
        "2026-11-13 10:00:00", 11, "Property001", None, None, None,
        None, None, None, True, status, detection_id,
    )


class FakeFrames:
    def __init__(self, rows):
        self.rows = rows
        self.sql = []

    @contextmanager
    def cursor(self, commit=False):
        fake = self

        class Cursor:
            def execute(self, sql, params=None):
                fake.sql.append(" ".join(sql.split()))

            def fetchall(self):
                return fake.rows

        yield Cursor()


class FramesStatusDisplayTests(unittest.TestCase):

    def get_frames(self, rows):
        fake = FakeFrames(rows)
        with mock.patch.object(legacy, "db_cursor", fake.cursor):
            return legacy.get_frames(), fake

    def test_null_status_defaults_to_not_assessed_not_segregated(self):
        _, fake = self.get_frames([])
        (sql,) = fake.sql
        self.assertIn("COALESCE(d.status, 'Not Assessed') AS segregation_status", sql)
        self.assertNotIn("'Segregated'", sql)

    def test_query_is_read_only(self):
        _, fake = self.get_frames([])
        (sql,) = fake.sql
        self.assertTrue(sql.startswith("SELECT"))
        for verb in ("UPDATE", "INSERT", "DELETE"):
            self.assertNotIn(verb, sql.upper())

    def test_stored_statuses_pass_through_unchanged(self):
        rows = [
            frame_row(3, "Not Segregated", 103),
            frame_row(2, "Not Assessed", 102),
            frame_row(1, "Segregated", 101),
        ]
        frames, _ = self.get_frames(rows)
        self.assertEqual(
            [f["segregation_status"] for f in frames],
            ["Not Segregated", "Not Assessed", "Segregated"],
        )
        self.assertEqual([f["detection_id"] for f in frames], [103, 102, 101])


if __name__ == "__main__":
    unittest.main()
