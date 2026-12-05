import logging
import threading
import time

try:
    from gpiozero import LED, Button
    GPIO_AVAILABLE = True
    GPIO_IMPORT_ERROR = None
except Exception as exc:
    LED = None
    Button = None
    GPIO_AVAILABLE = False
    GPIO_IMPORT_ERROR = str(exc)


class _VirtualPin:
    def __init__(self, pin=None, **kwargs):
        self.pin = pin
        self.when_pressed = None

    def on(self):
        pass

    def off(self):
        pass


class MotorController:

    def __init__(self):
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.hardware_available = GPIO_AVAILABLE
        self.hardware_error = GPIO_IMPORT_ERROR
        self.relay_class = LED if GPIO_AVAILABLE else _VirtualPin
        self.button_class = Button if GPIO_AVAILABLE else _VirtualPin

        if not GPIO_AVAILABLE:
            logging.warning("GPIO hardware unavailable (%s); relay outputs are disabled", GPIO_IMPORT_ERROR)

        # ========================
        # Motor Configuration
        # ========================
        self.motors = {
            "main": {"relay_pin": 23, "button_pin": None, "state": False},
            "bad": {"relay_pin": 24, "button_pin": None, "state": False},
            "pusher": {"relay_pin": 25, "button_pin": None, "state": False},
            "back_motor_pusher": {"relay_pin": 5, "button_pin": None, "state": False}
        }
        self.start_button_pin = 21
        self.emergency_button_pin = 20

        # ========================
        # Devices Setup
        # ========================
        for name, motor in self.motors.items():
            motor["relay"] = self.relay_class(motor["relay_pin"])
            motor["relay"].on()

            if motor["button_pin"] is not None:
                motor["button"] = self.button_class(
                    motor["button_pin"],
                    pull_up=True,
                    bounce_time=0.2,
                )
                motor["button"].when_pressed = lambda n=name: self.toggle_motor(n)

        self.emergency_button = self.button_class(
            self.emergency_button_pin,
            pull_up=True,
            bounce_time=0.2,
        )
        self.emergency_button.when_pressed = self.emergency_stop

        self.start_button = self.button_class(
            self.start_button_pin,
            pull_up=True,
            bounce_time=0.2,
        )
        self.start_button.when_pressed = self.start_system
    # ========================
    # Dynamic Methods
    # ========================

    def toggle_motor(self, name):
        if name not in self.motors:
            raise ValueError(f"Motor '{name}' not found")

        motor = self.motors[name]
        motor["state"] = not motor["state"]

        # ======== Active LOW ========
        if motor["state"]:
            motor["relay"].off()  # trigger relay to turn ON the motor
        else:
            motor["relay"].on()  # trigger relay to turn OFF the motor

        return motor["state"]

    # ========================
    # EMERGENCY STOP
    # ========================
    def emergency_stop(self):
        print("!!! EMERGENCY STOP ACTIVATED !!!")

        self.stop_event.set()  

        for motor in self.motors.values():
            motor["state"] = False
            motor["relay"].on()

        return self.get_status()
    
    # ========================
    # START SYSTEM
    # ========================
    
    def start_system(self):

        print("SYSTEM STARTED")

        self.stop_event.clear()

        # turn on main
        self.motors["main"]["state"] = True
        self.motors["main"]["relay"].off()

        # turn on bad
        self.motors["bad"]["state"] = True
        self.motors["bad"]["relay"].off()
    
    def run_pusher(self, seconds=.1):

        def worker():
            if self.stop_event.is_set():
                return
            with self.lock:
                motor = self.motors["pusher"]
                if motor["state"]:
                    return
                motor["state"] = True
                motor["relay"].off()  # trigger relay to turn ON the pusher

            start_time = time.time()
            while time.time() - start_time < seconds:
                if self.stop_event.is_set():
                    break
                time.sleep(0.4)

            with self.lock:
                motor["state"] = False
                motor["relay"].on()  # trigger relay to turn OFF the pusher
            # ==========================
            # Wait 1 second
            # ==========================
            time.sleep(1)

            # ==========================
            # Run backward for 0.5 sec
            # ==========================
            with self.lock:
                back_motor = self.motors["back_motor_pusher"]
                back_motor["state"] = True
                back_motor["relay"].off()

            time.sleep(0.2)

            with self.lock:
                back_motor["state"] = False
                back_motor["relay"].on()

        self.stop_event.clear()
        threading.Thread(target=worker, daemon=True).start()

    def stop_pusher(self):
        with self.lock:
            motor = self.motors["pusher"]
            self.stop_event.set()  

            motor["state"] = False
            motor["relay"].on()  # OFF

        return motor["state"]
    
    def get_status(self):
        return {name: motor["state"] for name, motor in self.motors.items()}

    def cleanup(self):
        for motor in self.motors.values():
            motor["relay"].on()  # trigger relay to turn OFF all motors
