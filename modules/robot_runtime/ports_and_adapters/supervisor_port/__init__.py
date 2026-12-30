"""3-Mode Swappable Supervisor Port (`standalone_cli` | `direct_vllm` | `control_tower_ros`)."""
from typing import Any

from modules.robot_runtime.ports_and_adapters.supervisor_port.base_port import SupervisorPort
from modules.robot_runtime.ports_and_adapters.supervisor_port.control_tower_ros import ControlTowerRosPort
from modules.robot_runtime.ports_and_adapters.supervisor_port.direct_vllm import DirectVllmHttpPort
from modules.robot_runtime.ports_and_adapters.supervisor_port.standalone_cli import StandaloneCliPort


def create_supervisor_port(
    port_mode: str,
    vllm_url: str = "http://127.0.0.1:8000",
    *,
    ros_node: Any = None,
    callback_group: Any = None,
) -> SupervisorPort:
    key = port_mode.strip().lower()
    if key in ("standalone", "standalone_cli"):
        return StandaloneCliPort()
    if key == "direct_vllm":
        return DirectVllmHttpPort(vllm_url=vllm_url)
    if key in ("control_tower", "control_tower_ros"):
        return ControlTowerRosPort(ros_node=ros_node, callback_group=callback_group)
    raise ValueError(f"Unknown supervisor port mode '{port_mode}'")


__all__ = [
    "ControlTowerRosPort",
    "DirectVllmHttpPort",
    "StandaloneCliPort",
    "SupervisorPort",
    "create_supervisor_port",
]
