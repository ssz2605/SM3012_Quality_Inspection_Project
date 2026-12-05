import copy
import json
import math
import os
import re

CONFIG_PATH = os.environ.get("HARDWARE_CONFIG", "hardware.json")

DEFAULT_SETTINGS = {
    "mode": "simulation",
    "serial": {
        "port": "",
        "baud_rate": 115200,
        "timeout_seconds": 2.0,
        "reconnect_interval_seconds": 3.0,
        "max_reconnect_attempts": 0,
    },
    "conveyor": {
        "default_speed": 180,
        "reverse_speed": 120,
        "brake_on_stop": False,
    },
    "servo": {
        "neutral_angle": 10,
        "reject_angle": 80,
        "move_ms": 400,
        "hold_ms": 700,
    },
    "sensors": {
        "entry_name": "entry",
        "reject_name": "reject",
        "debounce_ms": 80,
    },
    "safety": {
        "invalid_policy": "reject",
        "queue_timeout_seconds": 30.0,
        "max_queue_size": 100,
        "unknown_sensor_policy": "log_only",
        "serial_loss_policy": "stop_conveyor",
        "software_estop_requires_resume": True,
    },
    "logging": {
        "level": "INFO",
        "file": "logs/inspection.log",
    },
}

VALID_MODES = {"simulation", "arduino"}
VALID_INVALID_POLICIES = {"pass_through", "reject", "stop_conveyor"}
VALID_UNKNOWN_POLICIES = {"log_only", "stop_conveyor"}
VALID_SERIAL_LOSS_POLICIES = {"log_only", "stop_conveyor"}
VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR"}
VALID_SERIAL_PORT = re.compile(r"^(?:COM[1-9][0-9]*|/dev/[A-Za-z0-9._/-]+)$")


def _deep_merge(base, updates):
    merged = copy.deepcopy(base)
    if not isinstance(updates, dict):
        return merged
    for key, value in updates.items():
        if key not in merged:
            continue
        if isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _number(value, name, lower=None, upper=None, integer=False):
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    if lower is not None and number < lower:
        raise ValueError(f"{name} must be >= {lower}")
    if upper is not None and number > upper:
        raise ValueError(f"{name} must be <= {upper}")
    if integer and int(number) != number:
        raise ValueError(f"{name} must be an integer")
    return number


def validate_settings(settings):
    if not isinstance(settings, dict):
        raise ValueError("hardware settings must be an object")
    if settings.get("mode") not in VALID_MODES:
        raise ValueError(f"mode must be one of {sorted(VALID_MODES)}")

    serial = settings.get("serial", {})
    _number(serial.get("baud_rate"), "serial.baud_rate", 1, None, True)
    _number(serial.get("timeout_seconds"), "serial.timeout_seconds", 0.05, 60.0)
    _number(serial.get("reconnect_interval_seconds"), "serial.reconnect_interval_seconds", 0.0, 60.0)
    _number(serial.get("max_reconnect_attempts"), "serial.max_reconnect_attempts", 0, None, True)
    if not isinstance(serial.get("port", ""), str):
        raise ValueError("serial.port must be a string")
    port = serial.get("port", "").strip()
    if settings["mode"] == "arduino":
        if not port:
            raise ValueError("serial.port is required when mode is 'arduino'")
        if not VALID_SERIAL_PORT.match(port):
            raise ValueError(
                "serial.port must look like 'COM3' or '/dev/ttyUSB0' when "
                "mode is 'arduino'"
            )

    conveyor = settings.get("conveyor", {})
    _number(conveyor.get("default_speed"), "conveyor.default_speed", 0, 255, True)
    _number(conveyor.get("reverse_speed"), "conveyor.reverse_speed", 0, 255, True)
    if not isinstance(conveyor.get("brake_on_stop"), bool):
        raise ValueError("conveyor.brake_on_stop must be a boolean")

    servo = settings.get("servo", {})
    _number(servo.get("neutral_angle"), "servo.neutral_angle", 0, 180, True)
    _number(servo.get("reject_angle"), "servo.reject_angle", 0, 180, True)
    _number(servo.get("move_ms"), "servo.move_ms", 0, 10000, True)
    _number(servo.get("hold_ms"), "servo.hold_ms", 0, 10000, True)

    sensors = settings.get("sensors", {})
    if not isinstance(sensors.get("entry_name"), str) or not sensors["entry_name"].strip():
        raise ValueError("sensors.entry_name must be a non-empty string")
    if not isinstance(sensors.get("reject_name"), str) or not sensors["reject_name"].strip():
        raise ValueError("sensors.reject_name must be a non-empty string")
    _number(sensors.get("debounce_ms"), "sensors.debounce_ms", 0, 5000, True)

    safety = settings.get("safety", {})
    if safety.get("invalid_policy") not in VALID_INVALID_POLICIES:
        raise ValueError(f"safety.invalid_policy must be one of {sorted(VALID_INVALID_POLICIES)}")
    if safety.get("unknown_sensor_policy") not in VALID_UNKNOWN_POLICIES:
        raise ValueError(f"safety.unknown_sensor_policy must be one of {sorted(VALID_UNKNOWN_POLICIES)}")
    if safety.get("serial_loss_policy") not in VALID_SERIAL_LOSS_POLICIES:
        raise ValueError(f"safety.serial_loss_policy must be one of {sorted(VALID_SERIAL_LOSS_POLICIES)}")
    _number(safety.get("queue_timeout_seconds"), "safety.queue_timeout_seconds", 0.1, None)
    _number(safety.get("max_queue_size"), "safety.max_queue_size", 1, None, True)
    if not isinstance(safety.get("software_estop_requires_resume"), bool):
        raise ValueError("safety.software_estop_requires_resume must be a boolean")

    logging_settings = settings.get("logging", {})
    if logging_settings.get("level") not in VALID_LOG_LEVELS:
        raise ValueError(f"logging.level must be one of {sorted(VALID_LOG_LEVELS)}")
    if not isinstance(logging_settings.get("file"), str) or not logging_settings["file"].strip():
        raise ValueError("logging.file must be a non-empty string")

    return settings


def load_hardware_settings(path=None, require_file=False):
    path = path or CONFIG_PATH
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            stored = json.load(handle)
        settings = _deep_merge(settings, stored)
    except FileNotFoundError as exc:
        if require_file:
            raise ValueError(f"Hardware settings file not found: {path}") from exc
    except (OSError, ValueError) as exc:
        raise ValueError(f"Could not load hardware settings from {path}: {exc}") from exc

    env_mode = os.environ.get("HARDWARE_MODE")
    if env_mode:
        settings["mode"] = env_mode.strip().lower()
    env_port = os.environ.get("ARDUINO_PORT")
    if env_port:
        settings["serial"]["port"] = env_port.strip()
    env_baud = os.environ.get("ARDUINO_BAUD")
    if env_baud:
        settings["serial"]["baud_rate"] = env_baud

    return validate_settings(settings)


def save_hardware_settings(updates, path=None):
    path = path or CONFIG_PATH
    current = load_hardware_settings(path)
    merged = _deep_merge(current, updates)
    validate_settings(merged)
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(merged, handle, indent=2)
    return merged


def public_settings(settings):
    return copy.deepcopy(settings)
