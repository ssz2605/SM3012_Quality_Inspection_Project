<div align="center">

# FORCE Quality Inspection

**Camera-based automated quality inspection and batch monitoring for products on a conveyor**

SM3012 · Advanced Cyber Physical Systems

![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)
![ROS 2](https://img.shields.io/badge/ROS_2-Humble-22314E?logo=ros&logoColor=white)
![YOLOv8](https://img.shields.io/badge/YOLOv8-ByteTrack-00A3E0)
![Flask](https://img.shields.io/badge/Flask-Dashboard-000000?logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Storage-003B57?logo=sqlite&logoColor=white)
![Arduino](https://img.shields.io/badge/Arduino-Hardware-00979D?logo=arduino&logoColor=white)

</div>

---

## Contents

- [Overview](#overview)
- [How It Works](#how-it-works)
- [ROS 2 Backend](#ros-2-backend)
- [Features](#features)
- [Hardware](#hardware)
- [Repository Structure](#repository-structure)
- [Getting Started](#getting-started)
- [Tests](#tests)
- [Notes](#notes)
- [Team](#team)

---

## Overview

Manual inspection is slow and becomes inconsistent over long runs. This project is a small inspection setup that checks every product the same way, keeps a record of each result, and shows batch quality trends.

The system measures product height from a camera feed, compares it with the configured target and tolerance, and marks each item as one of three outcomes:

| Result | Meaning |
|:---:|---|
| ✅ **PASS** | Height is within tolerance |
| ❌ **REJECT** | Height is outside tolerance |
| ⚠️ **INVALID** | The reading is not reliable |

Every result is stored for batch monitoring, SPC charts, and reports. The operator dashboard is called **FORCE Quality Inspection**.

---

## How It Works

1. A product enters the inspection area on the conveyor.
2. The camera captures the product image.
3. The vision pipeline detects and tracks the product.
4. Height is measured and converted from pixels to millimetres using calibration.
5. The measured value is compared with the target height and tolerance.
6. The product is marked PASS, REJECT, or INVALID.
7. The result is saved to the database and added to the active batch.
8. The dashboard shows live results, batch statistics, and X-bar / R charts.
9. The reject mechanism acts only when the product reaches the reject station.

### System Flow

```mermaid
flowchart LR
    A[Product on conveyor] --> B[Camera capture]
    B --> C[YOLOv8 detection<br/>and tracking]
    C --> D[Height measurement]
    D --> E[Pixel to mm<br/>calibration]
    E --> F{Within tolerance?}
    F -->|Yes| G[PASS]
    F -->|No| H[REJECT]
    F -->|Reading not reliable| I[INVALID]
    G --> J[(SQLite / batch record)]
    H --> J
    I --> J
    J --> K[Reject coordinator]
    K --> L[Arduino interface]
    L --> M[Conveyor and<br/>reject servo]
    J --> N[FORCE dashboard]
    N --> O[Batch monitor<br/>SPC / reports]

    style G fill:#d4edda,stroke:#28a745,color:#000
    style H fill:#f8d7da,stroke:#dc3545,color:#000
    style I fill:#fff3cd,stroke:#e0a800,color:#000
```

### Decision Logic

```mermaid
stateDiagram-v2
    [*] --> Measured
    Measured --> INVALID: reading not reliable
    Measured --> Compare: reading valid
    Compare --> PASS: within tolerance
    Compare --> REJECT: outside tolerance
    PASS --> Stored
    REJECT --> Stored
    INVALID --> Stored
    Stored --> [*]
```

### Reject Timing

The reject actuator is not triggered when the decision is made. It acts only when the product physically reaches the reject station.

```mermaid
sequenceDiagram
    participant V as Vision / Inspection
    participant B as Batch + Database
    participant C as Reject Coordinator
    participant H as Hardware Interface
    participant A as Arduino

    V->>B: Publish result
    V->>C: REJECT decision
    Note over C: Hold until product<br/>reaches reject station
    H->>C: Reject sensor triggered
    C->>H: Reject command
    H->>A: Actuate reject servo
    A-->>H: Status
```

---

## ROS 2 Backend

ROS 2 Humble is the communication layer of the project design. It splits the system into nodes so vision, inspection logic, SPC, storage, dashboard updates, and hardware control run independently.

```mermaid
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
    DB --> DASH[FORCE Dashboard]
    CHART --> DASH
```

| ROS 2 part | Role in this project |
|---|---|
| Vision node | Publishes product measurement from the camera feed |
| Inspection node | Applies tolerance rules and publishes PASS / REJECT / INVALID |
| Batch / database node | Stores results and updates batch counts |
| SPC node | Calculates X-bar and R values from valid subgroups |
| Hardware interface node | Sends conveyor and reject commands, reads sensor status |
| Dashboard bridge | Provides live status and records to the dashboard |
| Topics | Carry measurements, results, batch status, SPC points, and hardware status |
| Services | Handle start / stop, calibration updates, and reset actions |

The workspace layout is in [`ros2_ws/`](ros2_ws/) and the backend design is documented in [`docs/ROS2_BACKEND.md`](docs/ROS2_BACKEND.md).

---

## Features

- 🎥 Live camera-based inspection
- 🧠 Product detection and tracking with YOLOv8 and ByteTrack
- 📏 Pixel-to-millimetre calibration for height measurement
- ✅ PASS, REJECT, and INVALID decision logic
- 📦 Batch-wise counts and quality statistics
- 📈 X-bar and R charts for process monitoring
- 🔗 ROS 2 node-based backend structure
- ⚙️ Hardware interface for conveyor and reject control
- 🗄️ SQLite storage and inspection reports
- 🧪 Simulation mode for testing without physical hardware

---

## Hardware

A real conveyor setup needs:

| Component | Purpose |
|---|---|
| Camera | Captures product images |
| Conveyor + motor driver | Moves products through the station |
| Entry / reject sensors | Detect product position |
| Actuator (reject servo) | Removes rejected products |
| Controller | Arduino is the hardware interface option used in this repository |
| Power supply | Powers the motor and actuator |

Without the physical machine, the project can run in **simulation mode** for software testing.

Related files:

- [`docs/ROS2_BACKEND.md`](docs/ROS2_BACKEND.md)
- [`docs/ARDUINO_HARDWARE.md`](docs/ARDUINO_HARDWARE.md)
- [`hardware.arduino.example.json`](hardware.arduino.example.json)
- [`hardware.example.json`](hardware.example.json)

---

## Repository Structure

```text
.
├── app.py                         Flask dashboard / app entry point
├── best.pt                        YOLO model
├── requirements.txt               Python dependencies
├── config.example.json            Example calibration settings
├── hardware.example.json          Example simulation hardware config
├── hardware.arduino.example.json  Example Arduino hardware config
├── ros2_ws/                       ROS 2 backend workspace
│   └── src/
│       ├── quality_inspection_interfaces/
│       └── quality_inspection_bringup/
├── arduino/                       Arduino controller firmware
├── vision/                        Detection, calibration, streaming
├── hardware/                      Hardware interface and reject coordination
├── routes/                        Dashboard / API routes
├── database/                      SQLite storage
├── templates/                     Dashboard pages
├── static/                        CSS and JavaScript
├── tests/                         Automated tests
└── docs/                          Project documentation
```

---

## Getting Started

### 1. Install Python dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Create local config files

```powershell
Copy-Item config.example.json config.json
Copy-Item hardware.example.json hardware.json
```

Use `hardware.arduino.example.json` as the starting point when connecting Arduino hardware.

### 3. Calibrate the measurement

```powershell
python -m vision.calibrate --image reference.jpg --height-mm 50 --top-y 120 --bottom-y 220
```

This maps the known object height (50 mm) to its pixel span (120 to 220), giving the pixel-to-millimetre scale used for every later measurement.

### 4. Build the ROS 2 workspace

```bash
cd ros2_ws
colcon build
source install/setup.bash
```

Package layout and message / service design are in [`ros2_ws/`](ros2_ws/).

### 5. Run

```powershell
python app.py
```

Then open <http://127.0.0.1:5000>.

---

## Tests

```powershell
python -m unittest discover -s tests -v
```

---

## Notes

- `best.pt` must be present in the project root.
- `config.json`, `hardware.json`, logs, and the local SQLite database are kept out of Git.
- Simulation mode can be used when the conveyor hardware is not connected.
- Test physical hardware carefully before real operation.

---

## Team

| Name | Roll No. |
|---|---|
| Abhinav Giri | 24BSM001 |
| Lavanya Chandel | 24BSM035 |
| Shreya Saxena | 24BSM057 |
