# Windows and Arduino Hardware Setup

This guide describes the current laptop + Arduino control path. It is a bring-up guide, not a certificate of physical validation. No conveyor, sensors, servo, webcam, or Arduino were connected while this software was written.

## 1. Architecture

```text
USB webcam -> OpenCV/YOLOv8 -> height classification -> Flask/SQLite/dashboard
                                      |
                                      v
                            RejectCoordinator FIFO
                                      |
                                      v
Windows -> USB serial -> Arduino Uno -> motor driver, sensors, servo, E-stop sense
```

The camera does **not** fire the reject servo directly. A product is queued after inspection, and the servo fires only when the reject-station sensor reaches the queued product.

## 2. Parts required

- Windows laptop with a USB webcam.
- Arduino Uno with USB cable.
- DC conveyor motor and suitable motor driver.
- Servo for the reject mechanism.
- Entry sensor at the camera/inspection position.
- Reject-station sensor at the servo/diverter position.
- Physical normally-closed emergency-stop button in the motor/servo power circuit.
- External power supplies for the motor and servo. Do not power either from the Arduino `5V` pin.
- Optocouplers or level shifters if the field sensors use 12 V or 24 V.

## 3. Arduino pin mapping

| Arduino pin | Function | Electrical note |
| --- | --- | --- |
| `D2` | Entry sensor | Active-low, `INPUT_PULLUP`; sensor pulls to GND when product is present |
| `D3` | Reject-station sensor | Active-low, `INPUT_PULLUP`; sensor pulls to GND when product is present |
| `D4` | E-stop sense | Active-low, `INPUT_PULLUP`; physical E-stop pulls to GND when engaged |
| `D5` | Servo signal | PWM signal only; servo power comes from an external supply |
| `D6` | Motor PWM / `ENA` | Motor driver enable/speed input |
| `D7` | Motor `IN1` | Motor direction control |
| `D8` | Motor `IN2` | Motor direction control |

Baud rate is `115200`. Timing and pin constants are in `arduino\quality_inspection_controller\config.h`.

## 4. Wiring and safety notes

1. Wire the physical E-stop contacts in series with the motor and servo supply. The `D4` input is monitoring only; it must not be the only safety path.
2. Connect Arduino GND, motor-driver logic GND, and servo-supply GND as required by the driver/servo documentation.
3. Keep motor and servo power separate from Arduino USB power.
4. Use flyback suppression at the motor where appropriate.
5. Use optocouplers or level shifters between industrial sensors and Arduino inputs.
6. While E-stop is active, firmware refuses `SET_CONVEYOR`, `REJECT`, `SERVO`, and `CLEAR_ESTOP`.
7. Even after E-stop is released, the dashboard requires `RESUME AFTER E-STOP` before motion is allowed again.

## 5. Arduino firmware

1. Open Arduino IDE.
2. Open `arduino\quality_inspection_controller\quality_inspection_controller.ino`.
3. Select board: `Arduino Uno`.
4. Select the correct Windows COM port.
5. Upload the sketch.
6. Optionally open Serial Monitor at `115200` baud.

### Serial protocol

| Direction | Line | Meaning |
| --- | --- | --- |
| PC -> Arduino | `PING <seq>` | Handshake |
| PC -> Arduino | `STATUS <seq>` | Current sensor/motor/E-stop state |
| PC -> Arduino | `SET_CONVEYOR <seq> <speed>` | Set conveyor speed, `0` stops |
| PC -> Arduino | `STOP <seq>` | Stop conveyor immediately |
| PC -> Arduino | `REJECT <seq>` | Trigger one reject cycle |
| PC -> Arduino | `SERVO <seq> <angle>` | Move servo directly |
| PC -> Arduino | `CLEAR_ESTOP <seq>` | Request software clear; blocked while physical E-stop is active |
| Arduino -> PC | `OK <seq> ...` | Accepted command |
| Arduino -> PC | `ERR <seq> <code>` | Rejected command |
| Arduino -> PC | `EVT SENSOR ENTRY <0|1>` | Entry sensor transition |
| Arduino -> PC | `EVT SENSOR REJECT <0|1>` | Reject sensor transition |
| Arduino -> PC | `EVT ESTOP <0|1>` | Physical E-stop transition |
| Arduino -> PC | `EVT SERVO <0|1>` | Servo reject cycle transition |
| Arduino -> PC | `STATE STATUS ...` | Periodic state report |

## 6. Windows software setup

From `C:\Users\Shreya\industrial-product-inspection-system`:

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

Copy the Arduino template and edit it:

```powershell
Copy-Item hardware.arduino.example.json hardware.json
```

The template uses `"mode": "arduino"` with a safe invalid-product policy. Replace `COM3` with the port shown in Windows Device Manager. Arduino mode requires a valid COM port; a missing or unavailable port is reported as a connection error and does not silently switch to simulation. Environment overrides are also supported:

```powershell
$env:HARDWARE_MODE = "arduino"
$env:ARDUINO_PORT = "COM3"
$env:ARDUINO_BAUD = "115200"
$env:HARDWARE_CONFIG = "hardware.json"
```

`hardware.json` is ignored by git. `hardware.example.json` is the tracked template.

## 7. Height calibration

The current height estimate is bbox height divided by `pixels_per_mm` from `config.json`. The shipped values are smoke-test values and must be replaced.

With an OpenCV GUI build, calibrate interactively with a still image:

```powershell
python -m vision.calibrate --image reference.jpg --height-mm 50
```

Or calibrate from webcam index `0`:

```powershell
python -m vision.calibrate --camera-index 0 --height-mm 50
```

Click the top and bottom of the reference object. `opencv-python-headless` cannot display the interactive window; use measured coordinates instead:

```powershell
python -m vision.calibrate --image reference.jpg --height-mm 50 --top-y 120 --bottom-y 220
```

The tool writes `config.json`, including the configured `flow_direction` (`right_to_left` by default, or `left_to_right` if products enter from the left).

Set the pass criteria in `config.json`:

```json
{
  "target_height_mm": 50.0,
  "tolerance_mm": 2.0,
  "trigger_x": 150.0,
  "min_confidence": 0.5,
  "min_height_samples": 3
}
```

The calibration API is available at `/api/calibration`.

## 8. Run and simulate

Start with simulation mode before connecting real actuators:

```powershell
python app.py
```

Open `http://localhost:5000/dashboard.html`.

Simulation-only endpoints:

- `POST /api/hardware/simulate/sensor` with `{"name": "entry", "active": true}`
- `POST /api/hardware/simulate/sensor` with `{"name": "reject", "active": true}`
- `POST /api/hardware/simulate/estop` with `{"active": true}`
- `GET /api/hardware/queue`

Useful control endpoints:

- `GET /api/control/status`
- `POST /api/control/toggle-main`
- `POST /api/control/emergency`
- `POST /api/control/resume`
- `POST /api/control/run-pusher`

## 9. Bring-up checklist

1. Run in `simulation` mode and verify PASS/REJECT/INVALID queue behavior with simulated sensors.
2. Upload firmware and confirm `PING` and `STATUS` over serial.
3. Verify entry and reject sensor events from the Arduino before powering the motor.
4. Test E-stop sense input and confirm motion commands are refused.
5. Test motor direction and stop with the belt clear.
6. Test servo angles and hold time with no product present.
7. Run a single product end to end at low speed.
8. Verify queue order with several products.
9. Calibrate height and confirm multiple known-good and known-bad samples.
10. Only then increase conveyor speed and claim measured performance.

## 10. Current limitations

- No encoder, shaft speed feedback, or product-spacing measurement is implemented.
- FIFO rejection assumes products cannot overtake between camera and reject station.
- Height is a single bbox-based estimate, not metrology-grade measurement.
- Perspective, lens distortion, and out-of-plane position are not corrected.
- `best.pt` must contain classes compatible with the inspection code.
- Real YOLO inference and physical actuator behavior were not validated in this environment.
