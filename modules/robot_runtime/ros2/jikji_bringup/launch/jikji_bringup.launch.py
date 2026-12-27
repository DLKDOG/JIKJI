"""Unified ROS 2 Launch file accepting `host:=dgx_spark|jetson_orin` and `mode:=sim|real`."""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, SetEnvironmentVariable
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description() -> LaunchDescription:
    host_arg = DeclareLaunchArgument("host", default_value="dgx_spark")
    mode_arg = DeclareLaunchArgument("mode", default_value="sim")

    return LaunchDescription(
        [
            host_arg,
            mode_arg,
            SetEnvironmentVariable("JIKJI_HOST", LaunchConfiguration("host")),
            SetEnvironmentVariable("JIKJI_MODE", LaunchConfiguration("mode")),
            Node(
                package="jikji_runtime_ros",
                executable="runtime_node",
                name="jikji_runtime_node",
                output="screen",
            ),
        ]
    )
