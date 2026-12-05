import threading
import time

from hardware.base import HardwareController, HardwareEvent


class SimulationController(HardwareController):
    def __init__(self, settings):
        super().__init__(settings)
        self._connected = True
        self._pending_events = []
        self._entry_sensor = False
        self._reject_sensor = False
        self.reject_calls = []
        self._reject_lock = threading.Lock()

    def is_connected(self):
        return self._connected

    def inject_sensor(self, name, active):
        name = str(name).strip().lower()
        if name == str(self.settings["sensors"]["entry_name"]).strip().lower():
            previous = self._entry_sensor
            self._entry_sensor = bool(active)
            changed = previous != self._entry_sensor
        elif name == str(self.settings["sensors"]["reject_name"]).strip().lower():
            previous = self._reject_sensor
            self._reject_sensor = bool(active)
            changed = previous != self._reject_sensor
        else:
            raise ValueError(f"Unknown sensor '{name}'")
        if changed:
            event = HardwareEvent("sensor", name, bool(active), "simulated")
            self.record_event(event)
            self._pending_events.append(event)
        return self.get_status()

    def set_estop(self, active):
        active = bool(active)
        if active == self._physical_estop:
            return self.get_status()
        self._physical_estop = active
        event = HardwareEvent("estop", "emergency_stop", active, "simulated")
        self.record_event(event)
        self._pending_events.append(event)
        if active:
            self.stop_conveyor()
            self.stop_pusher()
        return self.get_status()

    def _connect(self):
        self._connected = True
        self._last_error = None

    def _disconnect(self):
        self._connected = False

    def _hardware_status(self):
        return {
            "simulation": True,
            "entry_sensor": self._entry_sensor,
            "reject_sensor": self._reject_sensor,
            "reject_calls": len(self.reject_calls),
        }

    def _start_system(self):
        self._conveyor_speed = int(self.settings["conveyor"]["default_speed"])

    def _stop_conveyor(self):
        self._conveyor_speed = 0

    def _toggle_main(self):
        with self.lock:
            if self._conveyor_speed:
                self._conveyor_speed = 0
                self._states["main"] = False
            else:
                self._conveyor_speed = int(self.settings["conveyor"]["default_speed"])
                self._states["main"] = True
            return bool(self._states["main"])

    def _toggle_bad(self):
        with self.lock:
            self._states["bad"] = not self._states["bad"]
            self.logger.info("Virtual reject-lane state is now %s", self._states["bad"])
            return self._states["bad"]

    def _toggle_back_motor(self):
        with self.lock:
            self._states["back_motor_pusher"] = not self._states["back_motor_pusher"]
            return self._states["back_motor_pusher"]

    def _reject(self, seconds=None):
        with self._reject_lock:
            self._servo_angle = int(self.settings["servo"]["reject_angle"])
            self.reject_calls.append(time.monotonic())
            event = HardwareEvent("reject", "servo", True, "simulated")
            self.record_event(event)
            self._pending_events.append(event)
            timer = threading.Timer(0.05, self._auto_retract)
            timer.daemon = True
            timer.start()

    def _auto_retract(self):
        with self.lock:
            if self._servo_angle != int(self.settings["servo"]["neutral_angle"]):
                self.stop_pusher()

    def _retract_reject(self):
        self._servo_angle = int(self.settings["servo"]["neutral_angle"])

    def _emergency_stop_action(self):
        self._conveyor_speed = 0
        self._servo_angle = int(self.settings["servo"]["neutral_angle"])

    def _resume(self):
        return None

    def _poll_events(self):
        with self.lock:
            events = list(self._pending_events)
            self._pending_events.clear()
            return events
