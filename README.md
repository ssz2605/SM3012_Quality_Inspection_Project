# FORCE — Industrial Product Inspection System

> **Graduation Project — Computer Engineering**

A Python/Flask inspection system that uses a USB webcam, YOLOv8/ByteTrack, and an Arduino Uno serial controller to classify products, record results in SQLite, queue downstream reject decisions, and display live status in a web dashboard.

This repository now targets a **Windows laptop + USB webcam + Arduino Uno** setup. The old Raspberry Pi GPIO controller remains in the tree for reference, but `app.py` uses the new hardware abstraction layer instead.

**Stack:** `Python` · `Flask` · `YOLOv8` · `OpenCV` · `Arduino` · `pyserial` · `SQLite` · `ReportLab`

> The software has simulated and unit-tested hardware paths. Physical conveyor, sensor, servo, webcam, and Arduino behavior has not been validated here. See [`docs/ARDUINO_HARDWARE.md`](docs/ARDUINO_HARDWARE.md).

---

## 1. System overview

1. A USB webcam captures conveyor frames through OpenCV.
2. YOLOv8 detects products and ByteTrack assigns stable track IDs.
3. The vision pipeline measures bbox height when a product is in the measurement zone.
4. `vision/calibration.py` converts pixels to millimetres and classifies `PASS`, `REJECT`, or `INVALID`.
5. `RejectCoordinator` queues the decision and logs it to SQLite.
6. Arduino reads entry and reject-station sensors.
7. The reject servo fires only when the queued product reaches the reject station.
8. Flask serves the live video feed, counters, controls, calibration endpoints, and PDF reports.

### Key capabilities

- USB webcam capture on Windows with `cv2.CAP_DSHOW` fallback.
- YOLOv8 + ByteTrack detection and tracking.
- Height-based PASS/REJECT classification with configurable target and tolerance.
- FIFO reject coordination between camera and reject station.
- Simulation mode for testing without hardware.
- Arduino USB serial control with reconnect handling and event streaming.
- Physical and software E-stop handling with explicit resume.
- SQLite persistence and ReportLab/Matplotlib PDF reports.
- Live dashboard with motor status, reject queue state, and resume control.

---

## 2. Architecture

```text
USB webcam
   -> OpenCV frame
   -> YOLOv8 + ByteTrack
   -> height classification
   -> SQLite + dashboard
   -> RejectCoordinator FIFO
   -> Arduino serial commands
   -> conveyor motor / entry sensor / reject sensor / servo
```

### Main layers

| Layer | Components |
| --- | --- |
| Acquisition | USB webcam, optional Raspberry Pi camera fallback |
| Inference | `best.pt`, YOLOv8, ByteTrack, OpenCV |
| Decision | `vision/calibration.py`, `RejectCoordinator` |
| Hardware | `hardware/` abstraction, Arduino firmware, serial link, simulation controller |
| Monitoring | Flask REST API, MJPEG stream, dashboard, SQLite |
| Reporting | `routes/report.py`, ReportLab, Matplotlib |

### Reject synchronization

The camera does not immediately fire the reject mechanism. An entry sensor creates a pending product slot; the inspection result is queued; the reject-station sensor pops the FIFO head and fires the servo only if that queued product is `REJECT` or `INVALID` under the configured invalid policy.

This assumes products remain in order and do not overtake between the two sensors.

---

## 3. Hardware

See [`docs/ARDUINO_HARDWARE.md`](docs/ARDUINO_HARDWARE.md) for wiring, safety, firmware upload, serial protocol, and bring-up steps.

### Arduino pin map

| Arduino pin | Function |
| --- | --- |
| `D2` | Entry sensor, active-low |
| `D3` | Reject station sensor, active-low |
| `D4` | E-stop sense, active-low |
| `D5` | Servo signal |
| `D6` | Motor PWM / `ENA` |
| `D7` | Motor `IN1` |
| `D8` | Motor `IN2` |

Baud rate: `115200`.

### Safety summary

- Use a physical normally-closed E-stop in the motor/servo power circuit.
- The Arduino `D4` input monitors the E-stop; it is not a replacement for the power-circuit safety path.
- Firmware refuses motion commands while physical E-stop is active.
- Releasing E-stop still requires `POST /api/control/resume`.
- Do not power the servo or motor from the Arduino `5V` pin.

---

## 4. Project structure

```text
industrial-product-inspection-system/
├── app.py
├── config.json
├── config.example.json
├── requirements.txt
├── best.pt
├── Production_DB.db
├── hardware.example.json
├── hardware.arduino.example.json
├── hardware/
│   ├── __init__.py
│   ├── base.py
│   ├── settings.py
│   ├── simulation.py
│   ├── serial.py
│   └── coordinator.py
├── arduino/
│   └── quality_inspection_controller/
│       ├── config.h
│       └── quality_inspection_controller.ino
├── vision/
│   ├── detector.py
│   ├── calibration.py
│   ├── calibrate.py
│   └── stream.py
├── routes/
│   ├── control.py
│   ├── hardware.py
│   ├── calibration.py
│   ├── stats.py
│   └── report.py
├── database/
│   ├── db.py
│   ├── models.py
│   └── insert_dummy.py
├── gpio/
│   └── controller.py           # legacy Raspberry Pi controller
├── templates/
├── static/
├── tests/
└── docs/
    ├── ARDUINO_HARDWARE.md
    ├── paper.pdf
    └── report.pdf
```

---

## 5. Installation

From the project root on Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

Requirements include Flask, Ultralytics, OpenCV, NumPy, ReportLab, Matplotlib, Flask-CORS, and `pyserial`.

The model file `best.pt` must exist in the project root and must contain classes compatible with the inspection code.

For a webcam other than index `0`:

```powershell
$env:CAMERA_INDEX = "1"
$env:CAMERA_SOURCE = "usb"
```

---

## 6. Configuration

### Hardware configuration

`hardware.json` is local-only and ignored by git. For simulation, copy the simulation template:

```powershell
Copy-Item hardware.example.json hardware.json
```

For Arduino, copy the documented Arduino template and replace `COM3` with the port from Windows Device Manager:

```powershell
Copy-Item hardware.arduino.example.json hardware.json
```

Arduino mode requires a non-empty port in `COM3` or `/dev/ttyUSB0` form. If the port is unavailable, the application starts with Arduino mode and reports the connection error; it does not fall back to simulation. If `HARDWARE_CONFIG` points to a missing file, startup fails instead of using defaults.

Environment overrides:

```powershell
$env:HARDWARE_MODE = "arduino"
$env:ARDUINO_PORT = "COM3"
$env:ARDUINO_BAUD = "115200"
$env:HARDWARE_CONFIG = "hardware.json"
```

Safety policies are also in `hardware.json`:

- `invalid_policy`: `pass_through`, `reject`, or `stop_conveyor`; the safe default is `reject`
- `unknown_sensor_policy`: `log_only` or `stop_conveyor`
- `serial_loss_policy`: `log_only` or `stop_conveyor`
- `queue_timeout_seconds`
- `max_queue_size`
- `software_estop_requires_resume`

### Height calibration

`config.json` is local-only and is not valid until calibrated. `config.example.json` documents the fields; it deliberately uses `pixels_per_mm: 0.0` so an uncalibrated system reports `INVALID` instead of silently passing products.

With an OpenCV GUI build, calibrate interactively from a still image:

```powershell
python -m vision.calibrate --image reference.jpg --height-mm 50
```

Or from webcam index `0`:

```powershell
python -m vision.calibrate --camera-index 0 --height-mm 50
```

Click the reference object's top and bottom in the calibration window.

The installed `opencv-python-headless` package cannot open an interactive window. Use measured pixel coordinates instead:

```powershell
python -m vision.calibrate --image reference.jpg --height-mm 50 --top-y 120 --bottom-y 220
```

The tool writes `pixels_per_mm`, `reference_height_px`, and `reference_height_mm` to `config.json`.

Important fields:

| Field | Meaning |
| --- | --- |
| `pixels_per_mm` | Vertically measured scale; must be greater than zero |
| `target_height_mm` | Acceptable target height |
| `tolerance_mm` | Allowed absolute deviation |
| `trigger_x` | Pixel line where a product is counted |
| `measurement_zone_px` | Width of the sampling zone after/before trigger |
| `min_height_samples` | Minimum frames required before classification |
| `min_confidence` | Minimum YOLO confidence |
| `max_sample_variation` | Maximum permitted variation among samples |
| `flow_direction` | `right_to_left` or `left_to_right`; determines which side of the trigger is sampled |

`/api/calibration` can read and update these values at runtime.

---

## 7. Running the application

```powershell
python app.py
```

Open:

```text
http://localhost:5000/
http://localhost:5000/dashboard.html
```

Logs are written to `logs/inspection.log` as configured in `hardware.json`.

Run the tests:

```powershell
python -m unittest discover -s tests -v
```

---

## 8. REST API

### Control — `/api/control`

| Endpoint | Method | Description |
| --- | --- | --- |
| `/toggle-main` | `POST` | Toggle conveyor motor |
| `/toggle-bad` | `POST` | Toggle legacy reject-belt control |
| `/run-pusher` | `POST` | Manually fire one reject cycle |
| `/stop-pusher` | `POST` | Stop/retract reject output |
| `/emergency` | `POST` | Activate software E-stop and clear queue |
| `/resume` | `POST` | Resume after E-stop; blocked while physical E-stop is active |
| `/status` | `GET` | Hardware state plus reject coordinator status |

### Hardware — `/api/hardware`

| Endpoint | Method | Description |
| --- | --- | --- |
| `/config` | `GET` | Current non-secret hardware settings and connection state |
| `/config` | `POST` | Update settings; mode changes require restart |
| `/connect` | `POST` | Connect/reconnect hardware |
| `/disconnect` | `POST` | Disconnect hardware |
| `/queue` | `GET` | Pending entries and queued inspection decisions |
| `/queue/reset` | `POST` | Clear coordinator queue state |
| `/simulate/sensor` | `POST` | Simulation-only sensor injection |
| `/simulate/estop` | `POST` | Simulation-only E-stop injection |

### Calibration — `/api/calibration`

| Endpoint | Method | Description |
| --- | --- | --- |
| `""` | `GET` | Current inspection config, calibration flag, runtime status |
| `""` | `POST` | Update inspection config at runtime |

### Statistics — `/api/stats`

| Endpoint | Method | Description |
| --- | --- | --- |
| `/summary` | `GET` | Overall pass/reject/invalid summary |
| `/monthly` | `GET` | Monthly aggregates |
| `/weekly` | `GET` | Weekly aggregates |

### Report and video

| Endpoint | Method | Description |
| --- | --- | --- |
| `/api/report?date=YYYY-MM-DD` | `GET` | Download PDF production report |
| `/video_feed` | `GET` | Live MJPEG stream |

---

## 9. Database

SQLite database: `Production_DB.db`.

Table `products` contains the original fields plus inspection metadata:

| Column group | Fields |
| --- | --- |
| Core | `id`, `status`, `color`, `created_at` |
| Tracking | `track_id`, `confidence` |
| Height | `height_px`, `height_mm`, `delta_mm`, `status_reason` |
| Configuration snapshot | `target_mm`, `tolerance_mm`, `pixels_per_mm`, `measure_method` |

`database/models.py` adds missing columns to older databases automatically. Statistics map legacy `OK` to pass and `NOT_OK` to reject, so summary and monthly totals include older rows instead of silently excluding them.

Seed UI test data with:

```powershell
python database/insert_dummy.py
```

The checked-in local database may contain smoke-test rows and should not be treated as production data.

---

## 10. Dashboard

`http://localhost:5000/dashboard.html` provides:

- Live annotated video stream.
- Motor and hardware status, including connection and E-stop state.
- Conveyor, reject-belt, and manual reject controls.
- `RESUME AFTER E-STOP` control.
- Pass/reject/invalid counters and defect rate.
- Monthly and weekly charts.
- PDF report export.

---

## 11. Known limitations

- Height is a bbox-derived estimate, not metrology-grade measurement.
- No lens distortion, perspective, depth, or out-of-plane position correction is implemented.
- ±2 mm accuracy is a configuration target, not a validated result.
- FIFO rejection assumes single-file flow with no overtaking.
- No encoder or conveyor speed feedback is implemented.
- `best.pt` class compatibility must be verified.
- API endpoints have no authentication.
- SQLite writes are synchronous and may need a queue for high-throughput lines.
- The physical build requires electrical safety review and end-to-end validation.

---

## 12. Project documentation

| Document | Path |
| --- | --- |
| Arduino/Windows setup | [`docs/ARDUINO_HARDWARE.md`](docs/ARDUINO_HARDWARE.md) |
| Academic paper | [`docs/paper.pdf`](docs/paper.pdf) |
| Technical report | [`docs/report.pdf`](docs/report.pdf) |

---

## 13. Acknowledgements

This project was supervised by **Prof. Mohamed Moawad**, whose guidance, technical feedback, and continuous support throughout the development process were instrumental in bringing this system to completion.

We would also like to thank the Communications and Computers Engineering Department for providing the resources and environment necessary to carry out this graduation project.

---

## 14. Team members

- Ahmed Hamada Atef Sayed Sheta
- Ahmed Reda Badrakhan Badrakhan
- Ahmed Sayed Ibrahim El-Yammany
- Ahmed Shreif Mahmoud AbdAlAty
- Ayman Mohamed El-Said Awad
- Khaled Ahmed Alsayed El-Basionny
- Omar Nagy Eldesoky Mohamed
- Mosad Nabil Mosad Abokammer

---

## 15. License

This project was developed as a graduation project and is shared for educational purposes. All rights reserved by the authors unless otherwise stated.
