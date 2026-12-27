"""Tier-2 ROS 2 Runtime Node wrapping `modules.robot_runtime` without duplicating domain logic."""
from __future__ import annotations

from modules.common.runtime_env.resolver import load_runtime_config


def main(args: list[str] | None = None) -> None:
    import rclpy
    from rclpy.node import Node

    ctx = load_runtime_config()
    rclpy.init(args=args)
    node = Node("jikji_runtime_node")
    node.get_logger().info(f"JIKJI Runtime ROS 2 node active (host={ctx.host}, mode={ctx.mode})")
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
