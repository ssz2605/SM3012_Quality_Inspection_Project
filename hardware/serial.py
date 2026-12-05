import itertools
import logging
import threading
import time
from collections import deque

from hardware.base import HardwareController, HardwareEvent


class SerialLink:
    def __init__(self, port, baud_rate, timeout_seconds, reconnect_interval_seconds,
                 max_reconnect_attempts, logger=None, serial_factory=None):
        self.port = port
        self.baud_rate = int(baud_rate)
        self.timeout_seconds = float(timeout_seconds)
        self.reconnect_interval_seconds = float(reconnect_interval_seconds)
        self.max_reconnect_attempts = int(max_reconnect_attempts)
        self.logger = logger or logging.getLogger(__name__)
        self._serial_factory = serial_factory or self._default_serial_factory
        self._serial = None
        self._connected = False
        self._running = False
        self._reader_thread = None
        self._responses = {}
        self._events = deque()
        self._write_lock = threading.Lock()
        self._state_lock = threading.RLock()
        self._sequence = itertools.count(1)
        self._next_reconnect_at = 0.0
        self._reconnect_attempts = 0
        self.last_error = None

    def _default_serial_factory(self):
        import serial
        return serial.Serial(
            port=self.port,
            baudrate=self.baud_rate,
            timeout=self.timeout_seconds,
            write_timeout=self.timeout_seconds,
        )

    @property
    def connected(self):
        with self._state_lock:
            return self._connected

    def connect(self):
        return self._open()

    def disconnect(self):
        self._running = False
        with self._state_lock:
            self._connected = False
            serial_port = self._serial
            self._serial = None
        if serial_port is not None:
            try:
                serial_port.close()
            except Exception as exc:
                self.logger.warning("Serial port close failed: %s", exc)
        if self._reader_thread and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=1.0)
        self._reader_thread = None

    def ensure_connected(self):
        with self._state_lock:
            if self._connected:
                return True
            now = time.monotonic()
            if now < self._next_reconnect_at:
                return False
            if (self.max_reconnect_attempts > 0 and
                    self._reconnect_attempts >= self.max_reconnect_attempts):
                return False
            self._next_reconnect_at = now + self.reconnect_interval_seconds
            self._reconnect_attempts += 1
        return self._open()

    def notify_disconnected(self, reason):
        with self._state_lock:
            was_connected = self._connected
            self._connected = False
            self._serial = None
        self.last_error = str(reason)
        event = HardwareEvent("connection", "serial", False, str(reason))
        self._events.append(event)
        if was_connected:
            self.logger.error("Serial connection lost: %s", reason)

    def poll_events(self):
        with self._state_lock:
            events = list(self._events)
            self._events.clear()
            return events

    def send(self, command, timeout=None, ensure=True):
        if ensure and not self.ensure_connected():
            return None
        with self._state_lock:
            serial_port = self._serial
            if serial_port is None or not self._connected:
                return None
        sequence = next(self._sequence)
        parts = str(command).strip().split(maxsplit=1)
        if not parts:
            self.last_error = "empty serial command"
            return None
        name = parts[0]
        arguments = f" {parts[1]}" if len(parts) > 1 else ""
        line = f"{name} {sequence}{arguments}\n"
        try:
            with self._write_lock:
                serial_port.write(line.encode("utf-8"))
                try:
                    serial_port.flush()
                except Exception:
                    pass
        except Exception as exc:
            self.notify_disconnected(f"write failed: {exc}")
            return None

        deadline = time.monotonic() + (self.timeout_seconds if timeout is None else timeout)
        while time.monotonic() < deadline:
            with self._state_lock:
                response = self._responses.pop(sequence, None)
            if response is not None:
                return response
            time.sleep(0.005)
        self.last_error = f"timeout waiting for {command}"
        self.logger.warning("Serial timeout for command %s", command)
        return None

    def _open(self):
        with self._state_lock:
            if self._connected:
                return True
            if not self.port:
                self.last_error = "serial port is not configured"
                return False
        try:
            serial_port = self._serial_factory()
        except Exception as exc:
            self.last_error = f"serial open failed: {exc}"
            self.logger.error("%s", self.last_error)
            return False

        with self._state_lock:
            self._serial = serial_port
            self._connected = True
            self.last_error = None
        self._running = True
        self._reader_thread = threading.Thread(target=self._read_loop, daemon=True)
        self._reader_thread.start()

        response = self.send("PING", ensure=False)
        if response is None or not response.startswith("OK"):
            self.notify_disconnected("handshake failed")
            self.disconnect()
            return False
        self.logger.info("Serial connected on %s at %s baud", self.port, self.baud_rate)
        self._events.append(HardwareEvent("connection", "serial", True, self.port))
        self._reconnect_attempts = 0
        return True

    def _read_loop(self):
        while self._running:
            with self._state_lock:
                serial_port = self._serial
            if serial_port is None:
                time.sleep(0.02)
                continue
            try:
                raw = serial_port.readline()
            except Exception as exc:
                self.notify_disconnected(f"read failed: {exc}")
                return
            if not raw:
                continue
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            self._handle_line(line)

    def _handle_line(self, line):
        tokens = line.split()
        if len(tokens) >= 2 and tokens[0] in ("OK", "ERR") and tokens[1].isdigit():
            with self._state_lock:
                self._responses[int(tokens[1])] = line
            return
        if tokens and tokens[0] in ("EVT", "STATE", "FAULT"):
            with self._state_lock:
                self._events.append(HardwareEvent("raw", tokens[0], True, line))
            return
        self.logger.warning("Unrecognized serial line: %s", line)


class ArduinoController(HardwareController):
    def __init__(self, settings, serial_factory=None):
        super().__init__(settings)
        serial_settings = settings["serial"]
        self.link = SerialLink(
            port=serial_settings["port"],
            baud_rate=serial_settings["baud_rate"],
            timeout_seconds=serial_settings["timeout_seconds"],
            reconnect_interval_seconds=serial_settings["reconnect_interval_seconds"],
            max_reconnect_attempts=serial_settings["max_reconnect_attempts"],
            logger=self.logger,
            serial_factory=serial_factory,
        )
        self._firmware_status = {}
        self._entry_sensor = False
        self._reject_sensor = False
        self._servo_busy = False

    def is_connected(self):
        return self.link.connected

    def _connect(self):
        if not self.link.connect():
            self._last_error = self.link.last_error

    def _disconnect(self):
        self.link.disconnect()

    def _command(self, command):
        response = self.link.send(command)
        if response is None:
            self._last_error = self.link.last_error or "no serial response"
            return None
        if response.startswith("ERR"):
            self._last_error = response
            self.logger.error("Arduino rejected command: %s", response)
            return None
        self._last_error = None
        return response

    def _hardware_status(self):
        with self.lock:
            status = dict(self._firmware_status)
        status.update({
            "serial": {
                "port": self.link.port,
                "baud_rate": self.link.baud_rate,
                "connected": self.link.connected,
                "last_error": self.link.last_error,
            },
            "entry_sensor": self._entry_sensor,
            "reject_sensor": self._reject_sensor,
            "servo_busy": self._servo_busy,
            "bad_motor_physical": False,
        })
        return status

    def _start_system(self):
        speed = int(self.settings["conveyor"]["default_speed"])
        response = self._command(f"SET_CONVEYOR {speed}")
        if response is None:
            return False
        self._conveyor_speed = speed
        return True

    def _stop_conveyor(self):
        self._command("STOP")

    def _toggle_main(self):
        with self.lock:
            if self._conveyor_speed:
                self._stop_conveyor()
                self._conveyor_speed = 0
                self._states["main"] = False
            else:
                self._start_system()
            return bool(self._states["main"])

    def _toggle_bad(self):
        self.logger.info("Line 2 is virtual in Arduino mode; no physical pin is assigned")
        with self.lock:
            self._states["bad"] = not self._states["bad"]
            return self._states["bad"]

    def _toggle_back_motor(self):
        self.logger.info("Back motor is not configured in Arduino mode")
        with self.lock:
            self._states["back_motor_pusher"] = not self._states["back_motor_pusher"]
            return self._states["back_motor_pusher"]

    def _reject(self, seconds=None):
        response = self._command("REJECT")
        if response is None:
            return False
        self._servo_angle = int(self.settings["servo"]["reject_angle"])
        self._servo_busy = True
        return True

    def _retract_reject(self):
        angle = int(self.settings["servo"]["neutral_angle"])
        response = self._command(f"SERVO {angle}")
        if response is not None:
            self._servo_angle = angle
            self._servo_busy = False

    def _emergency_stop_action(self):
        self._command("STOP")
        angle = int(self.settings["servo"]["neutral_angle"])
        self._command(f"SERVO {angle}")
        self._conveyor_speed = 0
        self._servo_angle = angle
        self._servo_busy = False

    def _resume(self):
        self.refresh_status()

    def refresh_status(self):
        response = self._command("STATUS")
        if response is not None:
            self._firmware_status = self._parse_status(response)

    def _parse_status(self, response):
        tokens = response.split()
        parsed = {}
        for token in tokens[2:]:
            if ":" in token:
                key, value = token.split(":", 1)
                parsed[key.lower()] = value
        if "motor" in parsed:
            try:
                self._conveyor_speed = int(parsed["motor"])
            except ValueError:
                pass
        if "servo" in parsed:
            try:
                self._servo_angle = int(parsed["servo"])
            except ValueError:
                pass
        if "busy" in parsed:
            self._servo_busy = parsed["busy"] == "1"
        return parsed

    def _poll_events(self):
        events = self.link.poll_events()
        handled = []
        for event in events:
            if event.type == "raw":
                converted = self._convert_raw_event(event)
                if converted is None:
                    continue
                event = converted
                self._apply_event(event)
            elif event.type == "connection" and not event.active:
                self._last_error = str(event.value)
            handled.append(event)
        return handled

    def _convert_raw_event(self, raw_event):
        value = str(raw_event.value or "")
        tokens = value.split()
        if tokens[0] == "STATE":
            self._parse_status("OK 0 " + value)
            return None
        if tokens[0] == "FAULT":
            return HardwareEvent("fault", tokens[1] if len(tokens) > 1 else "unknown", True, raw_event.value)
        if len(tokens) < 3:
            return None
        if tokens[1] == "SENSOR":
            name = tokens[2].strip().lower()
            active = len(tokens) > 3 and tokens[3] == "1"
            return HardwareEvent("sensor", name, active, raw_event.value)
        if tokens[1] == "ESTOP":
            active = len(tokens) > 2 and tokens[2] == "1"
            return HardwareEvent("estop", "emergency_stop", active, raw_event.value)
        if tokens[1] == "SERVO":
            active = len(tokens) > 2 and tokens[2] == "1"
            self._servo_busy = active
            if not active:
                self._servo_angle = int(self.settings["servo"]["neutral_angle"])
                self._states["pusher"] = False
            return HardwareEvent("reject", "servo", active, raw_event.value)
        return None

    def _apply_event(self, event):
        if event.type == "sensor":
            if event.name == str(self.settings["sensors"]["entry_name"]).strip().lower():
                self._entry_sensor = event.active
            if event.name == str(self.settings["sensors"]["reject_name"]).strip().lower():
                self._reject_sensor = event.active
        elif event.type == "estop":
            self._physical_estop = bool(event.active)
            if event.active:
                self._software_estop_latched = True
                self._conveyor_speed = 0
                for name in self._states:
                    self._states[name] = False
                self._servo_angle = int(self.settings["servo"]["neutral_angle"])
                self._servo_busy = False
        self.record_event(event)
