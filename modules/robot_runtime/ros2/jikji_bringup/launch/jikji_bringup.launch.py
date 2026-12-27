"""Unified ROS 2 Launch file accepting `host:=dgx_spark|jetson_orin` and `mode:=sim|real` (ADR-002 Gate 4-B)."""
import os
from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, SetEnvironmentVariable
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _resolve_project_root() -> str:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "modules" / "common").is_dir():
            return str(parent)
    return os.environ.get("PYTHONPATH", "")


def generate_launch_description() -> LaunchDescription:
    host_arg = DeclareLaunchArgument("host", default_value="dgx_spark")
    mode_arg = DeclareLaunchArgument("mode", default_value="sim")
    proj_root = _resolve_project_root()
    existing_py = os.environ.get("PYTHONPATH", "")
    merged_py = f"{proj_root}:{existing_py}" if existing_py else proj_root

    return LaunchDescription(
        [
            host_arg,
            mode_arg,
            SetEnvironmentVariable("PYTHONPATH", merged_py),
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
