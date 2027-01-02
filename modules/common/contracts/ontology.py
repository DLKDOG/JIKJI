"""Constitutional Canonical Ontology SSOT Loader & Validators (`C02 v1` / `ADR-008`).

Pure Python + `PyYAML` kernel inside `modules/common/` shared across all 7 orthogonal modules
(`common`, `data`, `simulation`, `training`, `robot_runtime`, `vllm_service`, `control_tower`).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any
import yaml

from modules.common.runtime_env.resolver import CONFIG_DIR

ONTOLOGY_YAML_PATH: Path = CONFIG_DIR / "workcell_ontology.yaml"


@dataclass(frozen=True)
class K3ConstitutionSpec:
    """Constitutional `K=3` Part-Intrinsic Geometric Invariants (`ADR-009` / `C02 Section 6`)."""

    kpt_shape: tuple[int, int] = (3, 3)
    fliplr: float = 0.0
    flipud: float = 0.0
    flip_idx: tuple[int, ...] = ()
    coord_space: str = "raw_unrotated_1280x720"
    handedness_rule: str = "physical_part_frontal_left_kp1_right_kp2"
    motion_decoupling_rule: str = "part_intrinsic_frame_pre_contact_latch_only"
    allowed_geometry_modes: tuple[str, ...] = ("origin_and_lr_axis", "platter_and_lcd_roi")


@dataclass(frozen=True)
class CanonicalPartSpec:
    class_id: int
    canonical_id: str
    k3_geometry_mode: str
    affordance_type: str
    subskill_ids: tuple[str, ...]
    toner_slot: str | None
    manual_name_en: str
    manual_name_ko: str
    kp0: str
    kp1: str
    kp2: str
    nominal_bbox_1000: tuple[int, int, int, int]
    nominal_point_1000: tuple[int, int]
    visual_grounding_cue_en: str
    synonyms_ko: tuple[str, ...]


@dataclass(frozen=True)
class ForbiddenOrDeferredRule:
    rule_id: str
    category: str  # "FORBIDDEN" | "DEFERRED_TBD"
    note: str
    trigger_keywords: tuple[str, ...]


@dataclass(frozen=True)
class WorkcellOntology:
    contract_id: str
    canonical_device_id: str
    device_display_name: str
    legacy_device_aliases: tuple[str, ...]
    canonical_full_toner_order: tuple[str, ...]
    unspec_confirm_timeout_sec: float
    explicit_all_toner_keywords_ko: tuple[str, ...]
    slot_synonyms: dict[str, tuple[str, ...]]
    task_intent_synonyms: dict[str, tuple[str, ...]]
    parts_by_class_id: dict[int, CanonicalPartSpec]
    parts_by_id: dict[str, CanonicalPartSpec]
    canonical_states: dict[str, tuple[str, ...]]
    forbidden_rules: tuple[ForbiddenOrDeferredRule, ...]
    deferred_rules: tuple[ForbiddenOrDeferredRule, ...]
    manual_led_lcd_digest: tuple[str, ...]
    k3_constitution: K3ConstitutionSpec = K3ConstitutionSpec()

    @property
    def canonical_target_ids(self) -> tuple[str, ...]:
        return tuple(self.parts_by_class_id[cid].canonical_id for cid in sorted(self.parts_by_class_id))

    @property
    def yolo_class_map(self) -> dict[int, str]:
        return {cid: self.parts_by_class_id[cid].canonical_id for cid in sorted(self.parts_by_class_id)}

    def is_accepted_device_id(self, device_id: str) -> bool:
        val = (device_id or "").strip()
        return val == self.canonical_device_id or val in self.legacy_device_aliases

    def match_forbidden_or_deferred(self, utterance: str) -> ForbiddenOrDeferredRule | None:
        text = (utterance or "").strip()
        upper = text.upper()
        for rule in (*self.forbidden_rules, *self.deferred_rules):
            for kw in rule.trigger_keywords:
                if kw in text or kw.upper() in upper:
                    return rule
        return None

    def resolve_subskill_part(self, subskill_id: str, toner_slot: str | None = None) -> CanonicalPartSpec:
        slot_norm = (toner_slot or "K").strip().upper()
        if subskill_id in ("3-B", "3-B1", "3-B2"):
            return self.parts_by_id[f"toner_cartridge_{slot_norm}"]
        if subskill_id in ("3-D", "3-D1", "3-D2"):
            return self.parts_by_id[f"toner_slot_{slot_norm}"]
        for part in self.parts_by_class_id.values():
            if subskill_id in part.subskill_ids:
                return part
        return self.parts_by_id["toner_slot_K"]


@lru_cache(maxsize=2)
def load_workcell_ontology(ontology_path: Path | None = None) -> WorkcellOntology:
    path = Path(ontology_path) if ontology_path is not None else ONTOLOGY_YAML_PATH
    raw: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))

    td = raw["target_device"]
    tw = raw["toner_weighing_policy"]

    k3_raw = raw.get("k3_constitution") or {}
    kpt_raw = k3_raw.get("kpt_shape", [3, 3])
    k3_const = K3ConstitutionSpec(
        kpt_shape=(int(kpt_raw[0]), int(kpt_raw[1])),
        fliplr=float(k3_raw.get("fliplr", 0.0)),
        flipud=float(k3_raw.get("flipud", 0.0)),
        flip_idx=tuple(int(i) for i in k3_raw.get("flip_idx", [])),
        coord_space=str(k3_raw.get("coord_space", "raw_unrotated_1280x720")),
        handedness_rule=str(k3_raw.get("handedness_rule", "physical_part_frontal_left_kp1_right_kp2")),
        motion_decoupling_rule=str(
            k3_raw.get("motion_decoupling_rule", "part_intrinsic_frame_pre_contact_latch_only")
        ),
        allowed_geometry_modes=tuple(
            str(m) for m in k3_raw.get("allowed_geometry_modes", ("origin_and_lr_axis", "platter_and_lcd_roi"))
        ),
    )

    parts_by_cid: dict[int, CanonicalPartSpec] = {}
    parts_by_name: dict[str, CanonicalPartSpec] = {}
    for item in raw["canonical_parts"]:
        b = item["nominal_bbox_1000"]
        p = item["nominal_point_1000"]
        gmode = str(item.get("k3_geometry_mode", "origin_and_lr_axis"))
        if gmode not in k3_const.allowed_geometry_modes:
            raise ValueError(f"Invalid k3_geometry_mode={gmode!r} for {item['canonical_id']}")
        spec = CanonicalPartSpec(
            class_id=int(item["class_id"]),
            canonical_id=str(item["canonical_id"]),
            k3_geometry_mode=gmode,
            affordance_type=str(item["affordance_type"]),
            subskill_ids=tuple(str(s) for s in item.get("subskill_ids", [])),
            toner_slot=str(item["toner_slot"]) if item.get("toner_slot") else None,
            manual_name_en=str(item["manual_name_en"]),
            manual_name_ko=str(item["manual_name_ko"]),
            kp0=str(item["kp0"]),
            kp1=str(item["kp1"]),
            kp2=str(item["kp2"]),
            nominal_bbox_1000=(int(b[0]), int(b[1]), int(b[2]), int(b[3])),
            nominal_point_1000=(int(p[0]), int(p[1])),
            visual_grounding_cue_en=str(item.get("visual_grounding_cue_en") or item["manual_name_en"]),
            synonyms_ko=tuple(str(s) for s in item.get("synonyms_ko", [])),
        )
        parts_by_cid[spec.class_id] = spec
        parts_by_name[spec.canonical_id] = spec

    forbidden_rules = tuple(
        ForbiddenOrDeferredRule(
            rule_id=str(r["forbidden_id"]),
            category="FORBIDDEN",
            note=f"{r['manual_name_ko']} ({r['manual_name_en']}): {r['spatial_note']}",
            trigger_keywords=tuple(str(k) for k in r["trigger_keywords"]),
        )
        for r in raw.get("forbidden_parts", [])
    )
    deferred_rules = tuple(
        ForbiddenOrDeferredRule(
            rule_id=str(r["deferred_id"]),
            category="DEFERRED_TBD",
            note=str(r["status_note"]),
            trigger_keywords=tuple(str(k) for k in r["trigger_keywords"]),
        )
        for r in raw.get("deferred_tbd_features", [])
    )

    return WorkcellOntology(
        contract_id=str(raw["contract_id"]),
        canonical_device_id=str(td["canonical_id"]),
        device_display_name=str(td["display_name"]),
        legacy_device_aliases=tuple(str(a) for a in td.get("legacy_aliases", [])),
        canonical_full_toner_order=tuple(str(s) for s in tw["canonical_full_order"]),
        unspec_confirm_timeout_sec=float(tw["unspec_confirm_timeout_sec"]),
        explicit_all_toner_keywords_ko=tuple(str(k) for k in tw["explicit_all_keywords_ko"]),
        slot_synonyms={str(k): tuple(str(v) for v in vals) for k, vals in tw["slot_synonyms"].items()},
        task_intent_synonyms={str(k): tuple(str(v) for v in vals) for k, vals in raw["task_intent_synonyms"].items()},
        parts_by_class_id=parts_by_cid,
        parts_by_id=parts_by_name,
        canonical_states={str(k): tuple(str(v) for v in vals) for k, vals in raw["canonical_states"].items()},
        forbidden_rules=forbidden_rules,
        deferred_rules=deferred_rules,
        manual_led_lcd_digest=tuple(str(line) for line in raw.get("manual_led_lcd_digest", [])),
        k3_constitution=k3_const,
    )


def build_cag_static_ontology_card(ont: WorkcellOntology | None = None) -> str:
    """Render deterministic static CAG domain card (~400 tokens) for 100% vLLM Automatic Prefix Caching."""
    o = ont or load_workcell_ontology()
    forb_lines = "; ".join(f"{r.rule_id} ({r.note})" for r in o.forbidden_rules)
    tbd_lines = "; ".join(f"{r.rule_id} ({r.note})" for r in o.deferred_rules)
    return (
        f"[Device Ontology SSOT: {o.device_display_name} (`{o.canonical_device_id}`)]\n"
        "- Generously accept casual consumer words (`잉크`=`토너`, `빨간/분홍`=`M`, `파란/청록`=`C`, `노란`=`Y`, `검정`=`K`, `종이통/밑에 서랍`=`input_tray_handle`), "
        "part numbers (`119A/117A`, `W2090A..W2093A`), and official manual terms (`용지함 1`, `문서 공급 장치`, `배지함`).\n"
        f"- Canonical full toner weighing order: `{' -> '.join(o.canonical_full_toner_order)}`.\n"
        f"- Canonical target_label enum (0..15): {', '.join(o.canonical_target_ids)}.\n"
        f"- FORBIDDEN physical parts (NEVER touch/select): {forb_lines}\n"
        f"- DEFERRED/TBD features (hold politely until implemented): {tbd_lines}"
    )


def build_cag_level3_visual_card(ont: WorkcellOntology | None = None) -> str:
    """Render concise English visual ontology card for Level 3 2D Grounding (zero Korean synonym noise)."""
    o = ont or load_workcell_ontology()
    return (
        f"[Visual Ontology SSOT: {o.device_display_name} (`{o.canonical_device_id}`)]\n"
        f"- Canonical target_label enum (0..15): {', '.join(o.canonical_target_ids)}.\n"
        "- FORBIDDEN physical parts (NEVER select): left vertical Toner Collection Unit bottle (5KZ38A), "
        "lower green 120A Imaging Drum (W1120A), and upper-right red X Cancel / Power buttons (#18/#19)."
    )


def build_manual_led_lcd_card(ont: WorkcellOntology | None = None) -> str:
    """Render compact 15-line `HP Color Laser MFP 179` LED & 2-line LCD troubleshooting reference."""
    o = ont or load_workcell_ontology()
    return "\n".join(f"- {line}" for line in o.manual_led_lcd_digest)
