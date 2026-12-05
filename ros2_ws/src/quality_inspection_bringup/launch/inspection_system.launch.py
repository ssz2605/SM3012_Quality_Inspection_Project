from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    # Launch description for the SM3012 quality inspection ROS 2 backend.
    # Node executables are provided by the project backend implementation.
    return LaunchDescription([
        Node(package='quality_inspection_core', executable='camera_node', name='camera_node'),
        Node(package='quality_inspection_core', executable='vision_node', name='vision_node'),
        Node(package='quality_inspection_core', executable='inspection_node', name='inspection_node'),
        Node(package='quality_inspection_core', executable='batch_node', name='batch_node'),
        Node(package='quality_inspection_core', executable='spc_node', name='spc_node'),
        Node(package='quality_inspection_core', executable='hardware_interface_node', name='hardware_interface_node'),
        Node(package='quality_inspection_core', executable='dashboard_bridge_node', name='dashboard_bridge_node'),
    ])
