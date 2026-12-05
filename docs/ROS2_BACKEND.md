# ROS 2 Backend

This project uses ROS 2 Humble as the backend communication layer for the automated quality inspection and batch monitoring system. ROS 2 separates the system into small nodes so vision, inspection logic, SPC, storage, dashboard updates, and hardware control can work independently.

## Why ROS 2 is used

- Keeps vision, decision, SPC, and hardware control as separate nodes.
- Uses publish/subscribe topics for continuous data such as measurements and inspection results.
- Uses services for operator actions such as start, stop, calibration, and reset.
- Makes it easier to connect the dashboard and hardware interface without tightly coupling everything in one script.
- Fits the cyber-physical nature of the project: sensing, decision making, actuation, and monitoring.

## Planned node structure

| Node | Responsibility |
|---|---|
| camera_node | Publishes camera frames or image messages |
| ision_node | Detects/tracks the product and publishes measured height |
| inspection_node | Applies tolerance rules and publishes PASS/REJECT/INVALID |
| atch_node | Updates batch counts and stores inspection records |
| spc_node | Computes X-bar and R values from valid subgroup measurements |
| hardware_interface_node | Sends conveyor/reject commands to Arduino/controller and reads sensor states |
| dashboard_bridge_node | Exposes status/results to the FORCE dashboard |

## Topics

| Topic | Message | Purpose |
|---|---|---|
| /camera/image_raw | sensor_msgs/Image | Raw camera feed |
| /inspection/measurement | quality_inspection_interfaces/Measurement | Height and tracking measurement |
| /inspection/result | quality_inspection_interfaces/InspectionResult | PASS/REJECT/INVALID decision |
| /batch/status | quality_inspection_interfaces/BatchStatus | Batch totals and yield |
| /spc/update | quality_inspection_interfaces/SpcPoint | X-bar/R chart point |
| /hardware/status | quality_inspection_interfaces/HardwareStatus | Conveyor/sensor/controller status |

## Services

| Service | Purpose |
|---|---|
| /inspection/start | Start inspection |
| /inspection/stop | Stop inspection |
| /inspection/set_calibration | Update calibration/target/tolerance |
| /hardware/reset_reject_queue | Clear reject queue |
| /batch/reset | Start a new batch |

## Hardware interface

The physical reject mechanism is controlled through the hardware interface node. Arduino is used as the controller option in this repository for driving the conveyor and reject servo and reading entry/reject sensors. The ROS 2 side should publish commands and receive sensor/status feedback, while the Arduino handles low-level actuator timing.

## Workspace

The ROS 2 package layout is kept under os2_ws/src/:

- quality_inspection_interfaces: custom message/service definitions.
- quality_inspection_bringup: launch and configuration files for bringing up the backend nodes.

This folder documents the ROS 2 backend structure expected by the project report and dashboard.
