import datetime
import logging
import os
import statistics
import threading
import time

import cv2
import numpy as np

try:
    from ultralytics import YOLO
except Exception as exc:
    YOLO = None
    YOLO_IMPORT_ERROR = str(exc)

from database.db import get_db
from vision.calibration import (
    classify_height,
    is_calibrated,
    load_config,
    pixels_to_mm,
)

MAX_TRACKED_IDS = 500
MODEL_PATH = os.environ.get("YOLO_WEIGHTS", "best.pt")

STATUS_COLORS = {
    "PASS": (0, 180, 0),
    "REJECT": (0, 0, 220),
    "INVALID": (0, 160, 255),
}


class _PiCameraCapture:
    def __init__(self):
        from picamera2 import Picamera2

        self.camera = Picamera2()
        config = self.camera.create_preview_configuration(
            main={"size": (640, 480), "format": "RGB888"}
        )
        self.camera.configure(config)
        self.camera.start()
        time.sleep(2)

    def read(self):
        rgb = self.camera.capture_array()
        if rgb is None or rgb.size == 0:
            return False, None
        return True, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

    def release(self):
        self.camera.stop()


def candidate_cameras(max_devices=4, selected=0):
    count = max(1, int(max_devices), int(selected) + 1)
    return [
        {
            "index": index,
            "label": f"Camera {index}" + (" (default/system camera)" if index == 0 else ""),
        }
        for index in range(count)
    ]


def _open_camera(camera_index=None):
    source = os.environ.get("CAMERA_SOURCE", "auto").strip().lower()

    if source in ("auto", "picamera", "pi", "csi"):
        try:
            capture = _PiCameraCapture()
            logging.info("Camera opened with picamera2")
            return capture, "picamera2"
        except Exception as exc:
            if source != "auto":
                raise RuntimeError(f"picamera2 requested but unavailable: {exc}") from exc
            logging.warning("picamera2 unavailable (%s); falling back to USB webcam", exc)

    if camera_index is None:
        camera_index = os.environ.get("CAMERA_INDEX", "0")
    try:
        index = int(camera_index)
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"Invalid camera index: {camera_index}") from exc
    if index < 0:
        raise RuntimeError(f"Invalid camera index: {camera_index}")

    capture = cv2.VideoCapture(index)
    if not capture.isOpened() and os.name == "nt":
        capture.release()
        capture = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    if not capture.isOpened():
        capture.release()
        raise RuntimeError(f"Camera index {index} could not be opened")

    capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    logging.info("Camera opened with OpenCV USB capture index %s", index)
    return capture, f"usb:{index}"


class VisionSystem:
    def __init__(self, motor_controller, coordinator=None, model=None, camera=None, config=None):
        self.motor_controller = motor_controller
        self.reject_coordinator = coordinator
        self.config = dict(config) if config is not None else load_config()
        self.camera = camera
        self.camera_source = "injected" if camera is not None else "not_opened"
        self.camera_error = None

        self.model_error = None
        if model is not None:
            self.model = model
        elif YOLO is None:
            self.model = None
            self.model_error = YOLO_IMPORT_ERROR or "ultralytics unavailable"
        else:
            try:
                self.model = YOLO(MODEL_PATH)
            except Exception as exc:
                self.model = None
                self.model_error = str(exc)
                logging.error("YOLO model could not be loaded: %s", exc)

        self.counted_ids = set()
        self.measurements = {}
        self.last_results = []
        self.running = False
        self._thread = None
        self._frame = None
        self._frame_lock = threading.Lock()
        self._camera_lock = threading.Lock()

    def start(self):
        self.running = True
        self._thread = threading.Thread(target=self._update, daemon=True)
        self._thread.start()
        logging.info("VisionSystem started")

    def stop(self):
        self.running = False
        if self._thread:
            self._thread.join(timeout=5)
        if self.camera is not None:
            try:
                self.camera.release()
            except Exception as exc:
                logging.warning("Camera release failed: %s", exc)
            self.camera = None
        logging.info("VisionSystem stopped")

    def get_frame(self):
        with self._frame_lock:
            return self._frame.copy() if self._frame is not None else None

    def get_status(self):
        selected = self.config.get("camera_index", 0)
        try:
            selected = int(selected)
        except (TypeError, ValueError):
            selected = 0
        return {
            "camera_source": self.camera_source,
            "camera_error": self.camera_error,
            "camera_index": selected,
            "available_cameras": self.list_cameras(),
            "model_loaded": self.model is not None,
            "model_error": self.model_error,
            "calibrated": is_calibrated(self.config),
            "counted_products": len(self.counted_ids),
        }

    def list_cameras(self):
        selected = self.config.get("camera_index", 0)
        try:
            selected = int(selected)
        except (TypeError, ValueError):
            selected = 0
        return candidate_cameras(selected=selected)

    def update_config(self, updates):
        self.config.update(updates)

    def set_camera_index(self, camera_index):
        try:
            index = int(camera_index)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid camera index: {camera_index}") from exc
        if index < 0:
            raise ValueError(f"Invalid camera index: {camera_index}")

        with self._camera_lock:
            self.config["camera_index"] = index
            self.camera_error = None
            self.camera_source = "switching"
            old_camera = self.camera
            self.camera = None
            if old_camera is not None:
                try:
                    old_camera.release()
                except Exception as exc:
                    logging.warning("Camera release during switch failed: %s", exc)

            try:
                new_camera, source = _open_camera(index)
            except Exception as exc:
                self.camera_error = str(exc)
                self.camera_source = "not_opened"
                logging.error("Camera index %s could not be opened: %s", index, exc)
                raise RuntimeError(self.camera_error) from exc

            self.camera = new_camera
            self.camera_source = source
            self.camera_error = None

    def _update(self):
        failures = 0
        while self.running:
            with self._camera_lock:
                camera = self.camera
                selected = self.config.get("camera_index", 0)
            if camera is None:
                try:
                    with self._camera_lock:
                        if self.camera is None:
                            self.camera, self.camera_source = _open_camera(selected)
                        camera = self.camera
                        self.camera_error = None
                except Exception as exc:
                    self.camera_error = str(exc)
                    self.camera_source = "not_opened"
                    time.sleep(1.0)
                    continue

            ok, frame = camera.read()
            if not ok or frame is None or frame.size == 0:
                failures += 1
                if failures >= 15:
                    logging.error("Camera stopped returning frames")
                    self.camera_error = "Camera stopped returning frames"
                    with self._camera_lock:
                        bad = self.camera
                        self.camera = None
                    if bad is not None:
                        try:
                            bad.release()
                        except Exception:
                            pass
                    failures = 0
                    time.sleep(0.5)
                    continue
                time.sleep(0.1)
                continue
            failures = 0

            result = None
            if self.model is not None:
                try:
                    result = self.model.track(
                        frame,
                        persist=True,
                        tracker="bytetrack.yaml",
                        verbose=False,
                    )[0]
                except Exception as exc:
                    logging.error("YOLO tracking error: %s", exc)

            frame_results = self._process_frame(frame, result)
            annotated = self._annotate(
                result.plot() if result is not None else frame,
                frame,
                frame_results,
            )
            with self._frame_lock:
                self._frame = annotated

    def _process_frame(self, frame, result):
        frame_results = []
        boxes, ids, classes, confidences = [], [], [], []

        if result is not None and getattr(result, "boxes", None) is not None:
            if result.boxes.id is not None:
                boxes = result.boxes.xyxy.cpu().tolist()
                ids = result.boxes.id.int().cpu().tolist()
                classes = result.boxes.cls.int().cpu().tolist()
                confidences = result.boxes.conf.cpu().tolist()

        frame_h, frame_w = frame.shape[:2]
        trigger_x = int(float(self.config["trigger_x"]))
        zone = float(self.config["measurement_zone_px"])
        flow_direction = str(self.config.get("flow_direction", "right_to_left")).strip().lower()
        if flow_direction not in ("left_to_right", "right_to_left"):
            flow_direction = "right_to_left"

        for index, box in enumerate(boxes):
            obj_id = int(ids[index])
            x1, y1, x2, y2 = map(int, box)
            center_x = (x1 + x2) // 2
            confidence = float(confidences[index]) if index < len(confidences) else 0.0
            inside = x1 >= 0 and y1 >= 0 and x2 <= frame_w and y2 <= frame_h

            if flow_direction == "left_to_right":
                in_sample_zone = trigger_x - zone <= center_x < trigger_x
                passed_trigger = center_x >= trigger_x
            else:
                in_sample_zone = trigger_x < center_x <= trigger_x + zone
                passed_trigger = center_x <= trigger_x

            if in_sample_zone and inside:
                height_px, method = self._measure_height_px(frame, x1, y1, x2, y2)
                if height_px is not None and height_px >= float(self.config["min_box_height_px"]):
                    samples = self.measurements.setdefault(obj_id, [])
                    samples.append((height_px, method))
                    if len(samples) > 30:
                        samples.pop(0)

            if passed_trigger and obj_id not in self.counted_ids:
                if len(self.counted_ids) >= MAX_TRACKED_IDS:
                    self.counted_ids.clear()
                    self.measurements.clear()

                self.counted_ids.add(obj_id)
                inspection = self._evaluate(obj_id, samples=self.measurements.get(obj_id, []),
                                            confidence=confidence, box=(x1, y1, x2, y2))
                self._insert_result(inspection)
                frame_results.append(inspection)

                logging.info(
                    "ID=%s %s height=%s mm reason=%s method=%s",
                    obj_id,
                    inspection["status"],
                    inspection["height_mm"],
                    inspection["reason"],
                    inspection["measure_method"],
                )

                if self.reject_coordinator is not None:
                    self.reject_coordinator.record_inspection(inspection)

        if len(self.measurements) > MAX_TRACKED_IDS * 2:
            for _ in range(len(self.measurements) - MAX_TRACKED_IDS):
                self.measurements.pop(next(iter(self.measurements)))

        self.last_results = frame_results
        return frame_results

    def _measure_height_px(self, frame, x1, y1, x2, y2):
        box_height = float(y2 - y1)
        if box_height <= 0:
            return None, None

        crop = frame[max(0, y1):min(frame.shape[0], y2),
                     max(0, x1):min(frame.shape[1], x2)]
        if crop.size == 0:
            return box_height, "bbox"

        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 50, 150)
        profile = edges.sum(axis=1).astype(float)
        if profile.size < 10 or profile.max() <= 0:
            return box_height, "bbox"

        top_limit = max(1, int(profile.size * 0.35))
        bottom_start = max(0, int(profile.size * 0.65))
        top_idx = int(np.argmax(profile[:top_limit]))
        bottom_idx = bottom_start + int(np.argmax(profile[bottom_start:]))

        if bottom_idx <= top_idx:
            return box_height, "bbox"
        if top_idx > profile.size * 0.25:
            return box_height, "bbox"
        if bottom_idx < profile.size * 0.75:
            return box_height, "bbox"

        refined = float(bottom_idx - top_idx)
        if refined < 0.6 * profile.size:
            return box_height, "bbox"
        return refined, "edge_refined"

    def _evaluate(self, obj_id, samples, confidence, box):
        config = self.config
        heights = [sample[0] for sample in samples]
        method = samples[-1][1] if samples else "bbox"
        height_px = statistics.median(heights) if heights else float(box[3] - box[1])

        inspection = {
            "track_id": obj_id,
            "box": box,
            "status": "INVALID",
            "reason": "UNKNOWN",
            "height_px": height_px,
            "height_mm": None,
            "delta_mm": None,
            "confidence": confidence,
            "measure_method": method,
            "target_mm": float(config["target_height_mm"]),
            "tolerance_mm": float(config["tolerance_mm"]),
            "pixels_per_mm": float(config["pixels_per_mm"]),
            "created_at": datetime.datetime.now(),
        }

        if confidence < float(config["min_confidence"]):
            inspection["reason"] = "LOW_CONFIDENCE"
            return inspection
        if len(heights) < int(config["min_height_samples"]):
            inspection["reason"] = "INSUFFICIENT_SAMPLES"
            return inspection

        mean_height = statistics.fmean(heights)
        if mean_height <= 0:
            inspection["reason"] = "HEIGHT_UNMEASURABLE"
            return inspection
        variation = statistics.pstdev(heights) / mean_height
        if variation > float(config["max_sample_variation"]):
            inspection["reason"] = "UNSTABLE_MEASUREMENT"
            return inspection

        height_mm = pixels_to_mm(height_px, config)
        status, reason = classify_height(height_mm, config)
        inspection["height_mm"] = height_mm
        inspection["status"] = status
        inspection["reason"] = reason
        if status != "INVALID":
            inspection["delta_mm"] = height_mm - float(config["target_height_mm"])
        return inspection

    def _insert_result(self, inspection):
        try:
            db = get_db()
            cursor = db.cursor()
            cursor.execute(
                """
                INSERT INTO products (
                    status, color, created_at, track_id, height_px, height_mm,
                    delta_mm, status_reason, confidence, target_mm,
                    tolerance_mm, pixels_per_mm, measure_method
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    inspection["status"],
                    None,
                    inspection["created_at"],
                    inspection["track_id"],
                    inspection["height_px"],
                    inspection["height_mm"],
                    inspection["delta_mm"],
                    inspection["reason"],
                    inspection["confidence"],
                    inspection["target_mm"],
                    inspection["tolerance_mm"],
                    inspection["pixels_per_mm"],
                    inspection["measure_method"],
                ),
            )
            db.commit()
            db.close()
        except Exception as exc:
            logging.error("Inspection DB insert failed: %s", exc)

    def _annotate(self, frame, source_frame, frame_results):
        trigger_x = int(float(self.config["trigger_x"]))
        cv2.line(frame, (trigger_x, 0), (trigger_x, source_frame.shape[0]), (255, 0, 0), 2)

        for item in frame_results:
            x1, y1, x2, y2 = item.get("box", (0, 0, 0, 0))
            color = STATUS_COLORS.get(item["status"], (255, 255, 255))
            if x2 > x1 and y2 > y1:
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            height_text = (
                f"{item['height_mm']:.1f} mm" if item["height_mm"] is not None else "n/a"
            )
            cv2.putText(
                frame,
                f"ID {item['track_id']} {item['status']} {height_text}",
                (max(5, x1), max(20, y1 - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                color,
                1,
                cv2.LINE_AA,
            )

        calibration_text = (
            f"{self.config['pixels_per_mm']:.3f} px/mm"
            if is_calibrated(self.config)
            else "UNCALIBRATED"
        )
        cv2.putText(
            frame,
            f"Target {self.config['target_height_mm']:.1f} +/- {self.config['tolerance_mm']:.1f} mm | {calibration_text}",
            (10, 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        if self.model is None:
            cv2.putText(
                frame,
                "YOLO MODEL UNAVAILABLE",
                (10, 50),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (0, 0, 220),
                1,
                cv2.LINE_AA,
            )
        cv2.putText(
            frame,
            f"Count: {len(self.counted_ids)}",
            (source_frame.shape[1] - 180, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        return frame
