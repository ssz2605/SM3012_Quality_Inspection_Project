# SM3012 Quality Inspection Project

This is our SM3012 (Advanced Cyber Physical Systems) project: an automated quality inspection and batch monitoring system for products moving on a conveyor. The project uses **ROS 2 Humble** as the backend for communication between the vision, inspection, batch monitoring, SPC, and hardware interface components.

The operator-facing dashboard is called **FORCE Quality Inspection**. It shows live inspection results, batch summaries, X-bar / R charts, inspection history, and system status.

## Team

- Abhinav Giri (24BSM001)
- Lavanya Chandel (24BSM035)
- Shreya Saxena (24BSM057)

## Project overview

Manual inspection is slow and can vary from person to person. In this project, we wanted a setup that could inspect each product consistently, record every result, and monitor process variation over a batch.

The inspection flow is:

1. A product enters the inspection area on the conveyor.
2. A camera captures the product image.
3. The vision pipeline detects and tracks the product.
4. The system measures the required height and converts pixels to millimetres using calibration.
5. The measured value is compared with the configured target and tolerance.
6. The product is marked as **PASS**, **REJECT**, or **INVALID**.
7. The result is stored in the database and added to the active batch.
8. The dashboard shows live results, batch statistics, and SPC charts.
9. The reject mechanism is triggered only for products that should be rejected.

## Role of ROS 2 in the project

ROS 2 is the backend layer that connects the system as separate modules instead of one single program. This makes the project easier to test, extend, and explain as a cyber-physical system.

In the project architecture, ROS 2 is responsible for:

- Passing camera/measurement data between nodes.
- Publishing inspection decisions (PASS, REJECT, INVALID).
- Sending batch updates and inspection records to storage/monitoring modules.
- Providing service calls for operator actions such as start, stop, calibration, or reset.
- Connecting software decisions to the hardware interface for conveyor and reject control.
- Keeping dashboard/status updates separate from the vision and control logic.

The ROS 2 workspace layout for this backend is included in [os2_ws/](ros2_ws/) and the backend design is documented in [docs/ROS2_BACKEND.md](docs/ROS2_BACKEND.md).

## System architecture

`mermaid
flowchart LR
    A[USB Camera] --> B[Vision Node\nYOLOv8 + tracking]
    B -->|/inspection/measurement| C[Inspection Node\nheight check + tolerance]
    C -->|/inspection/result| D[Batch and Database Node]
    C -->|/inspection/result| E[SPC Node\nX-bar / R]
    C -->|/hardware/reject_command| F[Hardware Interface Node]
    G[Entry/Reject Sensors] --> F
    F --> H[Arduino / controller]
    H --> I[Conveyor + reject servo]
    D --> J[SQLite / records]
    E --> K[SPC data]
    J --> L[FORCE Dashboard]
    K --> L
    D --> L
    M[Operator] -->|ROS 2 services| C
    M -->|ROS 2 services| F
`

## Main features

- Live camera-based product inspection
- Product detection and tracking using YOLOv8 and ByteTrack
- Pixel-to-millimetre calibration for height measurement
- PASS / REJECT / INVALID decision logic
- Batch-wise inspection counting and quality statistics
- X-bar and R charts for Statistical Process Control
- ROS 2 backend architecture for node-based communication
- Hardware interface for conveyor/reject control (Arduino controller supported)
- Dashboard for live inspection, batch monitor, SPC analytics, and history
- SQLite storage and report generation
- Simulation mode for testing without physical hardware

## Hardware

For the real physical setup, hardware is needed: camera, conveyor, product sensors, motor/servo driver, reject mechanism, and a controller. Arduino is a suitable controller option for the hardware interface node, but the same ROS 2 interface can also work with another controller/PLC.

For software-only testing, the project can run in simulation mode without the physical conveyor hardware.

See:
- [docs/ROS2_BACKEND.md](docs/ROS2_BACKEND.md)
- [docs/ARDUINO_HARDWARE.md](docs/ARDUINO_HARDWARE.md)

## Repository structure

`	ext
.
|-- app.py                         Flask dashboard/app entry point
|-- best.pt                        YOLO model used for detection
|-- requirements.txt               Python dependencies
|-- config.example.json            Example calibration/settings file
|-- hardware.example.json          Example simulation hardware config
|-- hardware.arduino.example.json  Example Arduino hardware config
|-- ros2_ws/                       ROS 2 backend workspace
|   -- src/
|       |-- quality_inspection_interfaces/   ROS 2 message/service definitions
|       -- quality_inspection_bringup/      Launch/config package
|-- arduino/
|   -- quality_inspection_controller/       Arduino firmware for actuator control
|-- vision/                        Detection, calibration, and streaming
|-- hardware/                      Hardware abstraction and reject coordination
|-- routes/                        Dashboard/API routes
|-- database/                      SQLite database helpers
|-- templates/                     Dashboard pages
|-- static/                        CSS and JavaScript
|-- tests/                         Automated tests
-- docs/                          Project and hardware documentation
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

Use hardware.arduino.example.json as the starting point when connecting the Arduino hardware interface.

### 3. Calibrate the measurement

`powershell
python -m vision.calibrate --image reference.jpg --height-mm 50 --top-y 120 --bottom-y 220
`

### 4. ROS 2 backend (Humble)

The ROS 2 workspace is provided in os2_ws/ for the backend node structure. On a ROS 2 Humble system:

`ash
cd ros2_ws
colcon build
source install/setup.bash
`

See [docs/ROS2_BACKEND.md](docs/ROS2_BACKEND.md) for the node/topic/service design.

## Running the dashboard

`powershell
python app.py
`

Open:

`	ext
http://127.0.0.1:5000
`

## Testing

`powershell
python -m unittest discover -s tests -v
`

## Notes

- est.pt should be present in the project root.
- config.json, hardware.json, logs, and the local SQLite database are not pushed to GitHub.
- The Arduino controller is used for the physical conveyor/reject interface; simulation mode is available when hardware is not connected.
- The system should be validated on the actual hardware setup before any real industrial use.
