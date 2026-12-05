from flask import Blueprint, jsonify, request
from vision.calibration import is_calibrated, load_config, save_config


def init_calibration_routes(vision_system):
    blueprint = Blueprint("calibration", __name__)

    @blueprint.route("", methods=["GET"])
    def get_settings():
        config = load_config()
        return jsonify({
            "config": config,
            "calibrated": is_calibrated(config),
            "runtime": vision_system.get_status(),
        }), 200

    @blueprint.route("", methods=["POST"])
    def update_settings():
        payload = request.get_json(silent=True) or {}
        try:
            config = save_config(payload)
        except (ValueError, OSError) as exc:
            return jsonify({"error": str(exc)}), 400

        camera_error = None
        if "camera_index" in payload:
            try:
                vision_system.set_camera_index(config.get("camera_index", 0))
            except Exception as exc:
                camera_error = str(exc)
        else:
            vision_system.update_config(config)

        response = {
            "config": config,
            "calibrated": is_calibrated(config),
            "runtime": vision_system.get_status(),
        }
        if camera_error:
            response["camera_error"] = camera_error
            return jsonify(response), 400
        return jsonify(response), 200

    return blueprint
