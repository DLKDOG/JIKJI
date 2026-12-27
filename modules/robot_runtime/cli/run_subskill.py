"""Pinpoint single Contact Mini-Brain (`1-A..4-B`) execution CLI from its Anchor Pose."""
from __future__ import annotations

import argparse
import numpy as np

from modules.common.runtime_env.resolver import load_runtime_config
from modules.robot_runtime.micro_skills.skill_runner import MicroSkillRunner
from modules.robot_runtime.micro_skills.trt_engine_loader import TrtSubSkillLoader
from modules.robot_runtime.safety.force_human_guard import HardwareSafetyWrapper


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run a single JIKJI Contact Mini-Brain standalone.")
    parser.add_argument("--subskill", default="3-D", help="Sub-skill ID (1-A, 1-C, 2-A, 2-C, 3-B, 3-D, 4-B)")
    parser.add_argument("--host", default=None, help="dgx_spark | jetson_orin")
    parser.add_argument("--mode", default=None, help="sim | real")
    args = parser.parse_args(argv)

    ctx = load_runtime_config(host=args.host, mode=args.mode)
    loader = TrtSubSkillLoader(ctx)
    engine = loader.load(args.subskill)
    runner = MicroSkillRunner(HardwareSafetyWrapper())
    dummy_obs = np.zeros(engine.spec.low_dim_obs_size, dtype=np.float32)
    step_out = runner.step_once(
        engine=engine,
        current_pose_zyz=list(ctx.config["home_pose"]),
        low_dim_obs=dummy_obs,
        external_force_n=0.0,
    )
    print(f"[run_subskill] host={ctx.host} mode={ctx.mode} engine={engine.spec.stem_name} -> {step_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
