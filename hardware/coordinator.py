import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from hardware.base import HardwareEvent

INVALID_ACTIONS = {
    "pass_through": "PASS",
    "reject": "REJECT",
    "stop_conveyor": "STOP",
}


@dataclass
class InspectionRecord:
    sequence: int
    entry_sequence: object
    track_id: object
    status: str
    reason: str
    action: str
    height_mm: object
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class RejectCoordinator:
    def __init__(self, controller, settings):
        self.controller = controller
        self.settings = settings
        self.logger = logging.getLogger(__name__)
        safety = settings["safety"]
        self.entry_name = str(settings["sensors"]["entry_name"]).strip().lower()
        self.reject_name = str(settings["sensors"]["reject_name"]).strip().lower()
        self.invalid_policy = safety["invalid_policy"]
        self.unknown_sensor_policy = safety["unknown_sensor_policy"]
        self.serial_loss_policy = safety["serial_loss_policy"]
        self.queue_timeout = float(safety["queue_timeout_seconds"])
        self.max_queue_size = int(safety["max_queue_size"])
        self.lock = threading.RLock()
        self.queue = deque()
        self.pending_entries = deque()
        self._sequence = 0
        self._entry_sequence = 0
        self._running = False
        self._thread = None
        self.counters = {
            "inspections": 0,
            "pass": 0,
            "reject": 0,
            "invalid": 0,
            "rejects_fired": 0,
            "reject_failures": 0,
            "passes_allowed": 0,
            "queue_timeouts": 0,
            "unknown_sensors": 0,
            "faults": 0,
        }
        self.last_action = None

    def apply_settings(self, settings):
        self.settings = settings
        safety = settings["safety"]
        self.entry_name = str(settings["sensors"]["entry_name"]).strip().lower()
        self.reject_name = str(settings["sensors"]["reject_name"]).strip().lower()
        self.invalid_policy = safety["invalid_policy"]
        self.unknown_sensor_policy = safety["unknown_sensor_policy"]
        self.serial_loss_policy = safety["serial_loss_policy"]
        self.queue_timeout = float(safety["queue_timeout_seconds"])
        self.max_queue_size = int(safety["max_queue_size"])

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        self.logger.info("RejectCoordinator started")

    def stop(self):
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self.logger.info("RejectCoordinator stopped")

    def _loop(self):
        while self._running:
            try:
                for event in self.controller.poll_events():
                    self.handle_event(event)
            except Exception as exc:
                self.logger.error("Hardware event polling failed: %s", exc)
                self._set_last_action("FAULT", reason=f"event_poll_error:{exc}")
                self.counters["faults"] += 1
            time.sleep(0.03)

    def record_inspection(self, inspection):
        now = datetime.now(timezone.utc)
        with self.lock:
            self.expire_stale_locked(now)
            self._sequence += 1
            sequence = self._sequence
            entry_sequence = None
            if self.pending_entries:
                entry_sequence, _ = self.pending_entries.popleft()
            status = str(inspection.get("status", "INVALID")).upper()
            reason = str(inspection.get("reason", "UNKNOWN"))
            if status == "REJECT":
                action = "REJECT"
            elif status == "PASS":
                action = "PASS"
            else:
                action = INVALID_ACTIONS.get(self.invalid_policy, "PASS")
            record = InspectionRecord(
                sequence=sequence,
                entry_sequence=entry_sequence,
                track_id=inspection.get("track_id"),
                status=status,
                reason=reason,
                action=action,
                height_mm=inspection.get("height_mm"),
                created_at=now,
                expires_at=now + timedelta(seconds=self.queue_timeout),
            )
            if len(self.queue) >= self.max_queue_size:
                dropped = self.queue.popleft()
                self.logger.error("Reject queue full; dropped sequence %s", dropped.sequence)
                self.counters["faults"] += 1
            self.queue.append(record)
            self.counters["inspections"] += 1
            counter_key = status.lower()
            if counter_key in self.counters:
                self.counters[counter_key] += 1
            queue_size = len(self.queue)

        self.logger.info(
            "inspection queued sequence=%s entry=%s track=%s status=%s action=%s queue=%s",
            sequence, entry_sequence, record.track_id, status, action, queue_size,
        )
        if action == "STOP":
            self.controller.stop_conveyor()
            self._set_last_action(
                "INVALID_STOP_CONVEYOR",
                sequence=sequence,
                track_id=record.track_id,
                reason=reason,
            )
        return self._record_dict(record)

    def handle_event(self, event):
        if not isinstance(event, HardwareEvent):
            return
        if event.type == "sensor" and event.active:
            self._handle_sensor(event)
        elif event.type == "sensor" and not event.active:
            self.logger.info("sensor cleared name=%s", event.name)
        elif event.type == "estop":
            self._handle_estop(event)
        elif event.type in ("fault", "connection"):
            self._handle_fault(event)

    def _handle_sensor(self, event):
        name = str(event.name).strip().lower()
        if name == self.entry_name:
            with self.lock:
                self._entry_sequence += 1
                sequence = self._entry_sequence
                expires_at = datetime.now(timezone.utc) + timedelta(seconds=self.queue_timeout)
                self.pending_entries.append((sequence, expires_at))
            self.logger.info("entry sensor sequence=%s", sequence)
            return
        if name == self.reject_name:
            self._on_reject_sensor(event)
            return
        self.logger.warning("Unknown sensor event name=%s", name)

    def _handle_estop(self, event):
        if event.active:
            with self.lock:
                cleared = len(self.queue) + len(self.pending_entries)
                self.queue.clear()
                self.pending_entries.clear()
            self.counters["faults"] += 1
            self._set_last_action("ESTOP_ACTIVE", cleared=cleared)
            self.logger.error("Emergency stop active; cleared %s queued products", cleared)
        else:
            self._set_last_action("ESTOP_CLEARED")
            self.logger.warning("Emergency stop cleared; explicit resume is still required")

    def _handle_fault(self, event):
        self.counters["faults"] += 1
        self._set_last_action("FAULT", name=event.name, value=event.value)
        self.logger.error("hardware fault type=%s name=%s value=%s", event.type, event.name, event.value)
        if self.serial_loss_policy == "stop_conveyor" and (
            (event.type == "connection" and not event.active) or event.type == "fault"
        ):
            self.controller.stop_conveyor()

    def _on_reject_sensor(self, event):
        now = datetime.now(timezone.utc)
        with self.lock:
            self.expire_stale_locked(now)
            if not self.queue:
                self.counters["unknown_sensors"] += 1
                record = None
            else:
                record = self.queue.popleft()
        if record is None:
            self._set_last_action("UNKNOWN_REJECT_SENSOR")
            self.logger.error("Reject sensor fired with an empty queue")
            if self.unknown_sensor_policy == "stop_conveyor":
                self.controller.stop_conveyor()
            return

        if record.action == "REJECT":
            accepted = self.controller.reject_now()
            if accepted:
                self.counters["rejects_fired"] += 1
                self._set_last_action(
                    "REJECT_FIRED",
                    sequence=record.sequence,
                    entry=record.entry_sequence,
                    track_id=record.track_id,
                    status=record.status,
                )
                self.logger.info(
                    "reject fired sequence=%s entry=%s track=%s status=%s",
                    record.sequence, record.entry_sequence, record.track_id, record.status,
                )
            else:
                self.counters["reject_failures"] += 1
                self._set_last_action("REJECT_FAILED", sequence=record.sequence)
                self.logger.error("Reject actuation failed for sequence %s", record.sequence)
        elif record.action == "STOP":
            self.controller.stop_conveyor()
            self._set_last_action("INVALID_STOP", sequence=record.sequence)
            self.logger.warning("Invalid product stopped conveyor at reject station")
        else:
            self.counters["passes_allowed"] += 1
            self._set_last_action(
                "PASS_ALLOWED",
                sequence=record.sequence,
                entry=record.entry_sequence,
                track_id=record.track_id,
                status=record.status,
            )
            self.logger.info(
                "pass allowed sequence=%s entry=%s track=%s status=%s",
                record.sequence, record.entry_sequence, record.track_id, record.status,
            )

    def expire_stale_locked(self, now=None):
        now = now or datetime.now(timezone.utc)
        while self.queue and self.queue[0].expires_at < now:
            record = self.queue.popleft()
            self.counters["queue_timeouts"] += 1
            self.logger.error("Reject queue timeout for sequence %s", record.sequence)
        while self.pending_entries and self.pending_entries[0][1] < now:
            self.pending_entries.popleft()
            self.counters["queue_timeouts"] += 1

    def reset(self):
        with self.lock:
            cleared = len(self.queue) + len(self.pending_entries)
            self.queue.clear()
            self.pending_entries.clear()
        self._set_last_action("QUEUE_RESET", cleared=cleared)
        self.logger.warning("Reject queue reset; cleared %s entries", cleared)

    def _set_last_action(self, action, **details):
        self.last_action = {
            "action": action,
            "details": details,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def _record_dict(self, record):
        return {
            "sequence": record.sequence,
            "entry_sequence": record.entry_sequence,
            "track_id": record.track_id,
            "status": record.status,
            "reason": record.reason,
            "action": record.action,
            "height_mm": record.height_mm,
            "created_at": record.created_at.isoformat(),
        }

    def get_status(self):
        with self.lock:
            return {
                "queue_size": len(self.queue),
                "pending_entries": len(self.pending_entries),
                "queue": [self._record_dict(record) for record in self.queue],
                "counters": dict(self.counters),
                "last_action": self.last_action,
                "invalid_policy": self.invalid_policy,
                "unknown_sensor_policy": self.unknown_sensor_policy,
                "serial_loss_policy": self.serial_loss_policy,
                "queue_timeout_seconds": self.queue_timeout,
                "running": self._running,
            }
