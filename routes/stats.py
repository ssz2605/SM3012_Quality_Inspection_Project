from flask import Blueprint, jsonify
from database.db import get_db
import logging

stats_bp = Blueprint("stats", __name__)


@stats_bp.route("/summary", methods=["GET"])
def summary():
    db = None
    try:
        db = get_db()
        cursor = db.cursor()

        cursor.execute("""
            SELECT
                SUM(CASE WHEN status IN ('PASS','OK') THEN 1 ELSE 0 END) as pass_count,
                SUM(CASE WHEN status IN ('REJECT','NOT_OK') THEN 1 ELSE 0 END) as reject_count,
                SUM(CASE WHEN status='INVALID' THEN 1 ELSE 0 END) as invalid_count,
                SUM(CASE WHEN status NOT IN ('PASS','OK','REJECT','NOT_OK','INVALID')
                              OR status IS NULL
                         THEN 1 ELSE 0 END) as legacy_count
            FROM products
        """)

        pass_count, reject_count, invalid_count, legacy_count = cursor.fetchone()
        pass_count = pass_count or 0
        reject_count = reject_count or 0
        invalid_count = invalid_count or 0
        legacy_count = legacy_count or 0
        total = pass_count + reject_count + invalid_count

        return jsonify({
            "total": total,
            "pass": pass_count,
            "reject": reject_count,
            "invalid": invalid_count,
            "legacy": legacy_count,
            "pass_rate": round((pass_count / total * 100), 1) if total else 0,
            "reject_rate": round((reject_count / total * 100), 1) if total else 0,
            "ok": pass_count,
            "not_ok": reject_count,
        }), 200

    except Exception as exc:
        logging.exception("Stats Error: %s", exc)
        return jsonify({"error": "Failed to fetch statistics"}), 500
    finally:
        if db:
            db.close()


@stats_bp.route("/monthly", methods=["GET"])
def monthly_stats():
    db = None
    try:
        db = get_db()
        cursor = db.cursor()

        cursor.execute("""
            SELECT
                strftime('%Y-%m', created_at) as month,
                SUM(CASE WHEN status IN ('PASS','OK') THEN 1 ELSE 0 END) as pass_count,
                SUM(CASE WHEN status IN ('REJECT','NOT_OK') THEN 1 ELSE 0 END) as reject_count,
                SUM(CASE WHEN status='INVALID' THEN 1 ELSE 0 END) as invalid_count
            FROM products
            WHERE created_at IS NOT NULL
              AND status IN ('PASS','OK','REJECT','NOT_OK','INVALID')
            GROUP BY month
            ORDER BY month ASC
        """)

        rows = cursor.fetchall()
        return jsonify({
            "months": [row[0] for row in rows],
            "pass": [row[1] or 0 for row in rows],
            "reject": [row[2] or 0 for row in rows],
            "invalid": [row[3] or 0 for row in rows],
        }), 200

    except Exception as exc:
        logging.exception("Monthly Stats Error: %s", exc)
        return jsonify({"error": "failed"}), 500
    finally:
        if db:
            db.close()


@stats_bp.route("/weekly", methods=["GET"])
def weekly_stats():
    db = None
    try:
        db = get_db()
        cursor = db.cursor()

        cursor.execute("""
            SELECT
                strftime('%Y', created_at) || '-W' ||
                printf('%02d', CAST(strftime('%W', created_at) AS INTEGER)) as week,
                SUM(CASE WHEN status IN ('PASS','OK') THEN 1 ELSE 0 END) as pass_count,
                SUM(CASE WHEN status IN ('REJECT','NOT_OK') THEN 1 ELSE 0 END) as reject_count,
                SUM(CASE WHEN status='INVALID' THEN 1 ELSE 0 END) as invalid_count
            FROM products
            WHERE created_at IS NOT NULL
              AND status IN ('PASS','OK','REJECT','NOT_OK','INVALID')
            GROUP BY week
            ORDER BY week ASC
        """)

        rows = cursor.fetchall()
        return jsonify({
            "weeks": [row[0] for row in rows],
            "pass": [row[1] or 0 for row in rows],
            "reject": [row[2] or 0 for row in rows],
            "invalid": [row[3] or 0 for row in rows],
        }), 200

    except Exception as exc:
        logging.exception("Weekly Stats Error: %s", exc)
        return jsonify({"error": "failed"}), 500
    finally:
        if db:
            db.close()
