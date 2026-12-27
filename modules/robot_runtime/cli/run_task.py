"""Standalone single Core Task (`TASK_1_EJECT..TASK_4_CASSETTE_COLLAB`) & `REF_ARUCO_BASE` audit CLI."""
from __future__ import annotations

import argparse

from modules.common.runtime_env.resolver import load_runtime_config
from modules.common.workcell.zones import CoreTaskCode
from modules.robot_runtime.fsm_verifiers.front_zone_mutex import FrontZoneMutex
from modules.robot_runtime.fsm_verifiers.task_fsm import TASK_SUBSKILL_CHAINS
from modules.robot_runtime.macro_motions.macro_executor import MacroMotionExecutor
from modules.robot_runtime.ports_and_adapters.supervisor_port import create_supervisor_port
from modules.robot_runtime.safety.force_human_guard import HardwareSafetyWrapper


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a JIKJI Core Task standalone.")
    parser.add_argument("--task", default="TASK_3_TONER_WEIGH", choices=[t.value for t in CoreTaskCode])
    parser.add_argument("--host", default=None)
    parser.add_argument("--mode", default=None)
    parser.add_argument("--supervisor", default="standalone_cli", help="standalone_cli | direct_vllm | control_tower_ros")
    args = parser.parse_args(argv)

    ctx = load_runtime_config(host=args.host, mode=args.mode)
    sup_port = create_supervisor_port(args.supervisor, vllm_url=ctx.vllm_url)
    safety = HardwareSafetyWrapper()
    mutex = FrontZoneMutex()
    macro = MacroMotionExecutor(safety, mutex)
    ref_check = macro.move_to_anchor("REF_ARUCO_BASE", list(ctx.config["home_pose"]), task_owner=args.task)
    chain = TASK_SUBSKILL_CHAINS[CoreTaskCode(args.task)]
    print(
        f"[run_task] host={ctx.host} mode={ctx.mode} supervisor={sup_port.port_name} "
        f"ref_audit={ref_check['pose_id']} task={args.task} subskills={chain}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
