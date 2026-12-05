import json
import math
import os

CONFIG_PATH = os.environ.get("INSPECTION_CONFIG", "config.json")

FLOW_DIRECTIONS = {"left_to_right", "right_to_left"}

DEFAULT_CONFIG = {
    "pixels_per_mm": 0.0,
    "reference_height_mm": 0.0,
    "reference_height_px": 0.0,
    "target_height_mm": 50.0,
    "tolerance_mm": 2.0,
    "trigger_x": 150,
    "min_confidence": 0.5,
    "min_height_samples": 3,
    "measurement_zone_px": 120,
    "min_box_height_px": 20,
    "max_sample_variation": 0.2,
    "flow_direction": "right_to_left",
    "camera_index": 0,
}

NUMERIC_FIELDS = {
    "pixels_per_mm": (0.0, None),
    "reference_height_mm": (0.0, None),
    "reference_height_px": (0.0, None),
    "target_height_mm": (0.001, None),
    "tolerance_mm": (0.0, None),
    "trigger_x": (1.0, None),
    "min_confidence": (0.0, 1.0),
    "min_height_samples": (1.0, None),
    "measurement_zone_px": (0.0, None),
    "min_box_height_px": (1.0, None),
    "max_sample_variation": (0.001, None),
    "camera_index": (0.0, None),
}


def load_config(path=None):
    path = path or CONFIG_PATH
    config = dict(DEFAULT_CONFIG)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            stored = json.load(handle)
        if isinstance(stored, dict):
            for key in DEFAULT_CONFIG:
                if key in stored and _valid(key, stored[key]):
                    value = stored[key]
                    if key == "flow_direction":
                        value = str(value).strip().lower()
                    config[key] = value
    except FileNotFoundError:
        pass
    except Exception as exc:
        print(f"Config load failed, using defaults: {exc}")
    return config


def save_config(updates, path=None):
    path = path or CONFIG_PATH
    config = load_config(path)
    changes = {}
    for key, value in updates.items():
        if key not in DEFAULT_CONFIG:
            continue
        if not _valid(key, value):
            raise ValueError(f"Invalid value for {key}: {value}")
        if key == "flow_direction":
            changes[key] = str(value).strip().lower()
        elif key == "camera_index":
            changes[key] = int(float(value))
        else:
            changes[key] = float(value) if key in NUMERIC_FIELDS else value
    config.update(changes)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2)
    return config


def is_calibrated(config):
    return float(config.get("pixels_per_mm", 0.0) or 0.0) > 0.0


def calibrate_from_points(top_y, bottom_y, reference_height_mm):
    reference_height_mm = float(reference_height_mm)
    if reference_height_mm <= 0:
        raise ValueError("Reference height must be greater than zero")
    height_px = abs(float(bottom_y) - float(top_y))
    if height_px <= 0:
        raise ValueError("Reference pixel height must be greater than zero")
    return {
        "reference_height_px": height_px,
        "reference_height_mm": reference_height_mm,
        "pixels_per_mm": height_px / reference_height_mm,
    }


def pixels_to_mm(height_px, config):
    px_per_mm = float(config.get("pixels_per_mm", 0.0) or 0.0)
    if px_per_mm <= 0 or not math.isfinite(px_per_mm):
        return None
    if height_px is None or not math.isfinite(float(height_px)):
        return None
    return float(height_px) / px_per_mm


MAX_HEIGHT_MM = 150.0


def classify_height(height_mm, config):
    if not is_calibrated(config):
        return "INVALID", "CALIBRATION_MISSING"
    if height_mm is None or not math.isfinite(height_mm) or height_mm <= 0:
        return "INVALID", "HEIGHT_UNMEASURABLE"
    if float(height_mm) > MAX_HEIGHT_MM:
        return "INVALID", "HEIGHT_ABOVE_15CM"

    target = float(config["target_height_mm"])
    tolerance = float(config["tolerance_mm"])
    delta = height_mm - target

    if abs(delta) <= tolerance:
        return "PASS", "WITHIN_TOLERANCE"
    if delta > 0:
        return "REJECT", "TOO_TALL"
    return "REJECT", "TOO_SHORT"


def _valid(key, value):
    if key == "flow_direction":
        return isinstance(value, str) and value.strip().lower() in FLOW_DIRECTIONS
    if key not in NUMERIC_FIELDS:
        return False
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    if not math.isfinite(number):
        return False
    lower, upper = NUMERIC_FIELDS[key]
    if number < lower:
        return False
    if upper is not None and number > upper:
        return False
    return True
