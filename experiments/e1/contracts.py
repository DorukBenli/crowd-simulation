"""Typed contracts, canonical IDs, deterministic seeds, and unit checks for E1."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
import hashlib
import json
from pathlib import Path
from typing import Any

from crowd_simulation import PROJECT_ROOT

EXP_DIR = Path(__file__).resolve().parent
DRAFT_CONFIG_PATH = EXP_DIR / "configs" / "protocol-draft.json"
E2_CONFIG_PATH = PROJECT_ROOT / "experiments" / "e2" / "configs" / "e2.json"

SCHEMA_VERSION = 1
BIN_MINUTES = 5
DAY_MINUTES = 1440
DAY_BINS = DAY_MINUTES // BIN_MINUTES  # 288
WEEK_DAYS = 7
WEEK_BINS = DAY_BINS * WEEK_DAYS  # 2016
WEEK_MINUTES = WEEK_BINS * BIN_MINUTES  # 10080
CAPACITY_BIN_MINUTES = 15
CAPACITY_BINS = DAY_MINUTES // CAPACITY_BIN_MINUTES  # 96

UNKNOWN = -1
MASKED = -2

PLACE_TYPES = (
    "classroom",
    "office",
    "cafe",
    "library",
    "residence",
    "circulation",
    "unknown",
)
PLACE_TYPE_SET = frozenset(PLACE_TYPES)

METHODS = (
    "B1",
    "B2",
    "B4",
    "Ours-Individual",
    "Ours-Group",
    "Ours-Shuffled",
)
METHOD_SET = frozenset(METHODS)

TARGET_REGIONS = ("FENS", "FASS", "UM", "CP")
HOUR_BANDS = ((0, 6), (6, 9), (9, 12), (12, 15), (15, 18), (18, 24))


class ContractError(ValueError):
    """Raised when an E1 data contract, unit, or schema invariant is violated."""


class LeakageGuardError(PermissionError):
    """Raised when fit or predict attempts to access unauthorized data."""


def load_config(path: Path | None = None) -> dict[str, Any]:
    target = Path(path) if path is not None else DRAFT_CONFIG_PATH
    data = json.loads(target.read_text(encoding="utf-8"))
    validate_config(data)
    return data


def week_origin_minutes(week: str) -> int:
    d = date.fromisoformat(week)
    if d.weekday() != 0:
        raise ContractError(f"Week {week!r} is not a Monday")
    return d.toordinal() * DAY_MINUTES


def validate_calendar(train_weeks: list[str], dev_weeks: list[str], eval_weeks: list[str]) -> list[str]:
    ordered = list(train_weeks) + list(dev_weeks) + list(eval_weeks)
    if len(train_weeks) != 3 or len(dev_weeks) != 1 or len(eval_weeks) != 2:
        raise ContractError("E1 requires 3 train weeks, 1 development week, and 2 evaluation weeks")
    if len(set(ordered)) != 6:
        raise ContractError("E1 calendar weeks must be unique")
    origins = [week_origin_minutes(w) for w in ordered]
    for a, b, wa, wb in zip(origins, origins[1:], ordered, ordered[1:]):
        if b - a != WEEK_MINUTES:
            raise ContractError(f"Non-consecutive Monday weeks: {wa} -> {wb}")
    return ordered


def validate_config(cfg: dict[str, Any]) -> None:
    if cfg.get("experiment") != "E1":
        raise ContractError("Config experiment must be 'E1'")
    if cfg.get("schema_version") != SCHEMA_VERSION:
        raise ContractError(f"Unsupported schema_version: {cfg.get('schema_version')}")
    cal = cfg.get("calendar") or {}
    validate_calendar(
        cal.get("train_weeks", []),
        cal.get("development_weeks", []),
        cal.get("evaluation_weeks", []),
    )
    if tuple(cfg.get("methods", ())) != METHODS:
        raise ContractError(f"Config methods must match agreed six methods: {METHODS}")
    ext = cfg.get("extraction") or {}
    if ext.get("bin_minutes") != BIN_MINUTES or ext.get("unknown") != UNKNOWN or ext.get("masked") != MASKED:
        raise ContractError("Extraction bin/sentinel units mismatch")
    if ext.get("detector") != "v4-direct":
        raise ContractError("Detector must be v4-direct")
    sc = cfg.get("scene") or {}
    if tuple(sc.get("types", ())) != PLACE_TYPES:
        raise ContractError("Scene types must match the seven-type vocabulary")


def derive_seed(base_seed: int, *parts: Any) -> int:
    """Deterministic 64-bit integer seed derived via SHA-256 (independent of hash randomization)."""
    if type(base_seed) is not int or base_seed < 0:
        raise ContractError("base_seed must be a nonnegative integer")
    payload = json.dumps([base_seed, *parts], sort_keys=True, separators=(",", ":"), allow_nan=False)
    digest_bytes = hashlib.sha256(payload.encode("utf-8")).digest()
    return int.from_bytes(digest_bytes[:8], "big")


def density_tag(density: float) -> str:
    if abs(float(density) - 1.0) < 1e-12:
        return "d100"
    return f"d{int(round(float(density) * 100)):03d}"


@dataclass(frozen=True)
class FoldSpec:
    stage: str
    region: str
    train_arm: str
    eval_arm: str
    train_weeks: tuple[str, ...]
    eval_week: str
    density: float
    seed: int

    def __post_init__(self) -> None:
        if self.train_arm not in ("A", "B") or self.eval_arm not in ("A", "B") or self.train_arm == self.eval_arm:
            raise ContractError(f"Invalid arm direction: {self.train_arm} -> {self.eval_arm}")
        if not (0.0 < float(self.density) <= 1.0):
            raise ContractError(f"Invalid density: {self.density}")
        if type(self.seed) is not int or self.seed < 0:
            raise ContractError(f"Invalid seed: {self.seed}")
        if self.eval_week in self.train_weeks:
            raise ContractError(f"Evaluation week {self.eval_week} overlaps training weeks")

    @property
    def fold_id(self) -> str:
        return (
            f"{self.stage}__{self.region}__{self.train_arm}2{self.eval_arm}"
            f"__{self.eval_week}__{density_tag(self.density)}__s{self.seed}"
        )

    def cell_id(self, method: str) -> str:
        if method not in METHOD_SET:
            raise ContractError(f"Unknown method: {method!r}")
        return f"{self.fold_id}__{method}"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["train_weeks"] = list(self.train_weeks)
        d["fold_id"] = self.fold_id
        return d


@dataclass(frozen=True)
class CellSpec:
    fold: FoldSpec
    method: str

    def __post_init__(self) -> None:
        if self.method not in METHOD_SET:
            raise ContractError(f"Unknown method: {self.method!r}")

    @property
    def cell_id(self) -> str:
        return self.fold.cell_id(self.method)

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.fold.to_dict(),
            "method": self.method,
            "cell_id": self.cell_id,
        }


def enumerate_stage_cells(cfg: dict[str, Any], stage: str) -> list[CellSpec]:
    stages = cfg.get("stages") or {}
    if stage not in stages:
        raise ContractError(f"Unknown stage: {stage!r}")
    spec = stages[stage]
    cal = cfg["calendar"]
    train_weeks = tuple(cal["train_weeks"])
    eval_weeks = list(cal[spec["calendar"]])
    directions = [tuple(d) for d in cfg["directions"]]
    methods = list(cfg["methods"])
    cells: list[CellSpec] = []
    for region in spec["regions"]:
        for eval_week in eval_weeks:
            for train_arm, eval_arm in directions:
                for seed in spec["seeds"]:
                    fold = FoldSpec(
                        stage=stage,
                        region=region,
                        train_arm=train_arm,
                        eval_arm=eval_arm,
                        train_weeks=train_weeks,
                        eval_week=eval_week,
                        density=float(spec["density"]),
                        seed=int(seed),
                    )
                    for method in methods:
                        cells.append(CellSpec(fold=fold, method=method))
    expected = spec.get("expected_rows")
    if expected is not None and len(cells) != expected:
        raise ContractError(f"Stage {stage}: expected {expected} rows, enumerated {len(cells)}")
    return cells


@dataclass
class OfferVisit:
    demand_id: str
    synthetic_id: str
    day: int
    visit_id: str
    slot: str
    type: str
    start_min: int
    end_min: int
    handoff_bounds: tuple[int, int] | None = None
    group_event_id: str | None = None
    role: str | None = None
    anchor_ids: tuple[str, ...] = field(default_factory=tuple)
    left_censored: bool = False
    right_censored: bool = False
    continues_prev: bool = False
    continues_next: bool = False

    def validate(self) -> None:
        if not (0 <= self.day < WEEK_DAYS):
            raise ContractError(f"Invalid day {self.day}")
        if self.type not in PLACE_TYPE_SET:
            raise ContractError(f"Invalid place type {self.type!r}")
        if not (0 <= self.start_min < self.end_min <= DAY_MINUTES):
            raise ContractError(f"Invalid visit interval [{self.start_min}, {self.end_min})")


@dataclass
class BindingRecord:
    demand_id: str
    visit_id: str
    zone: str | None
    cost_parts: dict[str, float]
    candidate_id: str | None
    status: str  # "bound" | "unserved" | "infeasible"
    reason: str
    overflow_bins: int = 0
    place_id: str | None = None


def hour_band_of_minute(minute_of_day: int) -> str:
    hour = (int(minute_of_day) % DAY_MINUTES) // 60
    for lo, hi in HOUR_BANDS:
        if lo <= hour < hi:
            return f"{lo:02d}-{hi:02d}"
    raise ContractError(f"Hour out of range for minute {minute_of_day}")


def day_class(day: int) -> str:
    if not (0 <= day < WEEK_DAYS):
        raise ContractError(f"Day must be in 0..6, got {day}")
    return "weekday" if day < 5 else "weekend"
