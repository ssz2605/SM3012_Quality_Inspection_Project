from flask import Blueprint, jsonify


def init_control_routes(motor_controller, coordinator=None):
    control_bp = Blueprint("control", __name__)

    @control_bp.route("/toggle-main", methods=["POST"])
    def toggle_main_line():
        state = motor_controller.toggle_motor("main")
        return jsonify({"main_motor": state}), 200

    @control_bp.route("/toggle-bad", methods=["POST"])
    def toggle_bad_line():
        state = motor_controller.toggle_motor("bad")
        return jsonify({"bad_motor": state}), 200

    @control_bp.route("/run-pusher", methods=["POST"])
    def run_pusher():
        accepted = motor_controller.reject_now()
        hold_ms = int(motor_controller.settings["servo"]["hold_ms"])
        return jsonify({
            "message": "Pusher started" if accepted else "Pusher not activated",
            "accepted": bool(accepted),
            "duration_ms": hold_ms,
        }), (200 if accepted else 503)

    @control_bp.route("/stop-pusher", methods=["POST"])
    def stop_pusher():
        state = motor_controller.stop_pusher()
        return jsonify({
            "message": "Pusher stopped",
            "pusher_motor": state,
        }), 200

    @control_bp.route("/emergency", methods=["POST"])
    def emergency():
        status = motor_controller.emergency_stop()
        if coordinator is not None:
            coordinator.reset()
        return jsonify({
            "message": "EMERGENCY STOP ACTIVATED",
            **status,
        }), 200

    @control_bp.route("/resume", methods=["POST"])
    def resume():
        accepted = motor_controller.resume()
        return jsonify({
            "message": "RESUMED" if accepted else "RESUME BLOCKED",
            "accepted": bool(accepted),
            **motor_controller.get_status(),
        }), (200 if accepted else 403)

    @control_bp.route("/status", methods=["GET"])
    def status():
        payload = motor_controller.get_status()
        if coordinator is not None:
            payload["reject_coordinator"] = coordinator.get_status()
        return jsonify(payload), 200

    return control_bp
