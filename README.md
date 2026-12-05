# SM3012 Quality Inspection Project

This repository contains our SM3012 (Advanced Cyber Physical Systems) project: an automated quality inspection and batch monitoring system for products moving on a conveyor.

The system measures product height from a camera feed, compares it with the configured tolerance, and marks each item as PASS, REJECT, or INVALID. Inspection results are stored for batch monitoring, SPC charts, and reporting. The operator dashboard for this project is called the **Quality Inspection Dashboard**.

## Team

| Name | Roll No. |
|---|---|
| Abhinav Giri | 24BSM001 |
| Lavanya Chandel | 24BSM035 |
| Shreya Saxena | 24BSM057 |

## Project Overview

Manual inspection is slow and can become inconsistent over long runs. Our goal was to build a small inspection setup that checks each product the same way, keeps a record of every result, and shows batch quality trends.

The inspection flow is:

1. A product enters the inspection area on the conveyor.
2. The camera captures the product image.
3. The vision pipeline detects and tracks the product.
4. The system measures height and converts pixels to millimetres using calibration.
5. The measured value is compared with the target height and tolerance.
6. The product is marked as PASS, REJECT, or INVALID.
7. The result is saved to the database and added to the active batch.
8. The dashboard shows live results, batch statistics, and X-bar / R charts.
9. The reject mechanism acts only when the product reaches the reject station.

## System Flow

`mermaid
flowchart LR
    A[Product on conveyor] --> B[Camera capture]
    B --> C[YOLOv8 detection and tracking]
    C --> D[Height measurement]
    D --> E[Pixel to mm calibration]
    E --> F{Within tolerance?}
    F -->|Yes| G[PASS]
    F -->|No| H[REJECT]
    F -->|Reading not reliable| I[INVALID]
    G --> J[Save to SQLite / batch record]
    H --> J
    I --> J
    J --> K[Reject coordinator]
    K --> L[Arduino hardware interface]
    L --> M[Conveyor and reject servo]
    J --> N[Quality Inspection Dashboard]
    N --> O[Batch monitor / SPC / reports]
`

## ROS 2 Backend

ROS 2 Humble is the backend communication layer used in the project design. It separates the system into nodes so vision, inspection logic, SPC, storage, dashboard updates, and hardware control can be handled independently.

`mermaid
flowchart TB
    CAM[Camera Node] -->|/inspection/measurement| VIS[Vision / Inspection Node]
    VIS -->|/inspection/result| BATCH[Batch and Database Node]
    VIS -->|/inspection/result| SPC[SPC Node]
    VIS -->|/hardware/reject_command| HW[Hardware Interface Node]
    SENSOR[Entry / Reject Sensors] --> HW
    HW --> ARD[Arduino Controller]
    ARD --> ACT[Conveyor + Reject Mechanism]
    BATCH --> DB[(SQLite)]
    SPC --> CHART[X-bar / R Charts]
    DB --> DASH[Quality Inspection Dashboard]
    CHART --> DASH
`

| ROS 2 part | Role in this project |
|---|---|
| Vision node | Publishes product measurement from the camera feed |
| Inspection node | Applies tolerance rules and publishes PASS/REJECT/INVALID |
| Batch/database node | Stores results and updates batch counts |
| SPC node | Calculates X-bar and R values from valid subgroups |
| Hardware interface node | Sends conveyor/reject commands and reads sensor status |
| Dashboard bridge | Provides live status and records to the dashboard |
| Topics | Carry measurements, results, batch status, SPC points, and hardware status |
| Services | Handle start/stop, calibration updates, and reset actions |

The ROS 2 workspace layout is in [
os2_ws/](ros2_ws/) and the backend design is documented in [docs/ROS2_BACKEND.md](docs/ROS2_BACKEND.md).

## Main Features

- Live camera-based inspection
- Product detection and tracking using YOLOv8 and ByteTrack
- Pixel-to-millimetre calibration for height measurement
- PASS, REJECT, and INVALID decision logic
- Batch-wise counts and quality statistics
- X-bar and R charts for process monitoring
- ROS 2 backend structure for node-based communication
- Hardware interface for conveyor and reject control
- SQLite storage and inspection reports
- Simulation mode for testing without physical hardware

## Hardware

For a real conveyor setup, the project needs a camera, conveyor, entry/reject sensors, actuator, motor driver, power supply, and a controller. Arduino is used in this repository as the hardware interface option for the conveyor and reject mechanism.

For software testing, the project can also be run in simulation mode without the physical machine.

Related files:

- [docs/ROS2_BACKEND.md](docs/ROS2_BACKEND.md)
- [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md)
- [hardware.arduino.example.json](hardware.arduino.example.json)
- [hardware.example.json](hardware.example.json)

## Repository Structure

`	ext
.
|-- app.py                         Flask dashboard/app entry point
|-- best.pt                        YOLO model
|-- requirements.txt               Python dependencies
|-- config.example.json            Example calibration settings
|-- hardware.example.json          Example simulation hardware config
|-- hardware.arduino.example.json  Example Arduino hardware config
|-- ros2_ws/                       ROS 2 backend workspace
|   -- src/
|       |-- quality_inspection_interfaces/
|       -- quality_inspection_bringup/
|-- arduino/                       Arduino controller firmware
|-- vision/                        Detection, calibration, streaming
|-- hardware/                      Hardware interface and reject coordination
|-- routes/                        Dashboard/API routes
|-- database/                      SQLite storage
|-- templates/                     Dashboard pages
|-- static/                        CSS and JavaScript
|-- tests/                         Automated tests
-- docs/                          Project documentation
`

## Setup

### 1. Install Python dependencies

`powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
`

### 2. Create local config files

`powershell
Copy-Item config.example.json config.json
Copy-Item hardware.example.json hardware.json
`

Use hardware.arduino.example.json as the starting point when connecting Arduino hardware.

### 3. Calibrate the measurement

`powershell
python -m vision.calibrate --image reference.jpg --height-mm 50 --top-y 120 --bottom-y 220
`

### 4. ROS 2 workspace

`ash
cd ros2_ws
colcon build
source install/setup.bash
`

The ROS 2 package layout and message/service design are in [
os2_ws/](ros2_ws/).

## Run

`powershell
python app.py
`

Open:

`	ext
http://127.0.0.1:5000
`

## Tests

`powershell
python -m unittest discover -s tests -v
`

## Notes

- est.pt should be present in the project root.
- config.json, hardware.json, logs, and the local SQLite database are kept out of Git.
- Simulation mode can be used when the conveyor hardware is not connected.
- Physical hardware should be tested carefully before real operation.
