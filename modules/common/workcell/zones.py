"""5-Zone Spatial Layout (`Zone_C/R/L/H/G`), Front 3-Zone Mutex IDs, and official HP 179 device constants (`ADR-008`)."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

TARGET_DEVICE = "hp_color_laser_mfp_179"
TARGET_DEVICE_DISPLAY_NAME = "HP Color Laser MFP 179 series"
LEGACY_TARGET_DEVICE_ALIASES: tuple[str, ...] = ("color_laser_mfp", "hp_color_laser_mfp_178_179")


class ZoneId(StrEnum):
    ZONE_C = "Zone_C"  # 우측 전방 상향 단상(+10~15cm) HP Color Laser MFP 179 series (90도 +Y 내향)
    ZONE_R = "Zone_R"  # 우측 근접 보조 테이블 후방 경사형(10~15도) A4 빈 박스
    ZONE_L = "Zone_L"  # 좌측 보조 테이블 라이저 단상 외부 디지털 전자저울 (-X 베이스 향 파란색 LCD)
    ZONE_H = "Zone_H"  # 전방 중앙 알루미늄 메인 데크 카세트 +Y 인출 거치 및 +X 작업자 협업 급지 구역
    ZONE_G = "Zone_G"  # 좌측 외곽 상부(1.1~1.4m) 폴 스탠드 RealSense D555 광역 관제


class FrontMutexRegion(StrEnum):
    OUTPUT_BIN = "OUTPUT_BIN"
    FRONT_TONER_BAY = "FRONT_TONER_BAY"
    LOWER_CASSETTE = "LOWER_CASSETTE"


class TonerSlot(StrEnum):
    K = "K"
    C = "C"
    M = "M"
    Y = "Y"


CANONICAL_FULL_TONER_ORDER: tuple[TonerSlot, ...] = (
    TonerSlot.Y,
    TonerSlot.M,
    TonerSlot.C,
    TonerSlot.K,
)


class CoreTaskCode(StrEnum):
    TASK_1_EJECT = "TASK_1_EJECT"
    TASK_2_ADF_COPY = "TASK_2_ADF_COPY"
    TASK_3_TONER_WEIGH = "TASK_3_TONER_WEIGH"
    TASK_4_CASSETTE_COLLAB = "TASK_4_CASSETTE_COLLAB"


@dataclass(frozen=True)
class ZoneBounds:
    zone_id: ZoneId
    x_min_m: float
    x_max_m: float
    y_min_m: float
    y_max_m: float

    def contains_xy(self, x_m: float, y_m: float) -> bool:
        return (self.x_min_m <= x_m <= self.x_max_m) and (self.y_min_m <= y_m <= self.y_max_m)
