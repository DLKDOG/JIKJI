"""Mechanical enforcement of JIKJI 7-Module Orthogonal Boundaries, Pure Common Kernel, and Portability Laws."""
from __future__ import annotations

import ast
from pathlib import Path
import re

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODULES_ROOT = PROJECT_ROOT / "modules"

SEVEN_MODULES = (
    "common",
    "data",
    "simulation",
    "training",
    "robot_runtime",
    "vllm_service",
    "control_tower",
)

FORBIDDEN_IN_COMMON = {
    "torch",
    "cv2",
    "isaacsim",
    "isaaclab",
    "omni",
    "pxr",
    "vllm",
    "rclpy",
    "dsr_msgs2",
    "pyrealsense2",
    "dynamixel_sdk",
    "fastapi",
    "ultralytics",
}

FORBIDDEN_IN_VLLM_SERVICE = {
    "rclpy",
    "dsr_msgs2",
    "jikji_interfaces",
    "isaacsim",
    "isaaclab",
}

HARDCODED_HOME_RE = re.compile(r"/home/[A-Za-z0-9_.-]+")
IGNORED_DIR_PARTS = {".venv", "venv", "__pycache__", ".git", ".pytest_cache"}


def _iter_repo_files(root: Path, pattern: str = "*") -> list[Path]:
    return [
        p
        for p in sorted(root.rglob(pattern))
        if p.is_file() and not (set(p.relative_to(PROJECT_ROOT).parts) & IGNORED_DIR_PARTS)
    ]


def _extract_imported_modules(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
    return imports


def test_master_7_modules_and_symlinks_exist() -> None:
    for mod in SEVEN_MODULES:
        assert (MODULES_ROOT / mod).is_dir(), f"Missing top-level module directory: modules/{mod}"

    ros2_gate = PROJECT_ROOT / ".ros2_src"
    expected_pkgs = ("jikji_interfaces", "jikji_runtime_ros", "jikji_bringup", "jikji_control_ros")
    for pkg in expected_pkgs:
        link = ros2_gate / pkg
        assert link.is_symlink(), f"Expected relative symlink in .ros2_src/{pkg}"
        assert (link.resolve() / "package.xml").is_file(), f"Broken symlink target for .ros2_src/{pkg}"

    data_pool = PROJECT_ROOT / "artifacts" / "data_pool"
    assert data_pool.is_symlink(), "artifacts/data_pool must be a symlink to external high-speed dataset root"
    assert (data_pool.resolve() / "01_drive_cache").is_dir()
    assert (data_pool.resolve() / "02_training_ready").is_dir()


def test_no_sibling_imports_across_domain_modules() -> None:
    violations: list[str] = []
    domain_modules = [m for m in SEVEN_MODULES if m != "common"]

    for owner in SEVEN_MODULES:
        owner_dir = MODULES_ROOT / owner
        for py_file in _iter_repo_files(owner_dir, "*.py"):
            for imp in _extract_imported_modules(py_file):
                parts = imp.split(".")
                if parts[0] == "modules" and len(parts) >= 2:
                    target_mod = parts[1]
                    if owner == "common" and target_mod != "common":
                        violations.append(f"{py_file.relative_to(PROJECT_ROOT)} imports domain module '{imp}'")
                    elif owner in domain_modules and target_mod not in ("common", owner):
                        violations.append(
                            f"[Boundary 3 Violation] {py_file.relative_to(PROJECT_ROOT)} (owner={owner}) "
                            f"illegally imports sibling '{imp}'"
                        )
                if owner != "training" and parts[0] == "jikji_isaaclab":
                    violations.append(
                        f"{py_file.relative_to(PROJECT_ROOT)} (owner={owner}) illegally imports training RL pkg '{imp}'"
                    )

    assert not violations, "Illegal cross-module imports detected:\n" + "\n".join(violations)


def test_common_module_stays_pure_lightweight() -> None:
    violations: list[str] = []
    for py_file in _iter_repo_files(MODULES_ROOT / "common", "*.py"):
        for imp in _extract_imported_modules(py_file):
            root_pkg = imp.split(".")[0]
            if root_pkg in FORBIDDEN_IN_COMMON:
                violations.append(f"{py_file.relative_to(PROJECT_ROOT)} imports heavy/framework pkg '{imp}'")
    assert not violations, "modules/common purity violated:\n" + "\n".join(violations)


def test_vllm_service_has_zero_ros2_or_sim_dependency() -> None:
    violations: list[str] = []
    for py_file in _iter_repo_files(MODULES_ROOT / "vllm_service", "*.py"):
        for imp in _extract_imported_modules(py_file):
            root_pkg = imp.split(".")[0]
            if root_pkg in FORBIDDEN_IN_VLLM_SERVICE:
                violations.append(f"{py_file.relative_to(PROJECT_ROOT)} imports forbidden ROS2/Sim pkg '{imp}'")
    assert not violations, "modules/vllm_service ROS2-free law violated:\n" + "\n".join(violations)


def test_no_deprecated_omni_isaac_or_hardcoded_home_paths() -> None:
    deprecated_hits: list[str] = []
    for py_file in _iter_repo_files(MODULES_ROOT, "*.py"):
        for imp in _extract_imported_modules(py_file):
            if imp.startswith("omni.isaac"):
                deprecated_hits.append(f"{py_file.relative_to(PROJECT_ROOT)} imports deprecated '{imp}'")
    assert not deprecated_hits, "Deprecated Isaac Sim <6.2 imports detected:\n" + "\n".join(deprecated_hits)

    scan_dirs = ("modules", "config", "scripts", "deploy", "tools")
    scan_suffixes = {".py", ".yaml", ".yml", ".sh"}
    hardcoded_hits: list[str] = []
    for d in scan_dirs:
        for f in _iter_repo_files(PROJECT_ROOT / d, "*"):
            if f.suffix in scan_suffixes or f.name.startswith("Dockerfile"):
                text = f.read_text(encoding="utf-8")
                for m in HARDCODED_HOME_RE.findall(text):
                    if m != "/home/<username>":
                        hardcoded_hits.append(f"{f.relative_to(PROJECT_ROOT)} contains hardcoded path '{m}'")
    assert not hardcoded_hits, "Hardcoded user home paths detected:\n" + "\n".join(hardcoded_hits)
