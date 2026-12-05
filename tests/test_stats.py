import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from flask import Flask

from database.models import create_tables
from routes.stats import stats_bp


class StatsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "stats.db")
        db = sqlite3.connect(self.db_path)
        create_tables(db)
        rows = [
            ("OK", "2026-12-01 10:00:00"),
            ("OK", "2026-12-01 10:01:00"),
            ("NOT_OK", "2026-12-01 10:02:00"),
            ("NOT_OK", "2026-12-01 10:03:00"),
            ("PASS", "2026-12-01 10:04:00"),
            ("REJECT", "2026-12-01 10:05:00"),
            ("INVALID", "2026-12-01 10:06:00"),
            (None, "2026-12-01 10:07:00"),
        ]
        db.executemany("INSERT INTO products (status, created_at) VALUES (?, ?)", rows)
        db.commit()
        db.close()

        app = Flask(__name__)
        app.register_blueprint(stats_bp, url_prefix="/api/stats")
        self.client = app.test_client()
        self.patch = mock.patch("database.db.DB_NAME", self.db_path)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.temp_dir.cleanup()

    def test_summary_includes_legacy_ok_and_not_ok_rows(self):
        payload = self.client.get("/api/stats/summary").get_json()
        self.assertEqual(payload["total"], 7)
        self.assertEqual(payload["pass"], 3)
        self.assertEqual(payload["reject"], 3)
        self.assertEqual(payload["invalid"], 1)
        self.assertEqual(payload["legacy"], 1)
        self.assertAlmostEqual(payload["pass_rate"], 42.9)
        self.assertAlmostEqual(payload["reject_rate"], 42.9)

    def test_monthly_counts_legacy_rows(self):
        payload = self.client.get("/api/stats/monthly").get_json()
        self.assertEqual(payload["months"], ["2026-12"])
        self.assertEqual(payload["pass"], [3])
        self.assertEqual(payload["reject"], [3])
        self.assertEqual(payload["invalid"], [1])


if __name__ == "__main__":
    unittest.main()
