import copy
import queue
import unittest

from hardware import DEFAULT_SETTINGS
from hardware.base import HardwareEvent
from hardware.serial import ArduinoController, SerialLink
from hardware.settings import validate_settings


class FakeSerial:
    def __init__(self, initial_events=None, silent=False):
        self.incoming = queue.Queue()
        self.written = []
        self.is_open = True
        self.silent = silent
        for event in initial_events or []:
            self.incoming.put(event)

    def write(self, data):
        self.written.append(data)
        if self.silent:
            return len(data)
        text = data.decode("utf-8").strip()
        tokens = text.split()
        command = tokens[0] if tokens else ""
        sequence = tokens[1] if len(tokens) > 1 else "0"
        argument = tokens[2] if len(tokens) > 2 else None
        if command == "PING":
            response = f"OK {sequence} PONG"
        elif command == "STATUS":
            response = f"OK {sequence} STATUS ESTOP:0 ENTRY:0 REJECT:0 MOTOR:180 SERVO:10 BUSY:0 UPTIME:100 FW:1.0.0"
        elif command == "SET_CONVEYOR" and argument is not None:
            response = f"OK {sequence} CONVEYOR:{argument}"
        elif command == "REJECT":
            response = f"OK {sequence} REJECT_ACCEPTED"
        elif command == "SERVO" and argument is not None:
            response = f"OK {sequence} SERVO:{argument}"
        elif command == "STOP":
            response = f"OK {sequence} STOPPED"
        else:
            response = f"ERR {sequence} UNKNOWN_COMMAND"
        self.incoming.put((response + "\n").encode("utf-8"))
        return len(data)

    def readline(self):
        try:
            return self.incoming.get(timeout=0.02)
        except queue.Empty:
            return b""

    def flush(self):
        return None

    def close(self):
        self.is_open = False


def make_settings():
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    settings["mode"] = "arduino"
    settings["serial"]["port"] = "COM9"
    settings["serial"]["timeout_seconds"] = 0.2
    settings["serial"]["reconnect_interval_seconds"] = 0.0
    return validate_settings(settings)


class SerialLinkTests(unittest.TestCase):
    def test_connect_send_disconnect_and_reconnect(self):
        created = []

        def factory():
            serial_port = FakeSerial()
            created.append(serial_port)
            return serial_port

        link = SerialLink("COM9", 115200, 0.2, 0.0, 0, serial_factory=factory)
        self.assertTrue(link.connect())
        response = link.send("STATUS")
        self.assertTrue(response.startswith("OK"))
        link.notify_disconnected("test disconnect")
        events = link.poll_events()
        self.assertTrue(any(event.type == "connection" and not event.active for event in events))
        self.assertTrue(link.ensure_connected())
        self.assertEqual(len(created), 2)
        link.disconnect()

    def test_sequence_precedes_command_arguments(self):
        created = []

        def factory():
            serial_port = FakeSerial()
            created.append(serial_port)
            return serial_port

        link = SerialLink("COM9", 115200, 0.2, 0.0, 0, serial_factory=factory)
        self.assertTrue(link.connect())
        self.assertTrue(link.send("SET_CONVEYOR 180").startswith("OK"))
        tokens = created[0].written[-1].decode("utf-8").strip().split()
        self.assertEqual(tokens[0], "SET_CONVEYOR")
        self.assertTrue(tokens[1].isdigit())
        self.assertEqual(tokens[2], "180")
        link.disconnect()

    def test_timeout_returns_none(self):
        created = []

        def factory():
            serial_port = FakeSerial()
            created.append(serial_port)
            return serial_port

        link = SerialLink("COM9", 115200, 0.05, 0.0, 0, serial_factory=factory)
        self.assertTrue(link.connect())
        created[0].silent = True
        self.assertIsNone(link.send("STATUS", timeout=0.01))
        link.disconnect()


class ArduinoControllerTests(unittest.TestCase):
    def test_status_commands_and_sensor_events(self):
        settings = make_settings()
        serial_ports = []

        def factory():
            serial_port = FakeSerial([b"EVT SENSOR REJECT 1\n"])
            serial_ports.append(serial_port)
            return serial_port

        controller = ArduinoController(settings, serial_factory=factory)
        controller.connect()
        controller.refresh_status()
        controller.poll_events()
        self.assertEqual(controller.get_status()["motor"], "180")
        self.assertTrue(controller.get_status()["reject_sensor"])
        self.assertTrue(controller.reject_now())
        self.assertTrue(any(b"REJECT" in item for item in serial_ports[0].written))
        controller.stop_pusher()
        controller.disconnect()

    def test_motion_commands_match_firmware_field_order(self):
        settings = make_settings()
        serial_ports = []

        def factory():
            serial_port = FakeSerial()
            serial_ports.append(serial_port)
            return serial_port

        controller = ArduinoController(settings, serial_factory=factory)
        controller.connect()
        self.assertTrue(controller.start_system())
        self.assertEqual(controller.get_status()["conveyor_speed"], 180)

        lines = [line.decode("utf-8").strip().split() for line in serial_ports[0].written]
        conveyor = next(tokens for tokens in lines if tokens[0] == "SET_CONVEYOR")
        self.assertTrue(conveyor[1].isdigit())
        self.assertEqual(conveyor[2], "180")

        controller.stop_pusher()
        lines = [line.decode("utf-8").strip().split() for line in serial_ports[0].written]
        servo = [tokens for tokens in lines if tokens[0] == "SERVO"][-1]
        self.assertTrue(servo[1].isdigit())
        self.assertEqual(servo[2], "10")
        controller.disconnect()

    def test_estop_event_blocks_outputs(self):
        settings = make_settings()
        controller = ArduinoController(settings, serial_factory=FakeSerial)
        controller.connect()
        controller.link._events.append(HardwareEvent("raw", "EVT", True, "EVT ESTOP 1"))
        events = controller.poll_events()
        self.assertTrue(any(event.type == "estop" and event.active for event in events))
        self.assertTrue(controller.get_status()["physical_estop"])
        self.assertFalse(controller.toggle_motor("main"))
        controller.disconnect()

    def test_serial_disconnection_is_reported(self):
        settings = make_settings()
        controller = ArduinoController(settings, serial_factory=FakeSerial)
        controller.connect()
        controller.link.notify_disconnected("cable unplugged")
        events = controller.poll_events()
        self.assertTrue(any(event.type == "connection" and not event.active for event in events))
        self.assertFalse(controller.is_connected())
        controller.disconnect()


if __name__ == "__main__":
    unittest.main()
