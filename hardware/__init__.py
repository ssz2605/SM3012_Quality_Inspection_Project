from hardware.settings import (
    DEFAULT_SETTINGS,
    load_hardware_settings,
    save_hardware_settings,
    validate_settings,
)


def create_hardware_controller(settings, serial_factory=None):
    mode = str(settings["mode"]).strip().lower()
    if mode == "arduino":
        from hardware.serial import ArduinoController
        return ArduinoController(settings, serial_factory=serial_factory)
    if mode == "simulation":
        from hardware.simulation import SimulationController
        return SimulationController(settings)
    raise ValueError(f"Unsupported hardware mode: {mode}")


__all__ = [
    "DEFAULT_SETTINGS",
    "create_hardware_controller",
    "load_hardware_settings",
    "save_hardware_settings",
    "validate_settings",
]
