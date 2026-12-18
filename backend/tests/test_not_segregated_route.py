"""POST /detection/not-segregated: exact per-detection update, old path kept.

The route function is called directly with db_cursor replaced by an
in-memory detections table, so the exact rows touched can be asserted.
"""

from __future__ import annotations

import re
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import HTTPException  # noqa: E402

import routes.legacy as legacy  # noqa: E402


class DetectionsTable:
    """Just enough of `detections` to execute the route's statements."""

    def __init__(self, rows):
        # detection_id -> {frame_id, property_id, status}
        self.rows = {r["detection_id"]: dict(r) for r in rows}
        self.statements = []

    @contextmanager
    def cursor(self, commit=False):
        table = self

        class Cursor:
            result = None

            def execute(self, sql, params):
                flat = " ".join(sql.split())
                table.statements.append((flat, params))
                if flat.startswith("UPDATE detections"):
                    if "WHERE detection_id = %s" in flat:
                        det_id, f1, _, p1, _ = params
                        matches = [
                            d for d in [table.rows.get(det_id)] if d
                            and d["property_id"] is not None
                            and (f1 is None or d["frame_id"] == f1)
                            and (p1 is None or d["property_id"] == p1)
                        ]
                    else:
                        frame_id, property_id = params
                        matches = [d for d in table.rows.values()
                                   if d["frame_id"] == frame_id
                                   and d["property_id"] == property_id]
                    for d in matches:
                        d["status"] = "Not Segregated"
                    self.result = (
                        (matches[0]["frame_id"], matches[0]["property_id"],
                         matches[0]["status"], matches[0]["detection_id"])
                        if matches else None
                    )
                elif flat.startswith("SELECT frame_id, property_id FROM detections"):
                    d = table.rows.get(params[0])
                    self.result = (d["frame_id"], d["property_id"]) if d else None
                else:  # pragma: no cover
                    raise AssertionError(f"unexpected SQL {flat}")

            def fetchone(self):
                return self.result

        yield Cursor()


def three_houses_one_frame():
    # One camera view, three houses, three 1:1 frame/detection records.
    return DetectionsTable([
        {"detection_id": 101, "frame_id": 201, "property_id": 11, "status": None},
        {"detection_id": 102, "frame_id": 202, "property_id": 12, "status": None},
        {"detection_id": 103, "frame_id": 203, "property_id": 13, "status": None},
        {"detection_id": 104, "frame_id": 204, "property_id": None, "status": None},
    ])


class ExactDetectionUpdateTests(unittest.TestCase):

    def call(self, table, **kwargs):
        with mock.patch.object(legacy, "db_cursor", table.cursor):
            return legacy.mark_not_segregated(**kwargs)

    def test_updates_only_the_selected_detection_and_keeps_property(self):
        table = three_houses_one_frame()
        before = {k: dict(v) for k, v in table.rows.items()}

        result = self.call(table, detection_id=102)

        self.assertEqual(result, {"success": True, "frame_id": 202, "property_id": 12,
                                  "status": "Not Segregated", "detection_id": 102})
        self.assertEqual(table.rows[102]["status"], "Not Segregated")
        self.assertEqual(table.rows[102]["property_id"], before[102]["property_id"])
        self.assertEqual(table.rows[102]["frame_id"], before[102]["frame_id"])
        for other in (101, 103, 104):
            self.assertEqual(table.rows[other], before[other])

    def test_sql_targets_one_row_and_never_writes_property_id(self):
        table = three_houses_one_frame()
        self.call(table, detection_id=101)
        sql, params = table.statements[0]
        self.assertIn("SET status = 'Not Segregated' WHERE detection_id = %s", sql)
        self.assertIn("AND property_id IS NOT NULL", sql)
        self.assertNotRegex(sql, r"SET[^W]*property_id")
        self.assertFalse(any(re.match(r"(INSERT|DELETE)", s) for s, _ in table.statements))

    def test_unmatched_detection_is_refused_not_given_a_property(self):
        table = three_houses_one_frame()
        with self.assertRaises(HTTPException) as caught:
            self.call(table, detection_id=104)
        self.assertEqual(caught.exception.status_code, 409)
        self.assertIsNone(table.rows[104]["status"])
        self.assertIsNone(table.rows[104]["property_id"])

    def test_unknown_detection_is_404(self):
        with self.assertRaises(HTTPException) as caught:
            self.call(three_houses_one_frame(), detection_id=999)
        self.assertEqual(caught.exception.status_code, 404)

    def test_mismatched_frame_or_property_is_refused(self):
        table = three_houses_one_frame()
        with self.assertRaises(HTTPException) as caught:
            self.call(table, detection_id=102, property_id=11)
        self.assertEqual(caught.exception.status_code, 404)
        self.assertIsNone(table.rows[102]["status"])

    def test_missing_identifiers_is_422(self):
        for kwargs in ({}, {"frame_id": 201}, {"property_id": 11}):
            with self.assertRaises(HTTPException) as caught:
                self.call(three_houses_one_frame(), **kwargs)
            self.assertEqual(caught.exception.status_code, 422)


class LegacyPathTests(unittest.TestCase):

    def test_frame_and_property_path_still_works(self):
        table = three_houses_one_frame()
        with mock.patch.object(legacy, "db_cursor", table.cursor):
            result = legacy.mark_not_segregated(frame_id=203, property_id=13)
        self.assertEqual(result["detection_id"], 103)
        self.assertEqual(table.rows[103]["status"], "Not Segregated")
        self.assertIsNone(table.rows[101]["status"])

    def test_legacy_miss_is_404(self):
        with mock.patch.object(legacy, "db_cursor", three_houses_one_frame().cursor):
            with self.assertRaises(HTTPException) as caught:
                legacy.mark_not_segregated(frame_id=201, property_id=12)
        self.assertEqual(caught.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
