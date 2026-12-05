cmake_minimum_required(VERSION 3.8)
project(quality_inspection_interfaces)

find_package(ament_cmake REQUIRED)
find_package(builtin_interfaces REQUIRED)
find_package(std_msgs REQUIRED)
find_package(rosidl_default_generators REQUIRED)

rosidl_generate_interfaces(
  "msg/Measurement.msg"
  "msg/InspectionResult.msg"
  "msg/BatchStatus.msg"
  "msg/SpcPoint.msg"
  "msg/HardwareStatus.msg"
  "srv/SetCalibration.srv"
  "srv/ResetBatch.srv"
  DEPENDENCIES builtin_interfaces std_msgs
)

ament_package()
