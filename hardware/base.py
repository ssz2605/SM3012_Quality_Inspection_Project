from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import threading


@dataclass
class HardwareEvent:
    type: str
    name: str = ""
    active: bool = False
    value: object = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def as_dict(self):
        return {
            "type": self.type,
            "name": self.name,
            "active": self.active,
            "value": self.value,
            "timestamp": self.timestamp.isoformat(),
        }


class HardwareController(ABC):
    def __init__(self, settings):
        self.settings = settings
        self.logger = logging.getLogger(
            f"{self.__class__.__module__}.{self.__class__.__name__}"
        )
        self.lock = threading.RLock()
        self._states = {
            "main": False,
            "bad": False,
            "pusher": False,
            "back_motor_pusher": False,
        }
        self._software_estop_latched = False
        self._physical_estop = False
        self._last_error = None
        self._last_event = None
        self._conveyor_speed = 0
        self._servo_angle = int(settings["servo"]["neutral_angle"])

    @property
    def mode(self):
        return self.settings["mode"]

    def is_estop_active(self):
        return bool(self._physical_estop or self._software_estop_latched)

    def _blocked_by_estop(self, action):
        if not self.is_estop_active():
            return False
        self.logger.warning("%s blocked by emergency stop", action)
        self._last_error = "ESTOP_ACTIVE"
        return True

    def record_event(self, event):
        self._last_event = event.as_dict()
        self.logger.info("hardware event type=%s name=%s active=%s value=%s",
                         event.type, event.name, event.active, event.value)

    def poll_events(self):
        return self._poll_events()

    def connect(self):
        self.logger.info("connecting hardware mode=%s", self.mode)
        self._connect()
        return self.get_status()

    def disconnect(self):
        self._disconnect()
        return self.get_status()

    def start_system(self):
        if self._blocked_by_estop("start_system"):
            return False
        with self.lock:
            accepted = self._start_system()
            if accepted is False:
                return False
            self._states["main"] = True
            return True

    def stop_conveyor(self):
        with self.lock:
            self._stop_conveyor()
            self._conveyor_speed = 0
            self._states["main"] = False
        return True

    def toggle_motor(self, name):
        if name not in self._states:
            raise ValueError(f"Motor '{name}' not found")
        if name in ("main", "bad", "pusher", "back_motor_pusher"):
            if self._blocked_by_estop(f"toggle_{name}"):
                return False
        if name == "main":
            return self._toggle_main()
        if name == "bad":
            return self._toggle_bad()
        if name == "pusher":
            self.run_pusher()
            return True
        return self._toggle_back_motor()

    def run_pusher(self, seconds=None):
        if self._blocked_by_estop("reject_actuation"):
            return False
        with self.lock:
            if self._states["pusher"]:
                self.logger.warning("Reject actuator already active")
                return False
            accepted = self._reject(seconds)
            if accepted is False:
                return False
            self._states["pusher"] = True
            return True

    def reject_now(self):
        return self.run_pusher()

    def stop_pusher(self):
        with self.lock:
            self._retract_reject()
            self._states["pusher"] = False
            return False

    def emergency_stop(self):
        with self.lock:
            self.logger.warning("Software emergency stop requested")
            self._software_estop_latched = True
            self._emergency_stop_action()
            for name in self._states:
                self._states[name] = False
            self._conveyor_speed = 0
            self._servo_angle = int(self.settings["servo"]["neutral_angle"])
        return self.get_status()

    def resume(self):
        if self._physical_estop:
            self.logger.warning("Resume blocked: physical emergency stop is active")
            self._last_error = "PHYSICAL_ESTOP_ACTIVE"
            return False
        if self.settings["safety"]["software_estop_requires_resume"]:
            if not self._software_estop_latched:
                self.logger.info("No software emergency stop latch to clear")
                return True
        with self.lock:
            self._software_estop_latched = False
            self._last_error = None
            self._resume()
        self.logger.info("Software emergency stop latch cleared")
        return True

    def get_status(self):
        with self.lock:
            status = dict(self._states)
            status.update({
                "mode": self.mode,
                "connected": bool(self.is_connected()),
                "hardware_available": bool(self.is_connected()),
                "hardware_error": self._last_error,
                "estop_active": self.is_estop_active(),
                "physical_estop": bool(self._physical_estop),
                "software_estop_latched": bool(self._software_estop_latched),
                "conveyor_speed": self._conveyor_speed,
                "servo_angle": self._servo_angle,
                "last_event": self._last_event,
            })
            status.update(self._hardware_status())
            return status

    def cleanup(self):
        self.emergency_stop()
        self.disconnect()

    @abstractmethod
    def is_connected(self):
        raise NotImplementedError

    @abstractmethod
    def _connect(self):
        raise NotImplementedError

    @abstractmethod
    def _disconnect(self):
        raise NotImplementedError

    @abstractmethod
    def _hardware_status(self):
        raise NotImplementedError

    @abstractmethod
    def _start_system(self):
        raise NotImplementedError

    @abstractmethod
    def _stop_conveyor(self):
        raise NotImplementedError

    @abstractmethod
    def _toggle_main(self):
        raise NotImplementedError

    @abstractmethod
    def _toggle_bad(self):
        raise NotImplementedError

    @abstractmethod
    def _toggle_back_motor(self):
        raise NotImplementedError

    @abstractmethod
    def _reject(self, seconds=None):
        raise NotImplementedError

    @abstractmethod
    def _retract_reject(self):
        raise NotImplementedError

    @abstractmethod
    def _emergency_stop_action(self):
        raise NotImplementedError

    @abstractmethod
    def _resume(self):
        raise NotImplementedError

    @abstractmethod
    def _poll_events(self):
        raise NotImplementedError
