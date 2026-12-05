EXTRA_COLUMNS = {
    "track_id": "INTEGER",
    "height_px": "REAL",
    "height_mm": "REAL",
    "delta_mm": "REAL",
    "status_reason": "TEXT",
    "confidence": "REAL",
    "target_mm": "REAL",
    "tolerance_mm": "REAL",
    "pixels_per_mm": "REAL",
    "measure_method": "TEXT",
}


def create_tables(db):
    cursor = db.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        status TEXT,
        color TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)

    columns = {row[1] for row in cursor.execute("PRAGMA table_info(products)")}
    for name, declaration in EXTRA_COLUMNS.items():
        if name not in columns:
            cursor.execute(f"ALTER TABLE products ADD COLUMN {name} {declaration}")

    db.commit()
