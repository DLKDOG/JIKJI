"""Continuous 6D Ortho-Rotation representation (Zhou et al., CVPR 2019) for neural policies."""
from __future__ import annotations

import numpy as np


def matrix_to_ortho6d(rot: np.ndarray) -> np.ndarray:
    """Extract first two column vectors concatenated `[c0_x, c0_y, c0_z, c1_x, c1_y, c1_z]` from 3x3 SO(3)."""
    r = np.asarray(rot, dtype=np.float64)
    if r.shape != (3, 3):
        raise ValueError(f"Expected (3, 3) matrix, got {r.shape}")
    return np.concatenate([r[:, 0], r[:, 1]], axis=0)


def ortho6d_to_matrix(ortho6d: np.ndarray) -> np.ndarray:
    """Gram-Schmidt orthonormalization from 6D vector into a valid right-handed 3x3 SO(3) matrix."""
    v = np.asarray(ortho6d, dtype=np.float64).reshape(6)
    a1, a2 = v[:3], v[3:]
    n1 = float(np.linalg.norm(a1))
    if n1 < 1e-12:
        raise ValueError("First 3D vector in ortho6d has zero norm.")
    b1 = a1 / n1
    proj = float(np.dot(b1, a2)) * b1
    u2 = a2 - proj
    n2 = float(np.linalg.norm(u2))
    if n2 < 1e-12:
        raise ValueError("Columns in ortho6d are collinear.")
    b2 = u2 / n2
    b3 = np.cross(b1, b2)
    return np.column_stack([b1, b2, b3])
