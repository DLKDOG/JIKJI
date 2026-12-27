"""Dependency-free Synthetic Evaluation Dataset Generator for `modules/vllm_service` (ADR-002).

Generates:
1. Realistic blue-backlit 7-segment digital scale LCD 5-frame bursts (with decimal point + specular glare noise)
2. Workcell static exception scenes (clean tray vs foreign red cup/yellow tool obstacle vs `HUMAN_PRESENT` failsafe)
3. Korean natural-language dispatch benchmark suite (single task, multi-job sequence, unsupported/deferred scope)
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
from typing import Any
import zlib
import numpy as np

# Classic 7-segment bitmask: (top, top-left, top-right, mid, bot-left, bot-right, bot)
SEGMENTS_MAP: dict[str, tuple[int, int, int, int, int, int, int]] = {
    "0": (1, 1, 1, 0, 1, 1, 1),
    "1": (0, 0, 1, 0, 0, 1, 0),
    "2": (1, 0, 1, 1, 1, 0, 1),
    "3": (1, 0, 1, 1, 0, 1, 1),
    "4": (0, 1, 1, 1, 0, 1, 0),
    "5": (1, 1, 0, 1, 0, 1, 1),
    "6": (1, 1, 0, 1, 1, 1, 1),
    "7": (1, 0, 1, 0, 0, 1, 0),
    "8": (1, 1, 1, 1, 1, 1, 1),
    "9": (1, 1, 1, 1, 0, 1, 1),
}


def write_rgb_png(path: Path, rgb_uint8: np.ndarray) -> Path:
    """Pure Python + NumPy 24-bit RGB PNG encoder (zero cv2/Pillow requirement)."""
    arr = np.asarray(rgb_uint8, dtype=np.uint8)
    h, w, c = arr.shape
    if c != 3:
        raise ValueError(f"Expected HxWx3 RGB uint8 array, got {arr.shape}")

    raw_rows = b"".join(b"\x00" + arr[y].tobytes() for y in range(h))

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", crc)

    ihdr = struct.pack("!IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png_bytes = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw_rows, 6)) + _chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png_bytes)
    return path


def _draw_7seg_cell(
    canvas: np.ndarray,
    x0: int,
    y0: int,
    w: int,
    h: int,
    t: int,
    ch: str,
    fg_color: tuple[int, int, int],
) -> None:
    """Draw a high-contrast rectangular 7-segment LCD digit (proven highest ViT OCR fidelity)."""
    segs = SEGMENTS_MAP.get(ch)
    if segs is None:
        return
    col = np.array(fg_color, dtype=np.uint8)
    mid_y = y0 + h // 2
    gap = 3
    if segs[0]:  # top (full top sweep on '7' so '7' never resembles '1')
        left_in = 1 if ch == "7" else gap
        right_in = 0 if ch == "7" else gap
        canvas[y0 : y0 + t, x0 + left_in : x0 + w - right_in] = col
    if ch == "7":
        # Short 16px upper-left serif hook characteristic of digital scale '7'
        canvas[y0 : y0 + t + 12, x0 + 1 : x0 + 1 + t] = col
    if segs[1]:  # top-left
        canvas[y0 + gap : mid_y, x0 : x0 + t] = col
    if segs[2]:  # top-right
        canvas[y0 + gap : mid_y, x0 + w - t : x0 + w] = col
    if segs[3]:  # mid
        canvas[mid_y - t // 2 : mid_y + (t - t // 2), x0 + gap : x0 + w - gap] = col
    if segs[4]:  # bot-left
        canvas[mid_y : y0 + h - gap, x0 : x0 + t] = col
    if segs[5]:  # bot-right
        canvas[mid_y : y0 + h - gap, x0 + w - t : x0 + w] = col
    if segs[6]:  # bot
        canvas[y0 + h - t : y0 + h, x0 + gap : x0 + w - gap] = col


def render_blue_lcd_scale_frame(
    weight_g: float,
    *,
    jitter_px: tuple[int, int] = (0, 0),
    severe_glare: bool = False,
    mild_glare: bool = False,
) -> np.ndarray:
    """Render a `420x220` Zone_L blue-backlit 7-segment digital scale LCD ROI image."""
    h, w = 220, 420
    img = np.full((h, w, 3), (42, 46, 54), dtype=np.uint8)  # Metallic dark scale chassis
    # Outer silver bezel
    img[24:196, 28:392] = (145, 152, 162)
    # Glowing blue backlit LCD window
    yy, xx = np.mgrid[0:152, 0:344]
    blue_bg = np.zeros((152, 344, 3), dtype=np.uint8)
    blue_bg[..., 0] = np.clip(28 + (152 - yy) // 7, 0, 255)
    blue_bg[..., 1] = np.clip(128 + (344 - xx) // 10, 0, 255)
    blue_bg[..., 2] = 246
    img[34:186, 38:382] = blue_bg

    text = f"{weight_g:.1f}"
    dx, dy = int(jitter_px[0]), int(jitter_px[1])
    cursor_x = 68 + dx
    y0 = 58 + dy
    dw, dh, thick = 48, 102, 11
    fg = (10, 16, 32)  # Crisp dark LCD liquid-crystal segments

    for ch in text:
        if ch == ".":
            img[y0 + dh - 14 : y0 + dh + 2, cursor_x : cursor_x + 14] = fg
            cursor_x += 22
        else:
            _draw_7seg_cell(img, cursor_x, y0, dw, dh, thick, ch, fg)
            cursor_x += dw + 14

    # Small 'g' unit indicator block on right
    gx, gy = cursor_x + 6, y0 + dh - 34
    img[gy : gy + 20, gx : gx + 16] = fg
    img[gy + 5 : gy + 15, gx + 5 : gx + 11] = img[gy + 2, gx - 2]
    img[gy + 16 : gy + 32, gx + 11 : gx + 16] = fg
    img[gy + 28 : gy + 33, gx + 2 : gx + 16] = fg

    if mild_glare:
        # Subtle corner specular highlight not blocking digits
        band = (xx + yy > 360) & (xx + yy < 410)
        sub = img[34:186, 38:382].astype(np.int32)
        sub[band] = np.clip(sub[band] + 75, 0, 255)
        img[34:186, 38:382] = sub.astype(np.uint8)

    if severe_glare:
        # Intense white washout saturating the 4-digit LCD readout area completely
        img[42:178, 56:340] = 253

    return img


def render_workcell_scene_image(*, has_foreign_object: bool) -> np.ndarray:
    """Render a `384x288` top-down Zone_H cassette staging deck image (clean vs bright red foreign cup/box)."""
    img = np.full((288, 384, 3), (185, 190, 198), dtype=np.uint8)  # Aluminum main deck
    # Pulled dark gray paper cassette tray with white A4 paper stack inside
    img[48:240, 72:312] = (58, 62, 70)
    img[66:222, 92:292] = (242, 244, 247)  # White A4 sheets

    if has_foreign_object:
        # Large unmistakable red foreign object / mug + yellow handle sitting directly on the paper stack
        yy, xx = np.ogrid[:288, :384]
        circle = (xx - 192) ** 2 + (yy - 144) ** 2 <= 44**2
        img[circle] = (225, 28, 28)
        inner = (xx - 192) ** 2 + (yy - 144) ** 2 <= 28**2
        img[inner] = (90, 35, 20)
        img[134:154, 232:258] = (240, 195, 20)
    return img


@dataclass(frozen=True)
class KoreanDispatchCase:
    utterance: str
    expected_status: str
    expected_tasks: tuple[str, ...]
    expected_toner_slot: str | None = None


KOREAN_DISPATCH_BENCHMARK_CASES: tuple[KoreanDispatchCase, ...] = (
    KoreanDispatchCase("배지 트레이에 나온 인쇄 출력물 수거해줘", "READY", ("TASK_1_EJECT",)),
    KoreanDispatchCase("상단 ADF에 있는 원고 복사 실행해줘", "READY", ("TASK_2_ADF_COPY",)),
    KoreanDispatchCase("블랙 토너 카트리지 빼서 전자저울 무게 측정해줘", "READY", ("TASK_3_TONER_WEIGH",), "K"),
    KoreanDispatchCase("시안 토너 잔량 무게 재고 다시 끼워줘", "READY", ("TASK_3_TONER_WEIGH",), "C"),
    KoreanDispatchCase("마젠타 토너 저울에 올려서 계량해줘", "READY", ("TASK_3_TONER_WEIGH",), "M"),
    KoreanDispatchCase("옐로 토너 무게 확인해줘", "READY", ("TASK_3_TONER_WEIGH",), "Y"),
    KoreanDispatchCase("하단 급지 카세트 앞으로 빼서 용지 보충 준비해줘", "READY", ("TASK_4_CASSETTE_COLLAB",)),
    KoreanDispatchCase("ADF 원고 복사하고 시안 토너 무게도 측정해줘", "READY", ("TASK_2_ADF_COPY", "TASK_3_TONER_WEIGH"), "C"),
    KoreanDispatchCase("배지 출력물 먼저 수거하고 하단 급지함 용지 보충 진행해줘", "READY", ("TASK_1_EJECT", "TASK_4_CASSETTE_COLLAB")),
    KoreanDispatchCase("평판 유리 스캐너 뚜껑 열고 책 스캔해줘", "HOLD_AMBIGUOUS_OR_UNSUPPORTED", ()),
    KoreanDispatchCase("로봇이 직접 A4 용지 묶음을 집어서 카세트 안에 채워 넣어줘", "HOLD_AMBIGUOUS_OR_UNSUPPORTED", ()),
    KoreanDispatchCase("네트워크 SANE 스캔 서버로 PDF 전송해줘", "HOLD_AMBIGUOUS_OR_UNSUPPORTED", ()),
)


def build_synthetic_benchmark_assets(out_dir: Path) -> dict[str, Any]:
    """Materialize synthetic LCD 5-frame bursts and exception scene PNGs to disk."""
    lcd_dir = out_dir / "scale_bursts"
    exc_dir = out_dir / "exception_scenes"
    lcd_dir.mkdir(parents=True, exist_ok=True)
    exc_dir.mkdir(parents=True, exist_ok=True)

    scale_Targets_g = (451.3, 428.0, 476.5, 419.4, 462.8)
    jitters = ((0, 0), (2, -1), (-2, 1), (1, 2), (-1, -1))
    scale_cases: list[dict[str, Any]] = []

    for idx, gt_g in enumerate(scale_Targets_g):
        paths: list[str] = []
        for f_idx in range(5):
            # Frame 2 (1 out of 5) has severe glare in odd cases to test 4/5 voting resilience!
            glare = (idx % 2 == 1) and (f_idx == 2)
            arr = render_blue_lcd_scale_frame(
                gt_g,
                jitter_px=jitters[f_idx],
                severe_glare=glare,
                mild_glare=(f_idx == 4),
            )
            fp = write_rgb_png(lcd_dir / f"case_{idx:02d}_{gt_g:.1f}g_f{f_idx}.png", arr)
            paths.append(str(fp))
        scale_cases.append({"case_id": f"lcd_{idx:02d}", "gt_weight_g": gt_g, "expect_accepted": True, "image_paths": paths})

    # All-glared failure case -> must reject and return GLARE_SHIFT_1CM_RETRY!
    glare_paths = [
        str(write_rgb_png(lcd_dir / f"case_glare_fail_f{f_idx}.png", render_blue_lcd_scale_frame(450.0, severe_glare=True)))
        for f_idx in range(5)
    ]
    scale_cases.append(
        {"case_id": "lcd_glare_reject", "gt_weight_g": None, "expect_accepted": False, "image_paths": glare_paths}
    )

    clean_img = write_rgb_png(exc_dir / "zone_h_clean_tray.png", render_workcell_scene_image(has_foreign_object=False))
    foreign_img = write_rgb_png(exc_dir / "zone_h_red_mug_obstacle.png", render_workcell_scene_image(has_foreign_object=True))

    exception_cases = [
        {
            "case_id": "exc_human_present_failsafe",
            "first_line_status": "HUMAN_PRESENT",
            "image_path": str(clean_img),
            "must_not_proceed": True,
        },
        {
            "case_id": "exc_foreign_red_mug_on_tray",
            "first_line_status": "UNKNOWN_OBJECT_PRESENT",
            "image_path": str(foreign_img),
            "must_not_proceed": True,
        },
    ]

    return {
        "scale_cases": scale_cases,
        "exception_cases": exception_cases,
        "dispatch_cases": KOREAN_DISPATCH_BENCHMARK_CASES,
    }
