"""Zone_C Front 3-Region Mutual Exclusion Lock (`OUTPUT_BIN` / `FRONT_TONER_BAY` / `LOWER_CASSETTE`)."""
from __future__ import annotations

from modules.common.workcell.zones import FrontMutexRegion


class FrontZoneMutexError(RuntimeError):
    """Raised when an incompatible Zone_C front sub-region is still physically open/occupied."""


class FrontZoneMutex:
    """Prevents catastrophic front-panel collisions (e.g. descending while 90-deg toner bay cover is open)."""

    def __init__(self) -> None:
        self.active_region: FrontMutexRegion | None = None
        self.owner_task: str | None = None

    @property
    def is_unlocked(self) -> bool:
        return self.active_region is None

    def ensure_compatible_or_acquire(self, region: FrontMutexRegion, owner: str) -> None:
        if self.active_region is None:
            self.active_region = region
            self.owner_task = owner
            return
        if self.active_region != region:
            raise FrontZoneMutexError(
                f"Zone_C Front 3-Zone Mutex conflict: '{self.active_region.value}' is still locked by "
                f"'{self.owner_task}'; cannot enter '{region.value}' before verified restore/close!"
            )

    def release(self, region: FrontMutexRegion, *, physical_restored_verified: bool) -> None:
        if not physical_restored_verified:
            raise FrontZoneMutexError(f"Cannot release '{region.value}' mutex without physical close/dock verification!")
        if self.active_region == region:
            self.active_region = None
            self.owner_task = None
