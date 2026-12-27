"""3D rigid-body transforms, 6D Ortho-Rotation, SO(3) SLERP, and Anchor seam-delta math."""
from __future__ import annotations

from modules.common.math3d.ortho6d import matrix_to_ortho6d, ortho6d_to_matrix
from modules.common.math3d.seam_delta import compute_seam_delta_6d, compute_z_stack_mm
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
    "compute_seam_delta_6d",
    "compute_z_stack_mm",
    "matrix_to_ortho6d",
    "matrix_to_quat_wxyz",
    "matrix_to_rpy_rad",
    "matrix_to_zyz_deg",
    "ortho6d_to_matrix",
    "pose_zyz_to_se3",
    "quat_slerp_wxyz",
    "quat_wxyz_to_matrix",
    "rotation_angle_deg_between",
    "rotvec_rad_to_matrix",
    "rpy_rad_to_matrix",
    "se3_interpolate",
    "se3_inverse",
    "se3_to_pose_zyz",
    "zyz_deg_to_matrix",
]
