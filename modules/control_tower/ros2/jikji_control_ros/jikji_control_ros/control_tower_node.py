"""Tier-1 ROS 2 Node exposing `/jikji/tier1/dispatch_task`, `/jikji/tier1/exception_advisory`, and `/jikji/mission_control/operator_confirm`."""
from __future__ import annotations

from modules.common.runtime_env.resolver import load_runtime_config

DISPATCH_ACTION_TOPIC = "/jikji/tier1/dispatch_task"
EXCEPTION_ADVISORY_SRV = "/jikji/tier1/exception_advisory"
OPERATOR_CONFIRM_SRV = "/jikji/mission_control/operator_confirm"
STATUS_STREAM_TOPIC = "/jikji/mission_control/status_stream"


def main(args: list[str] | None = None) -> None:
    import rclpy
    from rclpy.node import Node

    ctx = load_runtime_config()
    rclpy.init(args=args)
    node = Node("jikji_control_tower_node")
    node.get_logger().info(
        f"JIKJI Control Tower ROS 2 bridge active (host={ctx.host}, vllm={ctx.vllm_url}, confirm={OPERATOR_CONFIRM_SRV})"
    )
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
