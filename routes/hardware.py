from flask import Blueprint, jsonify, request

from hardware.settings import public_settings, save_hardware_settings


def _replace_settings(target, source):
    target.clear()
    target.update(source)


def init_hardware_routes(hardware, coordinator, settings_path=None):
    hardware_bp = Blueprint("hardware", __name__)

    @hardware_bp.route("/config", methods=["GET"])
    def get_config():
        return jsonify({
            "settings": public_settings(hardware.settings),
            "connected": hardware.is_connected(),
        }), 200

    @hardware_bp.route("/config", methods=["POST"])
    def update_config():
        payload = request.get_json(silent=True) or {}
        updates = payload.get("settings", payload)
        if not isinstance(updates, dict):
            return jsonify({"error": "settings must be an object"}), 400
        if "mode" in updates and str(updates["mode"]).lower() != hardware.mode:
            return jsonify({"error": "changing hardware mode requires an application restart"}), 400
        try:
            saved = save_hardware_settings(updates, path=settings_path)
        except (ValueError, OSError) as exc:
            return jsonify({"error": str(exc)}), 400
        _replace_settings(hardware.settings, saved)
        coordinator.apply_settings(hardware.settings)
        if hardware.mode == "arduino":
            hardware.disconnect()
            hardware.connect()
        return jsonify({
            "settings": public_settings(saved),
            "connected": hardware.is_connected(),
        }), 200

    @hardware_bp.route("/connect", methods=["POST"])
    def connect():
        status = hardware.connect()
        return jsonify({"message": "connect requested", **status}), 200

    @hardware_bp.route("/disconnect", methods=["POST"])
    def disconnect():
        status = hardware.disconnect()
        return jsonify({"message": "disconnected", **status}), 200

    @hardware_bp.route("/queue", methods=["GET"])
    def queue_status():
        return jsonify(coordinator.get_status()), 200

    @hardware_bp.route("/queue/reset", methods=["POST"])
    def reset_queue():
        coordinator.reset()
        return jsonify(coordinator.get_status()), 200

    @hardware_bp.route("/simulate/sensor", methods=["POST"])
    def simulate_sensor():
        if hardware.mode != "simulation" or not hasattr(hardware, "inject_sensor"):
            return jsonify({"error": "sensor injection is only available in simulation mode"}), 400
        payload = request.get_json(silent=True) or {}
        name = payload.get("name")
        active = payload.get("active")
        if not name or not isinstance(active, bool):
            return jsonify({"error": "name and boolean active are required"}), 400
        try:
            status = hardware.inject_sensor(name, active)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify(status), 200

    @hardware_bp.route("/simulate/estop", methods=["POST"])
    def simulate_estop():
        if hardware.mode != "simulation" or not hasattr(hardware, "set_estop"):
            return jsonify({"error": "estop injection is only available in simulation mode"}), 400
        payload = request.get_json(silent=True) or {}
        active = payload.get("active")
        if not isinstance(active, bool):
            return jsonify({"error": "boolean active is required"}), 400
        return jsonify(hardware.set_estop(active)), 200

    return hardware_bp
