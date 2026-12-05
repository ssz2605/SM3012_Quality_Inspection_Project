import json
import os
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

from vision import calibrate
from vision.calibration import classify_height, is_calibrated, load_config


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.image_path = os.path.join(self.temp_dir.name, "reference.png")
        self.config_path = os.path.join(self.temp_dir.name, "config.json")
        cv2.imwrite(self.image_path, np.zeros((480, 640, 3), dtype=np.uint8))

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_non_interactive_calibration_from_image_coordinates(self):
        argv = [
            "vision.calibrate",
            "--image", self.image_path,
            "--height-mm", "50",
            "--top-y", "100",
            "--bottom-y", "200",
            "--output", self.config_path,
        ]
        with mock.patch("sys.argv", argv):
            calibrate.main()

        with open(self.config_path, "r", encoding="utf-8") as handle:
            saved = json.load(handle)
        self.assertEqual(saved["pixels_per_mm"], 2.0)
        self.assertEqual(saved["reference_height_px"], 100.0)
        self.assertEqual(saved["reference_height_mm"], 50.0)

    def test_invalid_coordinates_are_rejected(self):
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        with self.assertRaises(ValueError):
            calibrate.calibrate_image(frame, 50, 200, 100, self.config_path)

    def test_headless_interactive_mode_points_to_coordinate_path(self):
        argv = [
            "vision.calibrate",
            "--image", self.image_path,
            "--height-mm", "50",
            "--output", self.config_path,
        ]
        with mock.patch("sys.argv", argv), mock.patch.object(
            calibrate, "_run_interactive", side_effect=cv2.error("no GUI")
        ):
            with self.assertRaises(SystemExit) as raised:
                calibrate.main()

        self.assertIn("--top-y", str(raised.exception))

    def test_missing_config_is_safe_and_uncalibrated(self):
        missing_path = os.path.join(self.temp_dir.name, "missing.json")
        config = load_config(missing_path)

        self.assertFalse(is_calibrated(config))
        self.assertEqual(classify_height(50, config), ("INVALID", "CALIBRATION_MISSING"))

    def test_height_above_15cm_is_invalid(self):
        config = {
            "pixels_per_mm": 2.0,
            "target_height_mm": 50.0,
            "tolerance_mm": 2.0,
        }
        self.assertEqual(classify_height(150.1, config), ("INVALID", "HEIGHT_ABOVE_15CM"))

    def test_height_at_15cm_is_not_invalidated_by_limit(self):
        config = {
            "pixels_per_mm": 2.0,
            "target_height_mm": 150.0,
            "tolerance_mm": 2.0,
        }
        self.assertEqual(classify_height(150.0, config), ("PASS", "WITHIN_TOLERANCE"))

    def test_calibration_preserves_direction_configuration(self):
        with open(self.config_path, "w", encoding="utf-8") as handle:
            json.dump({"flow_direction": "left_to_right"}, handle)

        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        calibrate.calibrate_image(frame, 50, 100, 200, self.config_path)

        config = load_config(self.config_path)
        self.assertEqual(config["flow_direction"], "left_to_right")
        self.assertEqual(config["pixels_per_mm"], 2.0)


if __name__ == "__main__":
    unittest.main()
