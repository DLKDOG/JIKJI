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


def _unfilter_png_scanlines(raw: bytes, height: int, stride_bytes: int, bpp: int) -> bytearray:
    out = bytearray(height * stride_bytes)
    pos = 0
    for y in range(height):
        ftype = raw[pos]
        pos += 1
        row_start = y * stride_bytes
        prev_start = (y - 1) * stride_bytes
        for x in range(stride_bytes):
            val = raw[pos + x]
            left = out[row_start + x - bpp] if x >= bpp else 0
            up = out[prev_start + x] if y > 0 else 0
            up_left = out[prev_start + x - bpp] if (y > 0 and x >= bpp) else 0
            if ftype == 0:
                recon = val
            elif ftype == 1:
                recon = (val + left) & 0xFF
            elif ftype == 2:
                recon = (val + up) & 0xFF
            elif ftype == 3:
                recon = (val + ((left + up) >> 1)) & 0xFF
            elif ftype == 4:
                p = left + up - up_left
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
                pr = left if (pa <= pb and pa <= pc) else (up if pb <= pc else up_left)
                recon = (val + pr) & 0xFF
            else:
                raise ValueError(f"Unsupported PNG filter type: {ftype}")
            out[row_start + x] = recon
        pos += stride_bytes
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
