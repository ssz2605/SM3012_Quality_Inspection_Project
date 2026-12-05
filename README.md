# SM3012 Quality Inspection Project

This is our SM3012 (Advanced Cyber Physical Systems) project: an automated quality inspection system for products moving on a conveyor. The system measures product height from a camera feed, checks whether it falls within the allowed tolerance, and then accepts or rejects the product.

We built the software around a live dashboard called **FORCE Quality Inspection**, which shows inspection results, batch summaries, SPC charts, and inspection history.

## Team

- Abhinav Giri (24BSM001)
- Lavanya Chandel (24BSM035)
- Shreya Saxena (24BSM057)

## Project overview

Manual inspection is slow and can vary from person to person. In this project, we wanted a simple automated setup that could inspect each box consistently and keep a record of every result.

The system captures each product using a USB webcam, detects the product with YOLOv8, measures its height, and compares the measured value with the target height and tolerance. Based on that comparison, the product is marked as:

- **PASS** when the height is within tolerance
- **REJECT** when the height is outside tolerance
- **INVALID** when the reading cannot be trusted (for example, insufficient samples or measurement issues)

Accepted products continue on the line, while rejected products are handled by the reject mechanism. The dashboard also keeps batch-wise records and shows X-bar and R charts for basic process monitoring.

## How the system works

`mermaid
flowchart LR
    A[USB camera] --> B[Frame capture]
    B --> C[YOLOv8 detection and tracking]
    C --> D[Height measurement]
    D --> E[Calibration: pixels to mm]
    E --> F{Decision}
    F -->|Within tolerance| G[PASS]
    F -->|Outside tolerance| H[REJECT]
    F -->|Not reliable| I[INVALID]
    G --> J[SQLite record]
    H --> J
    I --> J
    J --> K[Reject coordinator]
    K --> L[Arduino controller]
    L --> M[Conveyor and reject servo]
    J --> N[Dashboard, batch stats, SPC, reports]
`

## Main features

- Live camera-based inspection from a USB webcam
- Product detection and tracking using YOLOv8 and ByteTrack
- Pixel-to-millimetre calibration for height measurement
- Configurable target height, tolerance, and measurement settings
- PASS / REJECT / INVALID decision logic
- Arduino-based conveyor and reject control over serial communication
- FIFO reject coordination using entry and reject-station events
- Dashboard pages for live inspection, batch monitoring, SPC analytics, and inspection history
- PDF report generation and SQLite storage
- Simulation mode for testing without physical hardware

## Repository structure

`	ext
.
|-- app.py                         Flask application entry point
|-- best.pt                        YOLO model used for detection
|-- requirements.txt               Python dependencies
|-- config.example.json            Example calibration/settings file
|-- hardware.example.json          Example simulation hardware config
|-- hardware.arduino.example.json  Example Arduino hardware config
|-- arduino/
|   -- quality_inspection_controller/   Arduino firmware
|-- vision/                        Detection, calibration, and streaming
|-- hardware/                      Hardware abstraction and reject coordination
|-- routes/                        Flask API routes
|-- database/                      SQLite database helpers
|-- templates/                     Dashboard pages
|-- static/                        CSS and JavaScript
|-- tests/                         Automated tests
-- docs/                          Hardware notes and project documents
`

## Setup

### 1. Install dependencies

`powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
`

### 2. Create local config files

config.json and hardware.json are kept local and are ignored by Git.

`powershell
Copy-Item config.example.json config.json
Copy-Item hardware.example.json hardware.json
`

If you are using Arduino hardware, start from hardware.arduino.example.json and set the correct COM port.

### 3. Calibrate the measurement

Calibration is needed before height values can be trusted.

Interactive calibration:

`powershell
python -m vision.calibrate --image reference.jpg --height-mm 50
`

Headless calibration:

`powershell
python -m vision.calibrate --image reference.jpg --height-mm 50 --top-y 120 --bottom-y 220
`

The calibration values are saved to config.json.

## Running the project

`powershell
python app.py
`

Open the dashboard at:

`	ext
http://127.0.0.1:5000
`

To use a different camera index:

`powershell
 = "1"
python app.py
`

## Hardware and safety

The physical setup uses a USB webcam, Arduino Uno, conveyor motors, entry/reject sensors, and a servo-based reject mechanism. The Arduino firmware and wiring notes are in:

- docs/ARDUINO_HARDWARE.md

Please take care while testing with real hardware:

- Keep a physical emergency stop in the actuator power path.
- Do not power motors or the servo directly from the Arduino 5V pin.
- Test in simulation mode before connecting the full machine.
- Validate sensor timing and reject action on the actual conveyor setup.

## Testing

The repository includes tests for calibration, hardware settings, serial communication, reject coordination, stats, and simulation behaviour.

`powershell
python -m unittest discover -s tests -v
`

## Notes

- est.pt should be present in the project root.
- Local runtime files such as config.json, hardware.json, logs, and the SQLite database are not pushed to GitHub.
- The current system is a project prototype and should be validated carefully before any real industrial use.
