"""Re-exports lossless 8-bit RGB & 16-bit Depth PNG helpers from `modules.common.io_png`."""
from __future__ import annotations

from modules.common.io_png import read_depth16_png, read_rgb8_png, write_depth16_png, write_rgb8_png

__all__ = ["read_depth16_png", "read_rgb8_png", "write_depth16_png", "write_rgb8_png"]
