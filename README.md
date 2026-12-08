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

## Inspection Workflow

```mermaid
flowchart LR
    A[Product on conveyor] --> B[Camera capture]
    B --> C[YOLOv8 detection and tracking]
    C --> D[Height measurement]
    D --> E[Pixel to mm calibration]
    E --> F{Decision}
    F -->|Within tolerance| G[PASS]
    F -->|Out of tolerance| H[REJECT]
    F -->|Unreliable reading| I[INVALID]
    G --> J[VisionSystem stores result in SQLite / batch state]
    H --> J
    I --> J
    J --> K[RejectCoordinator queues/orders result]
    K --> L[Arduino hardware interface]
    L --> M[Conveyor and reject servo]
    J --> N[Quality Inspection Dashboard]
    N --> O[Batch monitor / SPC / reports]
```

## Main Features

- Live camera-based inspection
- Product detection and tracking using YOLOv8 and ByteTrack
- Pixel-to-millimetre calibration for height measurement
- PASS, REJECT, and INVALID decision logic
- Batch-wise counts and quality statistics
- X-bar and R charts for process monitoring
- Optional ROS 2 bridge for observing inspection/hardware state and issuing supported control commands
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

## ROS 2 Backend

The repository includes a ROS 2 workspace under `ros2_ws/` with an implemented in-process bridge in `ros2_ws/src/quality_inspection_core`. The `application_bridge` executable starts the existing Flask dashboard/backend and attaches the `quality_inspection_backend` ROS node inside the same process.

This bridge observes existing inspection state; it does not duplicate inspection decisions, create a second camera loop, own the serial connection, or write separate database records. `VisionSystem` remains the source of inspection decisions and database writes, and `RejectCoordinator` remains the owner of product ordering and sensor-triggered reject-station actuation.

ROS startup is opt-in. Normal operation remains:

```powershell
python app.py
```

To run the ROS-enabled application bridge (when a ROS 2 environment is available):

```bash
export SM3012_ROS_ENABLED=1
ros2 run quality_inspection_core application_bridge
```

On Windows PowerShell, set the environment variable before running the bridge in the appropriate ROS-enabled environment.

```mermaid
flowchart TB
    subgraph App[Existing Flask application process]
        VS[VisionSystem<br/>camera, detection, decision, SQLite writes]
        RC[RejectCoordinator<br/>queue/order and sensor-triggered reject]
        HW[HardwareController<br/>Arduino/simulation interface]
        BR[RosBackendBridge / quality_inspection_backend node]
        VS -->|inspection listener| BR
        RC -->|status/counters| BR
        HW -->|status/commands| BR
        BR -->|set_calibration / reset / conveyor / e-stop / resume| VS
        BR --> RC
        BR --> HW
    end

    BR -->|publishes| T1[/inspection/measurement/]
    BR -->|publishes| T2[/inspection/result/]
    BR -->|publishes| T3[/batch/status/]
    BR -->|publishes| T4[/hardware/status/]
    S1[/inspection/set_calibration/] --> BR
    S2[/batch/reset/] --> BR
    S3[/hardware/set_conveyor/] --> BR
    S4[/hardware/emergency_stop/] --> BR
    S5[/hardware/resume/] --> BR
    S6[/hardware/reset_reject_queue/] --> BR
```

### Implemented ROS 2 interfaces

| Interface | Type | Purpose |
|---|---|---|
| `/inspection/measurement` | `quality_inspection_interfaces/msg/Measurement` topic | Publishes completed inspection measurement fields from the existing VisionSystem result. |
| `/inspection/result` | `quality_inspection_interfaces/msg/InspectionResult` topic | Publishes the existing PASS/REJECT/INVALID decision result. |
| `/batch/status` | `quality_inspection_interfaces/msg/BatchStatus` topic | Publishes batch counters from the existing coordinator state. |
| `/hardware/status` | `quality_inspection_interfaces/msg/HardwareStatus` topic | Publishes hardware/controller status from the existing controller. |
| `/inspection/set_calibration` | `quality_inspection_interfaces/srv/SetCalibration` service | Saves/applies calibration through existing application logic. |
| `/batch/reset` | `quality_inspection_interfaces/srv/ResetBatch` service | Resets the in-memory reject queue while retaining existing database records. |
| `/hardware/set_conveyor` | `std_srvs/srv/SetBool` service | Requests conveyor start/stop through the existing hardware controller and reports actual acceptance. |
| `/hardware/emergency_stop` | `std_srvs/srv/Trigger` service | Latches the existing emergency-stop behavior. |
| `/hardware/resume` | `std_srvs/srv/Trigger` service | Requests the existing guarded resume behavior. |
| `/hardware/reset_reject_queue` | `std_srvs/srv/Trigger` service | Clears the existing reject queue. |

Notes:

- The interface package also defines `SpcPoint`, but the bridge does not publish invented SPC values.
- No `/fire_gate` service is provided; reject actuation remains owned by the existing `RejectCoordinator` on the reject-sensor path.
- The ROS 2 workspace and interface definitions are in [`ros2_ws/`](ros2_ws/). Backend details are documented in [docs/ROS2_BACKEND.md](docs/ROS2_BACKEND.md).

## Repository Structure

```text
.
|-- app.py                         Flask dashboard/app entry point
|-- best.pt                        YOLO model
|-- requirements.txt               Python dependencies
|-- config.example.json            Example calibration settings
|-- hardware.example.json          Example simulation hardware config
|-- hardware.arduino.example.json  Example Arduino hardware config
|-- ros2_ws/                       ROS 2 workspace
|   `-- src/
|       |-- quality_inspection_interfaces/  ROS 2 msg/srv definitions
|       |-- quality_inspection_core/        In-process ROS bridge (application_bridge)
|       `-- quality_inspection_bringup/     Launch/config package
|-- arduino/                       Arduino controller firmware
|-- vision/                        Detection, calibration, streaming
|-- hardware/                      Hardware interface and reject coordination
|-- routes/                        Dashboard/API routes
|-- database/                      SQLite storage
|-- templates/                     Dashboard pages
|-- static/                        CSS and JavaScript
|-- tests/                         Automated tests
`-- docs/                          Project documentation
```

## Setup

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

### 4. ROS 2 workspace (optional)

The ROS 2 bridge is optional. Normal `python app.py` runs without ROS.

When a ROS 2 environment is available, build the workspace:

```bash
cd ros2_ws
colcon build
source install/setup.bash
```

ROS build/service discovery and physical hardware checks were not run in this environment because WSL access was unavailable.

## Run

```powershell
python app.py
```

Open:

```text
http://127.0.0.1:5000
```

## Tests

```powershell
python -m unittest discover -s tests -v
```

## Notes

- `best.pt` should be present in the project root.
- `config.json`, `hardware.json`, logs, and the local SQLite database are kept out of Git.
- Simulation mode can be used when the conveyor hardware is not connected.
- Physical hardware should be tested carefully before real operation.
- The ROS 2 bridge is opt-in (`SM3012_ROS_ENABLED=1`) and was not validated with ROS build/service discovery or physical hardware in this environment because WSL access was unavailable.
