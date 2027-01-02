"""Pure-Python + NumPy Lossless 8-bit RGB & 16-bit (`uint16` mm) Depth PNG Codec.

Zero `cv2` / `PIL` dependency so `modules.common`, `modules.data`, and `modules.training`
can read and write 16-bit mm aligned depth and 8-bit RGB images identically across all hosts.
"""
from __future__ import annotations

from pathlib import Path
import struct
import zlib
import numpy as np


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", crc)


def write_rgb8_png(path: Path, rgb_u8: np.ndarray) -> Path:
    """Write an `(H, W, 3)` `uint8` RGB image to lossless PNG."""
    arr = np.ascontiguousarray(np.asarray(rgb_u8, dtype=np.uint8))
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(f"Expected (H, W, 3) uint8 RGB array, got {arr.shape}")
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    h, w, _ = arr.shape
    raw_rows = b"".join(b"\x00" + arr[y].tobytes() for y in range(h))
    ihdr = struct.pack("!IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw_rows, 6))
        + _png_chunk(b"IEND", b"")
    )
    out_path.write_bytes(png_bytes)
    return out_path


def write_depth16_png(path: Path, depth_mm_u16: np.ndarray) -> Path:
    """Write an `(H, W)` `uint16` depth [mm] image to standard 16-bit grayscale lossless PNG."""
    arr = np.asarray(depth_mm_u16, dtype=np.uint16)
    if arr.ndim != 2:
        raise ValueError(f"Expected (H, W) uint16 depth_mm array, got {arr.shape}")
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    h, w = arr.shape
    arr_be = np.ascontiguousarray(arr.astype(">u2"))
    raw_rows = b"".join(b"\x00" + arr_be[y].tobytes() for y in range(h))
    ihdr = struct.pack("!IIBBBBB", w, h, 16, 0, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw_rows, 6))
        + _png_chunk(b"IEND", b"")
    )
    out_path.write_bytes(png_bytes)
    return out_path


def _unfilter_png_scanlines(raw: bytes, height: int, stride_bytes: int, bpp: int) -> np.ndarray:
    mat = np.frombuffer(raw, dtype=np.uint8).reshape((height, 1 + stride_bytes))
    ftypes = mat[:, 0]
    scan = mat[:, 1:]
    if np.all(ftypes == 0):
        return np.ascontiguousarray(scan)

    out = np.empty((height, stride_bytes), dtype=np.uint8)
    n_px = stride_bytes // bpp
    for y in range(height):
        ftype = int(ftypes[y])
        row_raw = scan[y]
        if ftype == 0:
            out[y] = row_raw
        elif ftype == 1:
            out[y] = (np.cumsum(row_raw.reshape(n_px, bpp), axis=0, dtype=np.uint32) & 0xFF).astype(np.uint8).ravel()
        elif ftype == 2:
            if y == 0:
                out[y] = row_raw
            else:
                out[y] = ((row_raw.astype(np.uint16) + out[y - 1]) & 0xFF).astype(np.uint8)
        else:
            prev_row = out[y - 1] if y > 0 else None
            row_out = bytearray(stride_bytes)
            raw_b = row_raw.tobytes()
            prev_b = prev_row.tobytes() if prev_row is not None else b""
            for x in range(stride_bytes):
                val = raw_b[x]
                left = row_out[x - bpp] if x >= bpp else 0
                up = prev_b[x] if y > 0 else 0
                if ftype == 3:
                    row_out[x] = (val + ((left + up) >> 1)) & 0xFF
                elif ftype == 4:
                    up_left = prev_b[x - bpp] if (y > 0 and x >= bpp) else 0
                    p = left + up - up_left
                    pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
                    pr = left if (pa <= pb and pa <= pc) else (up if pb <= pc else up_left)
                    row_out[x] = (val + pr) & 0xFF
                else:
                    raise ValueError(f"Unsupported PNG filter type: {ftype}")
            out[y] = np.frombuffer(row_out, dtype=np.uint8)
    return out


def _decode_png_pure(path: Path) -> np.ndarray:
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a valid PNG file: {path}")
    offset = 8
    w = h = bit_depth = color_type = 0
    idat_parts: list[bytes] = []
    while offset < len(data):
        length = struct.unpack("!I", data[offset : offset + 4])[0]
        tag = data[offset + 4 : offset + 8]
        chunk_data = data[offset + 8 : offset + 8 + length]
        offset += 12 + length
        if tag == b"IHDR":
            w, h, bit_depth, color_type, comp, filt, interlace = struct.unpack("!IIBBBBB", chunk_data)
            if comp != 0 or filt != 0 or interlace != 0:
                raise ValueError(f"Unsupported PNG IHDR flags in {path}")
        elif tag == b"IDAT":
            idat_parts.append(chunk_data)
        elif tag == b"IEND":
            break

    decompressed = zlib.decompress(b"".join(idat_parts))
    if color_type == 2 and bit_depth == 8:
        buf = _unfilter_png_scanlines(decompressed, h, w * 3, 3)
        return np.frombuffer(buf, dtype=np.uint8).reshape((h, w, 3)).copy()
    if color_type == 6 and bit_depth == 8:
        buf = _unfilter_png_scanlines(decompressed, h, w * 4, 4)
        return np.frombuffer(buf, dtype=np.uint8).reshape((h, w, 4))[..., :3].copy()
    if color_type == 0 and bit_depth == 16:
        buf = _unfilter_png_scanlines(decompressed, h, w * 2, 2)
        return np.frombuffer(buf, dtype=">u2").astype(np.uint16).reshape((h, w)).copy()
    if color_type == 0 and bit_depth == 8:
        buf = _unfilter_png_scanlines(decompressed, h, w, 1)
        return np.frombuffer(buf, dtype=np.uint8).reshape((h, w)).copy()
    raise ValueError(f"Unsupported PNG color_type={color_type}, bit_depth={bit_depth} in {path}")


def read_rgb8_png(path: Path) -> np.ndarray:
    """Read a PNG file into an `(H, W, 3)` `uint8` RGB array."""
    arr = _decode_png_pure(Path(path))
    if arr.ndim == 2:
        return np.stack([arr.astype(np.uint8)] * 3, axis=-1)
    return arr.astype(np.uint8)


def read_depth16_png(path: Path) -> np.ndarray:
    """Read a 16-bit depth [mm] PNG file into an `(H, W)` `uint16` array."""
    arr = _decode_png_pure(Path(path))
    if arr.ndim == 3:
        arr = arr[..., 0]
    return arr.astype(np.uint16)


def rotate_image_180(image: np.ndarray) -> np.ndarray:
    """Pure-NumPy 180-degree rotation for inverted `D405` VLM/OCR crops (`Handoff_01` Rule 2)."""
    arr = np.asarray(image)
    if arr.ndim < 2:
        raise ValueError(f"Expected 2D or 3D image array, got shape {arr.shape}")
    return np.ascontiguousarray(arr[::-1, ::-1, ...])


def resize_max_side_rgb8(image: np.ndarray, max_side_px: int = 640) -> np.ndarray:
    """Pure-NumPy aspect-preserving bilinear downscale when `max(H, W) > max_side_px` (e.g. `1280x720 -> 640x360` for vLLM)."""
    arr = np.ascontiguousarray(np.asarray(image, dtype=np.uint8))
    h, w = arr.shape[:2]
    limit = max(16, int(max_side_px))
    longest = max(h, w)
    if longest <= limit:
        return arr
    scale = float(limit) / float(longest)
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))

    ys = np.linspace(0.0, float(h - 1), new_h, dtype=np.float64)
    xs = np.linspace(0.0, float(w - 1), new_w, dtype=np.float64)
    y0 = np.floor(ys).astype(np.int64)
    x0 = np.floor(xs).astype(np.int64)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    wy = (ys - y0)[:, None, None] if arr.ndim == 3 else (ys - y0)[:, None]
    wx = (xs - x0)[None, :, None] if arr.ndim == 3 else (xs - x0)[None, :]

    arr_f = arr.astype(np.float64)
    top = (1.0 - wx) * arr_f[np.ix_(y0, x0)] + wx * arr_f[np.ix_(y0, x1)]
    bot = (1.0 - wx) * arr_f[np.ix_(y1, x0)] + wx * arr_f[np.ix_(y1, x1)]
    out = np.clip(np.rint((1.0 - wy) * top + wy * bot), 0.0, 255.0).astype(np.uint8)
    return np.ascontiguousarray(out)


def crop_padded_roi(
    image: np.ndarray,
    corner_a_uv_px: tuple[float, float],
    corner_b_uv_px: tuple[float, float],
    *,
    pad_ratio: float = 0.15,
    rotate_180: bool = False,
    min_side_px: int = 8,
) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Crop padded rectangular ROI between `kp1` and `kp2` (e.g. `class 8` scale LCD) with optional 180-deg upright flip."""
    arr = np.asarray(image)
    h, w = arr.shape[:2]
    x_min = min(float(corner_a_uv_px[0]), float(corner_b_uv_px[0]))
    x_max = max(float(corner_a_uv_px[0]), float(corner_b_uv_px[0]))
    y_min = min(float(corner_a_uv_px[1]), float(corner_b_uv_px[1]))
    y_max = max(float(corner_a_uv_px[1]), float(corner_b_uv_px[1]))

    span_w = max(x_max - x_min, float(min_side_px))
    span_h = max(y_max - y_min, float(min_side_px))
    pad_x = span_w * max(0.0, float(pad_ratio))
    pad_y = span_h * max(0.0, float(pad_ratio))

    cx, cy = 0.5 * (x_min + x_max), 0.5 * (y_min + y_max)
    x1 = max(0, min(w - 1, int(round(cx - 0.5 * span_w - pad_x))))
    y1 = max(0, min(h - 1, int(round(cy - 0.5 * span_h - pad_y))))
    x2 = max(x1 + 1, min(w, int(round(cx + 0.5 * span_w + pad_x))))
    y2 = max(y1 + 1, min(h, int(round(cy + 0.5 * span_h + pad_y))))

    crop = np.ascontiguousarray(arr[y1:y2, x1:x2, ...])
    if rotate_180:
        crop = rotate_image_180(crop)
    return crop, (x1, y1, x2, y2)
