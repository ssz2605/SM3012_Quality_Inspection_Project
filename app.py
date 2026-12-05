import atexit
import logging
import os

from flask import Flask, Response, render_template

try:
    from flask_cors import CORS
except Exception:
    CORS = None

from database.db import init_db
from hardware import create_hardware_controller, load_hardware_settings
from hardware.coordinator import RejectCoordinator
from routes.calibration import init_calibration_routes
from routes.control import init_control_routes
from routes.hardware import init_hardware_routes
from routes.report import report_bp
from routes.stats import stats_bp
from vision.detector import VisionSystem
from vision.stream import gen_frames_direct


def configure_logging(settings):
    logging_settings = settings["logging"]
    handlers = [logging.StreamHandler()]
    log_file = logging_settings["file"]
    if log_file:
        try:
            directory = os.path.dirname(os.path.abspath(log_file))
            if directory:
                os.makedirs(directory, exist_ok=True)
            handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
        except OSError as exc:
            handlers[0].write(f"Could not open log file {log_file}: {exc}\n")
    logging.basicConfig(
        level=getattr(logging, logging_settings["level"]),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=handlers,
        force=True,
    )


def create_app(hardware_settings=None, settings_path=None, serial_factory=None, start_vision=True):
    app = Flask(__name__)
    app.config["SECRET_KEY"] = "graduation-project-secret"

    settings_path = settings_path or os.environ.get("HARDWARE_CONFIG", "hardware.json")
    settings = hardware_settings or load_hardware_settings(
        settings_path,
        require_file=bool(os.environ.get("HARDWARE_CONFIG")),
    )
    configure_logging(settings)

    try:
        init_db()
        logging.info("Database initialized successfully")
    except Exception as exc:
        logging.error("Database initialization failed: %s", exc)

    hardware = create_hardware_controller(settings, serial_factory=serial_factory)
    coordinator = RejectCoordinator(hardware, settings)
    hardware.connect()
    if settings["mode"] == "arduino" and not hardware.is_connected():
        logging.error(
            "Arduino mode is configured but the serial port is unavailable: %s",
            hardware.get_status().get("hardware_error"),
        )
    coordinator.start()

    vision_system = VisionSystem(hardware, coordinator=coordinator)
    if start_vision:
        vision_system.start()

    app.config["VISION_SYSTEM"] = vision_system
    app.config["HARDWARE_CONTROLLER"] = hardware
    app.config["REJECT_COORDINATOR"] = coordinator
    app.config["HARDWARE_SETTINGS_PATH"] = settings_path

    app.register_blueprint(
        init_control_routes(hardware, coordinator),
        url_prefix="/api/control",
    )
    app.register_blueprint(
        init_hardware_routes(hardware, coordinator, settings_path=settings_path),
        url_prefix="/api/hardware",
    )
    app.register_blueprint(stats_bp, url_prefix="/api/stats")
    app.register_blueprint(report_bp, url_prefix="/api")
    app.register_blueprint(
        init_calibration_routes(vision_system),
        url_prefix="/api/calibration",
    )

    @app.route("/video_feed")
    def video_feed():
        return Response(
            gen_frames_direct(app.config["VISION_SYSTEM"]),
            mimetype="multipart/x-mixed-replace; boundary=frame",
        )

    @app.route("/")
    def home():
        return render_template("login.html")

    @app.route("/login.html")
    def login():
        return render_template("login.html")

    @app.route("/dashboard.html")
    def dashboard_page():
        return render_template("dashboard.html")

    def shutdown():
        coordinator.stop()
        vision_system.stop()
        hardware.cleanup()

    atexit.register(shutdown)

    return app


if __name__ == "__main__":
    app = create_app()
    if CORS is not None:
        CORS(app)
    else:
        logging.warning("flask-cors is not installed; CORS headers disabled")
    app.run(host="0.0.0.0", port=5000, threaded=True)
