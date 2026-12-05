import copy
import unittest

from hardware import DEFAULT_SETTINGS
from hardware.coordinator import RejectCoordinator
from hardware.settings import validate_settings
from hardware.simulation import SimulationController


def make_settings(**overrides):
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    settings["serial"]["port"] = "COM9"
    for section, values in overrides.items():
        if isinstance(values, dict):
            settings[section].update(values)
        else:
            settings[section] = values
    return validate_settings(settings)


def inspection(status, track_id=1, reason="TEST"):
    return {
        "track_id": track_id,
        "status": status,
        "reason": reason,
        "height_mm": 50.0,
    }


class RejectCoordinatorTests(unittest.TestCase):
    def test_pass_is_allowed_only_at_reject_sensor(self):
        settings = make_settings()
        hardware = SimulationController(settings)
        coordinator = RejectCoordinator(hardware, settings)
        hardware.inject_sensor("entry", True)
        coordinator.record_inspection(inspection("PASS"))
        self.assertEqual(len(hardware.reject_calls), 0)
        hardware.inject_sensor("reject", True)
        events = hardware.poll_events()
        for event in events:
            coordinator.handle_event(event)
        self.assertEqual(len(hardware.reject_calls), 0)
        self.assertEqual(coordinator.counters["passes_allowed"], 1)

    def test_reject_is_queued_until_reject_sensor(self):
        settings = make_settings()
        hardware = SimulationController(settings)
        coordinator = RejectCoordinator(hardware, settings)
        hardware.inject_sensor("entry", True)
        coordinator.record_inspection(inspection("REJECT", reason="TOO_TALL"))
        self.assertEqual(len(hardware.reject_calls), 0)
        hardware.inject_sensor("reject", True)
        for event in hardware.poll_events():
            coordinator.handle_event(event)
        self.assertEqual(len(hardware.reject_calls), 1)
        self.assertEqual(coordinator.counters["rejects_fired"], 1)
        self.assertEqual(coordinator.last_action["action"], "REJECT_FIRED")

    def test_invalid_pass_through_policy(self):
        settings = make_settings(safety={"invalid_policy": "pass_through"})
        hardware = SimulationController(settings)
        coordinator = RejectCoordinator(hardware, settings)
        hardware.inject_sensor("entry", True)
        coordinator.record_inspection(inspection("INVALID", reason="LOW_CONFIDENCE"))
        hardware.inject_sensor("reject", True)
        for event in hardware.poll_events():
            coordinator.handle_event(event)
        self.assertEqual(len(hardware.reject_calls), 0)

    def test_invalid_reject_policy(self):
        settings = make_settings(safety={"invalid_policy": "reject"})
        hardware = SimulationController(settings)
        coordinator = RejectCoordinator(hardware, settings)
        hardware.inject_sensor("entry", True)
        coordinator.record_inspection(inspection("INVALID", reason="UNSTABLE_MEASUREMENT"))
        hardware.inject_sensor("reject", True)
        for event in hardware.poll_events():
            coordinator.handle_event(event)
        self.assertEqual(len(hardware.reject_calls), 1)

    def test_multiple_objects_keep_fifo_order(self):
        settings = make_settings()
        hardware = SimulationController(settings)
        coordinator = RejectCoordinator(hardware, settings)
        hardware.inject_sensor("entry", True)
        hardware.inject_sensor("entry", False)
        hardware.inject_sensor("entry", True)
        hardware.poll_events()
        coordinator.record_inspection(inspection("PASS", track_id=10))
        coordinator.record_inspection(inspection("REJECT", track_id=11))
        self.assertEqual(len(hardware.reject_calls), 0)
        hardware.inject_sensor("reject", True)
        for event in hardware.poll_events():
            coordinator.handle_event(event)
        self.assertEqual(len(hardware.reject_calls), 0)
        hardware.inject_sensor("reject", False)
        hardware.inject_sensor("reject", True)
        for event in hardware.poll_events():
            coordinator.handle_event(event)
        self.assertEqual(len(hardware.reject_calls), 1)
        self.assertEqual(coordinator.last_action["details"]["track_id"], 11)

    def test_estop_clears_queue(self):
        settings = make_settings()
        hardware = SimulationController(settings)
        coordinator = RejectCoordinator(hardware, settings)
        coordinator.record_inspection(inspection("REJECT"))
        self.assertEqual(coordinator.get_status()["queue_size"], 1)
        hardware.set_estop(True)
        for event in hardware.poll_events():
            coordinator.handle_event(event)
        self.assertEqual(coordinator.get_status()["queue_size"], 0)
        self.assertEqual(coordinator.last_action["action"], "ESTOP_ACTIVE")

    def test_serial_loss_stops_conveyor(self):
        settings = make_settings()
        hardware = SimulationController(settings)
        coordinator = RejectCoordinator(hardware, settings)
        hardware.start_system()
        self.assertTrue(hardware.get_status()["main"])
        from hardware.base import HardwareEvent
        coordinator.handle_event(HardwareEvent("connection", "serial", False, "lost"))
        self.assertFalse(hardware.get_status()["main"])
        self.assertEqual(coordinator.last_action["action"], "FAULT")


if __name__ == "__main__":
    unittest.main()
