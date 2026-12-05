import copy
import json
import os
import tempfile
import time
import unittest

from app import create_app
from hardware import DEFAULT_SETTINGS
from hardware.settings import validate_settings


class AppSimulationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.settings_path = os.path.join(self.temp_dir.name, "hardware.json")
        settings = copy.deepcopy(DEFAULT_SETTINGS)
        settings = validate_settings(settings)
        with open(self.settings_path, "w", encoding="utf-8") as handle:
            json.dump(settings, handle, indent=2)
        self.app = create_app(
            hardware_settings=settings,
            settings_path=self.settings_path,
            start_vision=False,
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.app.config["REJECT_COORDINATOR"].stop()
        self.app.config["HARDWARE_CONTROLLER"].cleanup()
        self.temp_dir.cleanup()

    def test_control_status_endpoint(self):
        response = self.client.get("/api/control/status")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertIn("main", payload)
        self.assertIn("connected", payload)
        self.assertIn("reject_coordinator", payload)

    def test_simulation_sensor_and_queue_status(self):
        response = self.client.post(
            "/api/hardware/simulate/sensor",
            json={"name": "entry", "active": True},
        )
        self.assertEqual(response.status_code, 200)
        time.sleep(0.1)
        queue = self.client.get("/api/hardware/queue").get_json()
        self.assertEqual(queue["pending_entries"], 1)

    def test_hardware_settings_update(self):
        response = self.client.post(
            "/api/hardware/config",
            json={"settings": {"safety": {"invalid_policy": "reject"}}},
        )
        self.assertEqual(response.status_code, 200)
        config = self.client.get("/api/hardware/config").get_json()
        self.assertEqual(config["settings"]["safety"]["invalid_policy"], "reject")

    def test_physical_estop_blocks_software_resume(self):
        response = self.client.post("/api/hardware/simulate/estop", json={"active": True})
        self.assertEqual(response.status_code, 200)
        time.sleep(0.1)
        blocked = self.client.post("/api/control/resume")
        self.assertEqual(blocked.status_code, 403)
        self.client.post("/api/hardware/simulate/estop", json={"active": False})
        time.sleep(0.1)
        resumed = self.client.post("/api/control/resume")
        self.assertEqual(resumed.status_code, 200)


if __name__ == "__main__":
    unittest.main()
