"""Doosan E0509 Base Frame ([m], intrinsic ZYZ [deg]) <-> SE(3) / Quaternion / RPY transforms."""
from __future__ import annotations

import math
from typing import Sequence
import numpy as np


def zyz_deg_to_matrix(a_deg: float, b_deg: float, c_deg: float) -> np.ndarray:
    """Convert Doosan intrinsic Z-Y-Z Euler angles [deg] to a 3x3 SO(3) rotation matrix."""
    a, b, c = math.radians(a_deg), math.radians(b_deg), math.radians(c_deg)
    ca, sa = math.cos(a), math.sin(a)
    cb, sb = math.cos(b), math.sin(b)
    cc, sc = math.cos(c), math.sin(c)
    rz1 = np.array([[ca, -sa, 0.0], [sa, ca, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    ry = np.array([[cb, 0.0, sb], [0.0, 1.0, 0.0], [-sb, 0.0, cb]], dtype=np.float64)
    rz2 = np.array([[cc, -sc, 0.0], [sc, cc, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    return rz1 @ ry @ rz2


def matrix_to_zyz_deg(rot: np.ndarray) -> tuple[float, float, float]:
    """Extract Doosan intrinsic Z-Y-Z Euler angles [deg] from a 3x3 rotation matrix."""
    r = np.asarray(rot, dtype=np.float64)
    b = math.acos(float(np.clip(r[2, 2], -1.0, 1.0)))
    if abs(math.sin(b)) > 1e-7:
        a = math.atan2(float(r[1, 2]), float(r[0, 2]))
        c = math.atan2(float(r[2, 1]), float(-r[2, 0]))
    else:
        a = math.atan2(float(r[1, 0]), float(r[0, 0]))
        c = 0.0
    return math.degrees(a), math.degrees(b), math.degrees(c)


def rpy_rad_to_matrix(roll: float, pitch: float, yaw: float) -> np.ndarray:
    """Convert extrinsic XYZ (roll, pitch, yaw) [rad] to a 3x3 rotation matrix."""
    cr, sr = math.cos(roll), math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)
    rx = np.array([[1.0, 0.0, 0.0], [0.0, cr, -sr], [0.0, sr, cr]], dtype=np.float64)
    ry = np.array([[cp, 0.0, sp], [0.0, 1.0, 0.0], [-sp, 0.0, cp]], dtype=np.float64)
    rz = np.array([[cy, -sy, 0.0], [sy, cy, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    return rz @ ry @ rx


def matrix_to_rpy_rad(rot: np.ndarray) -> tuple[float, float, float]:
    """Extract (roll, pitch, yaw) [rad] from a 3x3 rotation matrix."""
    r = np.asarray(rot, dtype=np.float64)
    sy = math.hypot(float(r[0, 0]), float(r[1, 0]))
    if sy > 1e-7:
        roll = math.atan2(float(r[2, 1]), float(r[2, 2]))
        pitch = math.atan2(float(-r[2, 0]), sy)
        yaw = math.atan2(float(r[1, 0]), float(r[0, 0]))
    else:
        roll = math.atan2(float(-r[1, 2]), float(r[1, 1]))
        pitch = math.atan2(float(-r[2, 0]), sy)
        yaw = 0.0
    return roll, pitch, yaw


def quat_wxyz_to_matrix(q: Sequence[float] | np.ndarray) -> np.ndarray:
    """Convert unit quaternion [w, x, y, z] to a 3x3 rotation matrix."""
    arr = np.asarray(q, dtype=np.float64)
    norm = float(np.linalg.norm(arr))
    if norm < 1e-12:
        raise ValueError("Quaternion norm must be non-zero.")
    w, x, y, z = arr / norm
    return np.array(
        [
            [1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - w * z), 2.0 * (x * z + w * y)],
            [2.0 * (x * y + w * z), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - w * x)],
            [2.0 * (x * z - w * y), 2.0 * (y * z + w * x), 1.0 - 2.0 * (x * x + y * y)],
        ],
        dtype=np.float64,
    )


def matrix_to_quat_wxyz(rot: np.ndarray) -> np.ndarray:
    """Convert a 3x3 rotation matrix to normalized quaternion [w, x, y, z] with w >= 0."""
    r = np.asarray(rot, dtype=np.float64)
    tr = float(np.trace(r))
    if tr > 0.0:
        s = math.sqrt(tr + 1.0) * 2.0
        w = 0.25 * s
        x = (r[2, 1] - r[1, 2]) / s
        y = (r[0, 2] - r[2, 0]) / s
        z = (r[1, 0] - r[0, 1]) / s
    elif r[0, 0] > r[1, 1] and r[0, 0] > r[2, 2]:
        s = math.sqrt(1.0 + r[0, 0] - r[1, 1] - r[2, 2]) * 2.0
        w = (r[2, 1] - r[1, 2]) / s
        x = 0.25 * s
        y = (r[0, 1] + r[1, 0]) / s
        z = (r[0, 2] + r[2, 0]) / s
    elif r[1, 1] > r[2, 2]:
        s = math.sqrt(1.0 + r[1, 1] - r[0, 0] - r[2, 2]) * 2.0
        w = (r[0, 2] - r[2, 0]) / s
        x = (r[0, 1] + r[1, 0]) / s
        y = 0.25 * s
        z = (r[1, 2] + r[2, 1]) / s
    else:
        s = math.sqrt(1.0 + r[2, 2] - r[0, 0] - r[1, 1]) * 2.0
        w = (r[1, 0] - r[0, 1]) / s
        x = (r[0, 2] + r[2, 0]) / s
        y = (r[1, 2] + r[2, 1]) / s
        z = 0.25 * s
    q = np.array([w, x, y, z], dtype=np.float64)
    q /= np.linalg.norm(q)
    if q[0] < 0.0:
        q = -q
    return q


def pose_zyz_to_se3(pose_m_zyz_deg: Sequence[float]) -> np.ndarray:
    """Convert `[x, y, z, A, B, C]` ([m], intrinsic ZYZ [deg]) into a 4x4 SE(3) matrix."""
    if len(pose_m_zyz_deg) != 6:
        raise ValueError(f"Expected 6D pose [x, y, z, A, B, C], got len={len(pose_m_zyz_deg)}")
    t = np.eye(4, dtype=np.float64)
    t[:3, :3] = zyz_deg_to_matrix(float(pose_m_zyz_deg[3]), float(pose_m_zyz_deg[4]), float(pose_m_zyz_deg[5]))
    t[:3, 3] = [float(pose_m_zyz_deg[0]), float(pose_m_zyz_deg[1]), float(pose_m_zyz_deg[2])]
    return t


def se3_to_pose_zyz(se3: np.ndarray) -> list[float]:
    """Convert a 4x4 SE(3) matrix into `[x, y, z, A, B, C]` ([m], intrinsic ZYZ [deg])."""
    t = np.asarray(se3, dtype=np.float64)
    a, b, c = matrix_to_zyz_deg(t[:3, :3])
    return [float(t[0, 3]), float(t[1, 3]), float(t[2, 3]), a, b, c]


def se3_inverse(se3: np.ndarray) -> np.ndarray:
    """Exact rigid-body inverse of a 4x4 SE(3) matrix."""
    t = np.asarray(se3, dtype=np.float64)
    r_inv = t[:3, :3].T
    out = np.eye(4, dtype=np.float64)
    out[:3, :3] = r_inv
    out[:3, 3] = -(r_inv @ t[:3, 3])
    return out
