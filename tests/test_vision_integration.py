import copy
import unittest

import numpy as np

from vision.calibration import DEFAULT_CONFIG
from vision.detector import VisionSystem


class FakeTensor:
    def __init__(self, data):
        self.data = data

    def cpu(self):
        return self

    def int(self):
        return self

    def tolist(self):
        return self.data


class FakeBoxes:
    def __init__(self, xyxy):
        self.id = FakeTensor([1])
        self.xyxy = FakeTensor([xyxy])
        self.cls = FakeTensor([0])
        self.conf = FakeTensor([0.9])


class FakeResult:
    def __init__(self, xyxy):
        self.boxes = FakeBoxes(xyxy)


class FakeController:
    def __init__(self):
        self.called = False

    def reject_now(self):
        self.called = True
        return True


class FakeCoordinator:
    def __init__(self):
        self.records = []

    def record_inspection(self, inspection):
        self.records.append(inspection)


class VisionIntegrationTests(unittest.TestCase):
    def _config(self, flow_direction, **overrides):
        config = copy.deepcopy(DEFAULT_CONFIG)
        config.update({
            "pixels_per_mm": 2.0,
            "reference_height_mm": 50.0,
            "reference_height_px": 100.0,
            "min_confidence": 0.0,
            "min_height_samples": 1,
            "max_sample_variation": 1.0,
            "flow_direction": flow_direction,
        })
        config.update(overrides)
        return config

    def _cross(self, flow_direction, first_box, second_box, **overrides):
        config = self._config(flow_direction, **overrides)
        controller = FakeController()
        coordinator = FakeCoordinator()
        vision = VisionSystem(controller, coordinator=coordinator, model=None, config=config)
        vision._insert_result = lambda inspection: None
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        vision._process_frame(frame, FakeResult(first_box))
        vision._process_frame(frame, FakeResult(second_box))
        return controller, coordinator

    def test_reject_is_not_actuated_at_camera_trigger(self):
        controller, coordinator = self._cross(
            "right_to_left",
            [150, 100, 250, 200],
            [100, 100, 200, 200],
        )

        self.assertEqual(len(coordinator.records), 1)
        self.assertEqual(coordinator.records[0]["status"], "PASS")
        self.assertFalse(controller.called)

    def test_left_to_right_flow_samples_before_trigger(self):
        controller, coordinator = self._cross(
            "left_to_right",
            [50, 100, 150, 200],
            [100, 100, 200, 200],
        )

        self.assertEqual(len(coordinator.records), 1)
        self.assertEqual(coordinator.records[0]["status"], "PASS")
        self.assertEqual(coordinator.records[0]["reason"], "WITHIN_TOLERANCE")
        self.assertFalse(controller.called)

    def test_left_to_right_flow_rejects_tall_product(self):
        _, coordinator = self._cross(
            "left_to_right",
            [50, 80, 150, 220],
            [100, 80, 200, 220],
        )

        self.assertEqual(len(coordinator.records), 1)
        self.assertEqual(coordinator.records[0]["status"], "REJECT")
        self.assertEqual(coordinator.records[0]["reason"], "TOO_TALL")

    def test_insufficient_samples_is_invalid_for_both_directions(self):
        cases = [
            ("right_to_left", [150, 100, 250, 200], [100, 100, 200, 200]),
            ("left_to_right", [50, 100, 150, 200], [100, 100, 200, 200]),
        ]
        for flow_direction, first_box, second_box in cases:
            with self.subTest(flow_direction=flow_direction):
                _, coordinator = self._cross(
                    flow_direction,
                    first_box,
                    second_box,
                    min_height_samples=3,
                )
                self.assertEqual(len(coordinator.records), 1)
                self.assertEqual(coordinator.records[0]["status"], "INVALID")
                self.assertEqual(coordinator.records[0]["reason"], "INSUFFICIENT_SAMPLES")


if __name__ == "__main__":
    unittest.main()
