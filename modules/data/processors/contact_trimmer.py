"""50Hz Uncompressed Contact Trajectory Preserver, Dead-Time Trimmer & Physical Resistance Extractor (ADR-003 Tool #4)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence
import numpy as np
import yaml

from modules.common.workcell import TARGET_DEVICE


def compute_motion_active_mask(
    eef_pos_m: np.ndarray,
    gripper_width_mm: np.ndarray,
    ext_force_n: np.ndarray,
    *,
    dt_s: float = 0.02,
    min_vel_mm_s: float = 2.0,
    min_grip_rate_mm_s: float = 0.5,
    min_force_rate_n_s: float = 0.5,
) -> np.ndarray:
    """Identify active motion/contact steps so pre/post hesitation dead-time is cleanly trimmed."""
    pos = np.asarray(eef_pos_m, dtype=np.float64)
    grip = np.asarray(gripper_width_mm, dtype=np.float64)
    force = np.asarray(ext_force_n, dtype=np.float64)
    n = pos.shape[0]
    if n <= 1:
        return np.ones(n, dtype=bool)

    v_mm_s = np.zeros(n, dtype=np.float64)
    v_mm_s[1:] = (np.linalg.norm(np.diff(pos, axis=0), axis=1) * 1000.0) / max(dt_s, 1e-6)

    g_rate = np.zeros(n, dtype=np.float64)
    g_rate[1:] = np.abs(np.diff(grip)) / max(dt_s, 1e-6)

    f_norm = np.linalg.norm(force, axis=1) if force.ndim == 2 else np.abs(force)
    f_rate = np.zeros(n, dtype=np.float64)
    f_rate[1:] = np.abs(np.diff(f_norm)) / max(dt_s, 1e-6)

    return (v_mm_s > min_vel_mm_s) | (g_rate > min_grip_rate_mm_s) | (f_rate > min_force_rate_n_s) | (f_norm >= 1.5)


def extract_micro_approach_keyposes_3mm(
    poses_m_zyz_deg: Sequence[Sequence[float]],
    *,
    min_step_mm: float = 3.0,
    min_rot_deg: float = 2.0,
) -> list[list[float]]:
    """Fine `2~5mm / 2~3deg` keypose extractor for non-contact approach (coarse `2cm RDP` strictly banned)."""
    if not poses_m_zyz_deg:
        return []
    kept: list[list[float]] = [[float(v) for v in poses_m_zyz_deg[0]]]
    for p in poses_m_zyz_deg[1:-1]:
        curr = [float(v) for v in p]
        prev = kept[-1]
        dist_mm = float(np.linalg.norm(np.asarray(curr[:3]) - np.asarray(prev[:3])) * 1000.0)
        rot_deg = float(np.max(np.abs(np.asarray(curr[3:]) - np.asarray(prev[3:]))))
        if dist_mm >= min_step_mm or rot_deg >= min_rot_deg:
            kept.append(curr)
    if len(poses_m_zyz_deg) > 1:
        kept.append([float(v) for v in poses_m_zyz_deg[-1]])
    return kept


def _extract_pos_grip_force_arrays(rows: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    pos_list: list[list[float]] = []
    grip_list: list[float] = []
    force_list: list[list[float]] = []
    for r in rows:
        if "tcp_pose_m_zyz_deg" in r:
            pos_list.append([float(v) for v in r["tcp_pose_m_zyz_deg"][:3]])
        elif "link6_pos_m" in r:
            pos_list.append([float(v) for v in r["link6_pos_m"][:3]])
        elif "tcp_pos_m" in r:
            pos_list.append([float(v) for v in r["tcp_pos_m"][:3]])
        else:
            pos_list.append([0.0, 0.0, 0.0])

        grip_list.append(float(r.get("gripper_width_mm", float(r.get("gripper_ratio", 1.0)) * 109.0)))
        w = r.get("ext_wrench_6d_n_nm") or r.get("wrench_n_nm") or [0.0] * 6
        force_list.append([float(v) for v in w[:3]])

    return (
        np.asarray(pos_list, dtype=np.float64),
        np.asarray(grip_list, dtype=np.float64),
        np.asarray(force_list, dtype=np.float64),
    )


def trim_contact_jsonl_rows(rows: list[dict[str, Any]], *, dt_s: float = 0.02) -> list[dict[str, Any]]:
    """Trim leading and trailing hesitation dead-time while keeping raw 50Hz contiguous contact timing intact!"""
    if len(rows) <= 2:
        return list(rows)
    pos, grip, force = _extract_pos_grip_force_arrays(rows)
    mask = compute_motion_active_mask(pos, grip, force, dt_s=dt_s)
    active_idxs = np.where(mask)[0]
    if active_idxs.size == 0:
        return list(rows)
    i0 = int(active_idxs[0])
    i1 = int(active_idxs[-1])
    sliced = [dict(r) for r in rows[i0 : i1 + 1]]
    t0 = float(sliced[0].get("timestamp_s", sliced[0].get("timestamp_sec", 0.0)))
    for r in sliced:
        t_orig = float(r.get("timestamp_s", r.get("timestamp_sec", t0)))
        r["timestamp_s"] = round(t_orig - t0, 5)
    return sliced


def trim_contact_jsonl_file(raw_jsonl_path: Path, out_jsonl_path: Path | None = None) -> dict[str, Any]:
    """Read a `raw_contact_50hz.jsonl` file, strip pre/post dead-time without time-warping, and write trimmed output."""
    raw_jsonl_path = Path(raw_jsonl_path).resolve()
    rows = [json.loads(line) for line in raw_jsonl_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    trimmed = trim_contact_jsonl_rows(rows)
    dst = Path(out_jsonl_path).resolve() if out_jsonl_path is not None else raw_jsonl_path.with_name("trimmed_contact_50hz.jsonl")
    dst.parent.mkdir(parents=True, exist_ok=True)
    with dst.open("w", encoding="utf-8") as f:
        for r in trimmed:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {
        "raw_samples": len(rows),
        "trimmed_samples": len(trimmed),
        "out_jsonl_path": str(dst),
    }


def extract_physical_resistance_metrics(rows: list[dict[str, Any]]) -> dict[str, float]:
    """Extract peak click/latch force, steady sliding friction, and stroke [mm] from a low-speed 50Hz contact log."""
    if not rows:
        return {"peak_force_n": 0.0, "mean_contact_force_n": 0.0, "stroke_mm": 0.0, "recommended_cutoff_n": 10.0}
    pos, _, force = _extract_pos_grip_force_arrays(rows)
    f_norms = np.linalg.norm(force, axis=1)
    peak_n = float(np.max(f_norms))
    in_contact = f_norms[f_norms >= 1.0]
    mean_n = float(np.mean(in_contact)) if in_contact.size > 0 else float(np.mean(f_norms))
    disp_from_start_mm = np.linalg.norm(pos - pos[0], axis=1) * 1000.0
    stroke_mm = float(np.max(disp_from_start_mm))
    recommended_cutoff_n = max(8.0, round(peak_n * 1.35, 2))
    return {
        "peak_force_n": round(peak_n, 3),
        "mean_contact_force_n": round(mean_n, 3),
        "stroke_mm": round(stroke_mm, 2),
        "recommended_cutoff_n": recommended_cutoff_n,
    }


def export_physical_resistance_yaml(
    logs_by_mechanism: dict[str, Path],
    out_yaml_path: Path,
) -> Path:
    """Summarize multiple mechanism contact trials into a calibrated physical YAML for `workcell_common` & `USD`."""
    mechanisms: dict[str, dict[str, float]] = {}
    for mech_name, fp in logs_by_mechanism.items():
        rows = [json.loads(line) for line in Path(fp).read_text(encoding="utf-8").splitlines() if line.strip()]
        mechanisms[mech_name] = extract_physical_resistance_metrics(rows)

    doc = {
        "schema_version": "1.0",
        "target_device": TARGET_DEVICE,
        "measured_mechanisms": mechanisms,
    }
    out_yaml_path = Path(out_yaml_path)
    out_yaml_path.parent.mkdir(parents=True, exist_ok=True)
    out_yaml_path.write_text(yaml.safe_dump(doc, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return out_yaml_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Trim 50Hz contact JSONL or extract physical resistance metrics.")
    parser.add_argument("--raw-jsonl", type=Path, required=True)
    parser.add_argument("--out-jsonl", type=Path, default=None)
    parser.add_argument("--mechanism-name", type=str, default=None, help="If set, also export physical resistance YAML")
    parser.add_argument("--out-resistance-yaml", type=Path, default=None)
    args = parser.parse_args(argv)

    res = trim_contact_jsonl_file(args.raw_jsonl, args.out_jsonl)
    if args.mechanism_name:
        yaml_dst = args.out_resistance_yaml or args.raw_jsonl.with_name(f"resistance_{args.mechanism_name}.yaml")
        export_physical_resistance_yaml({args.mechanism_name: Path(res["out_jsonl_path"])}, yaml_dst)
        res["resistance_yaml"] = str(yaml_dst)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
