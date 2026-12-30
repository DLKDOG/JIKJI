"""3D Back-Projection, Level 3 Guarded Grounding, `ANCHOR_RESET` `seam_delta_6d`, White Paper Plane Ray-Cast & Voxel Occupancy."""
from modules.robot_runtime.perception.geometry_3d.seam_reset_3d import (
    AnchorResetResult,
    Guarded3DGroundingResult,
    backproject_pixel_to_camera_m,
    classify_zone_occupancy,
    execute_anchor_seam_reset,
    interpolate_white_paper_center_m,
    project_grounded_2d_to_3d_guarded,
    sample_foreground_quantile_depth_m,
)

__all__ = [
    "AnchorResetResult",
    "Guarded3DGroundingResult",
    "backproject_pixel_to_camera_m",
    "classify_zone_occupancy",
    "execute_anchor_seam_reset",
    "interpolate_white_paper_center_m",
    "project_grounded_2d_to_3d_guarded",
    "sample_foreground_quantile_depth_m",
]
