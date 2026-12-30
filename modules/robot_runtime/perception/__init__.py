"""Real-time 30Hz perception plugins (`aruco_stub` <-> `trt_student`), Dual-Tier Grounder, and 3D `ANCHOR_RESET` geometry."""
from modules.robot_runtime.perception.dual_tier_grounder import (
    DualTierGroundingOutcome,
    DualTierVisualGrounder,
)

__all__ = [
    "DualTierGroundingOutcome",
    "DualTierVisualGrounder",
]
