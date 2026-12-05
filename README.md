# SM3012 Quality Inspection Project

A camera-based product inspection system built for our SM3012 project. It uses a USB webcam and a YOLOv8 model to measure product height on a conveyor, decide whether a product should pass or be rejected, and coordinate the physical reject action through an Arduino.

The project also includes a Flask dashboard for live monitoring, calibration, hardware controls, and inspection reports.

## Team

- Abhinav Giri (24BSM001)
- Lavanya Chandel (24BSM035)
- Shreya Saxena (24BSM057)

## What the system does

- Captures live frames from a USB webcam using OpenCV.
- Detects and tracks products with YOLOv8 and ByteTrack.
- Converts pixel measurements to millimetres using a calibration file.
- Classifies each product as `PASS`, `REJECT`, or `INVALID`.
- Stores inspection results in a local SQLite database.
- Sends motor and reject commands to an Arduino over USB serial.
- Uses entry and reject-station sensor events to keep reject decisions in order.
- Shows live status, charts, calibration, and reports in a web dashboard.

## How it works

```mermaid
flowchart TD
    A[USB Camera] --> B[OpenCV frame capture]
    B --> C[YOLOv8 detection + ByteTrack ID]
    C --> D[Height measurement in pixels]
    D --> E[Calibration: pixels to mm]
    E --> F{Inspection decision}
    F -->|Within tolerance| G[PASS]
    F -->|Outside tolerance| H[REJECT]
    F -->|Cannot measure safely| I[INVALID]
    G --> J[Save result to SQLite]
    H --> J
    I --> J
    J --> K[Reject coordinator queue]
    K --> L[Arduino serial commands]
    M[Entry sensor] --> L
    N[Reject station sensor] --> L
    L --> O[Conveyor motor / reject servo]
    J --> P[Flask dashboard and reports]
```

## Project structure

```text
SM3012_Quality_Inspection_Project/
|-- app.py                     # Flask app entry point
|-- best.pt                    # Trained YOLO model
|-- requirements.txt           # Python dependencies
|-- config.example.json        # Sample calibration config
|-- hardware.example.json      # Sample simulation hardware config
|-- hardware.arduino.example.json
|
|-- arduino/
|   `-- quality_inspection_controller/
|       |-- quality_inspection_controller.ino
|       `-- config.h
|
|-- vision/
|   |-- detector.py            # Detection, tracking, measurement
|   |-- calibration.py         # Pixel-to-mm calibration logic
|   |-- calibrate.py           # Calibration helper script
|   `-- stream.py              # Video streaming helpers
|
|-- hardware/
|   |-- base.py                # Hardware interface
|   |-- serial.py              # Arduino serial controller
|   |-- simulation.py          # Simulation mode
|   |-- coordinator.py         # Reject queue coordination
|   `-- settings.py            # Hardware config loading
|
|-- routes/
|   |-- control.py             # Motor/actuator controls
|   |-- hardware.py            # Hardware status/config routes
|   |-- calibration.py         # Calibration API
|   |-- stats.py               # Dashboard statistics
|   `-- report.py              # PDF report generation
|
|-- database/
|   |-- db.py                  # SQLite connection/setup
|   |-- models.py              # Database helpers
|   `-- insert_dummy.py        # Sample data script
|
|-- templates/                 # Dashboard HTML pages
|-- static/                    # CSS and JavaScript
|-- tests/                     # Unit and integration tests
`-- docs/
    |-- ARDUINO_HARDWARE.md
    |-- paper.pdf
    `-- report.pdf
```

## Setup

### 1. Create a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Add local configuration

The real config files are kept local and are not committed to Git.

```powershell
Copy-Item config.example.json config.json
Copy-Item hardware.example.json hardware.json
```

For Arduino mode, use `hardware.arduino.example.json` as the starting point and set the correct COM port.

### 3. Calibrate the camera

The system needs a valid `pixels_per_mm` value before height measurements can be trusted.

Interactive calibration (if OpenCV GUI is available):

```powershell
python -m vision.calibrate --image reference.jpg --height-mm 50
```

Headless calibration using measured pixel coordinates:

```powershell
python -m vision.calibrate --image reference.jpg --height-mm 50 --top-y 120 --bottom-y 220
```

This writes calibration values to `config.json`.

## Running the app

```powershell
python app.py
```

Then open:

```text
http://127.0.0.1:5000
```

If you need a different camera:

```powershell
$env:CAMERA_INDEX = "1"
python app.py
```

## Hardware notes

The hardware side is designed around an Arduino Uno, a USB webcam, conveyor motors, an entry sensor, a reject sensor, and a servo-based reject mechanism.

Before connecting real hardware, read:

- `docs/ARDUINO_HARDWARE.md`

Important safety points:

- Use a physical emergency stop in the motor and servo power path.
- Do not power motors or servos from the Arduino 5V pin.
- Keep simulation mode available for testing without the machine.
- Physical hardware behaviour should be validated on the actual setup before deployment.

## Testing

The repository includes Python tests for calibration, hardware settings, serial communication, coordinator logic, stats, and simulated app behaviour.

```powershell
python -m unittest discover -s tests -v
```

## Notes

- `best.pt` must be present in the project root.
- `config.json`, `hardware.json`, local logs, and the local database are intentionally ignored by Git.
- The dashboard is meant for local/demo use; authentication and deployment hardening would be needed for a real production setup.
