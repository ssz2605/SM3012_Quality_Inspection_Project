import sqlite3
import sys
from datetime import datetime
from random import choice, uniform

DB_NAME = "Production_DB.db"


def main():
    if "--confirm" not in sys.argv:
        print("This inserts SYNTHETIC rows for dashboard testing only.")
        print("Real inspection data is written by the camera pipeline.")
        print("Run again with --confirm to continue.")
        return

    db = sqlite3.connect(DB_NAME)
    cursor = db.cursor()

    scenarios = [
        ("PASS", 50.0),
        ("REJECT", 54.5),
        ("REJECT", 45.5),
        ("INVALID", 50.0),
    ]
    for _ in range(50):
        status, nominal = choice(scenarios)
        height_mm = nominal + uniform(-0.5, 0.5)
        reason = {
            "PASS": "WITHIN_TOLERANCE",
            "REJECT": "TOO_TALL" if height_mm > 50.0 else "TOO_SHORT",
            "INVALID": "DUMMY_DATA",
        }[status]
        cursor.execute(
            """INSERT INTO products
               (status, color, created_at, track_id, height_px, height_mm,
                delta_mm, status_reason, confidence, target_mm,
                tolerance_mm, pixels_per_mm, measure_method)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                status,
                None,
                datetime.now(),
                None,
                height_mm * 10.0,
                height_mm,
                height_mm - 50.0,
                reason,
                1.0,
                50.0,
                2.0,
                10.0,
                "DUMMY_DATA",
            ),
        )

    db.commit()
    db.close()
    print("50 synthetic rows added (measure_method=DUMMY_DATA).")


if __name__ == "__main__":
    main()
