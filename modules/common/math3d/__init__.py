"""3D rigid-body transforms, 6D Ortho-Rotation, SO(3) SLERP, and Anchor seam-delta math."""
from __future__ import annotations

from modules.common.math3d.ortho6d import matrix_to_ortho6d, ortho6d_to_matrix
from modules.common.math3d.pinhole_projection import (
    PinholeIntrinsics,
    compose_camera_optical_se3_in_base,
    deproject_pixel_to_base_m,
    project_base_points_with_zbuffer,
    sample_valid_depth_m,
)
from modules.common.math3d.seam_delta import (
    build_part_se3_from_k3_and_normal,
    compute_seam_delta_6d,
    compute_z_stack_mm,
)
from modules.common.math3d.transforms import (
    matrix_to_quat_wxyz,
    matrix_to_rpy_rad,
    matrix_to_zyz_deg,
    pose_zyz_to_se3,
    quat_slerp_wxyz,
    quat_wxyz_to_matrix,
    rotation_angle_deg_between,
    rotvec_rad_to_matrix,
    rpy_rad_to_matrix,
    se3_interpolate,
    se3_inverse,
    se3_to_pose_zyz,
    zyz_deg_to_matrix,
)

__all__ = [
    "PinholeIntrinsics",
    "build_part_se3_from_k3_and_normal",
    "compose_camera_optical_se3_in_base",
    "compute_seam_delta_6d",
    "compute_z_stack_mm",
    "deproject_pixel_to_base_m",
    "matrix_to_ortho6d",
    "matrix_to_quat_wxyz",
    "matrix_to_rpy_rad",
    "matrix_to_zyz_deg",
    "ortho6d_to_matrix",
    "pose_zyz_to_se3",
    "project_base_points_with_zbuffer",
    "quat_slerp_wxyz",
    "quat_wxyz_to_matrix",
    "rotation_angle_deg_between",
    "rotvec_rad_to_matrix",
    "rpy_rad_to_matrix",
    "sample_valid_depth_m",
    "se3_interpolate",
    "se3_inverse",
    "se3_to_pose_zyz",
    "zyz_deg_to_matrix",
]
