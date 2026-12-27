"""Compact 2-Layer MLP (`256-128`) PPO Configuration (<0.5ms FP16 TensorRT inference)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RslRlPpoAgentCfg:
    seed: int = 42
    actor_hidden_dims: tuple[int, int] = (256, 128)
    critic_hidden_dims: tuple[int, int] = (256, 128)
    activation: str = "elu"
    learning_rate: float = 3.0e-4
    num_steps_per_env: int = 24
    max_iterations: int = 400
    clip_param: float = 0.2
    entropy_coef: float = 0.005
