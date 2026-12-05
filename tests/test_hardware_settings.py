import copy
import os
import tempfile
import unittest
from unittest import mock

from hardware import DEFAULT_SETTINGS, create_hardware_controller
from hardware.settings import load_hardware_settings, validate_settings


def make_settings(**updates):
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    settings.update(updates)
    return settings


class HardwareSettingsTests(unittest.TestCase):
    def test_default_invalid_policy_does_not_pass_invalid_products(self):
        self.assertEqual(DEFAULT_SETTINGS["safety"]["invalid_policy"], "reject")

    def test_arduino_mode_requires_valid_serial_port(self):
        settings = make_settings(mode="arduino")
        settings["serial"]["port"] = ""
        with self.assertRaises(ValueError):
            validate_settings(settings)

        settings["serial"]["port"] = "not-a-port"
        with self.assertRaises(ValueError):
            validate_settings(settings)

        settings["serial"]["port"] = "COM3"
        self.assertEqual(validate_settings(settings)["mode"], "arduino")

    def test_arduino_example_is_valid_and_does_not_select_simulation(self):
        example = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "hardware.arduino.example.json")
        )
        with mock.patch.dict(
            os.environ,
            {"HARDWARE_MODE": "", "ARDUINO_PORT": "", "ARDUINO_BAUD": ""},
        ):
            settings = load_hardware_settings(example)
        self.assertEqual(settings["mode"], "arduino")
        self.assertEqual(settings["serial"]["port"], "COM3")
        self.assertEqual(settings["safety"]["invalid_policy"], "reject")

        controller = create_hardware_controller(settings)
        self.assertEqual(controller.mode, "arduino")

    def test_explicit_missing_config_does_not_fall_back_to_simulation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            missing = os.path.join(temp_dir, "missing-hardware.json")
            with self.assertRaises(ValueError):
                load_hardware_settings(missing, require_file=True)


if __name__ == "__main__":
    unittest.main()
