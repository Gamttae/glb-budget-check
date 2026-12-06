"""CI budget definitions and evaluation."""

from __future__ import annotations

import argparse
import re
from dataclasses import dataclass

from .asset import AssetStats

_SIZE_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([kmgt]?i?b?)\s*$", re.IGNORECASE)
_MULTIPLIERS = {
    "": 1,
    "b": 1,
    "k": 1000,
    "kb": 1000,
    "ki": 1024,
    "kib": 1024,
    "m": 1000**2,
    "mb": 1000**2,
    "mi": 1024**2,
    "mib": 1024**2,
    "g": 1000**3,
    "gb": 1000**3,
    "gi": 1024**3,
    "gib": 1024**3,
    "t": 1000**4,
    "tb": 1000**4,
    "ti": 1024**4,
    "tib": 1024**4,
}


def parse_size(value: str) -> int:
    """Parse '1500000', '1.5MB', or '2 GiB' into bytes."""
    match = _SIZE_RE.match(value)
    if not match:
        raise argparse.ArgumentTypeError(
            f"invalid size {value!r}; use bytes or a suffix such as 500KB, 2MB, 1GiB"
        )
    number, suffix = match.groups()
    multiplier = _MULTIPLIERS.get(suffix.lower())
    if multiplier is None:
        raise argparse.ArgumentTypeError(f"unknown size suffix {suffix!r}")
    size = int(float(number) * multiplier)
    if size <= 0:
        raise argparse.ArgumentTypeError("size must be greater than zero")
    return size


@dataclass
class Budget:
    max_tris: int | None = None
    max_vertices: int | None = None
    max_draw_calls: int | None = None
    max_texture_res: int | None = None
    max_bytes: int | None = None
    max_materials: int | None = None
    max_bones: int | None = None
    max_animations: int | None = None

    def limits(self) -> list[tuple[str, str, int, str]]:
        """(metric key, display name, limit, unit) in report order."""
        pairs = [
            ("triangles", "triangles", self.max_tris, "tris"),
            ("vertices", "vertices", self.max_vertices, "verts"),
            ("draw_calls", "draw calls", self.max_draw_calls, "calls"),
            ("max_texture_res", "max texture", self.max_texture_res, "px"),
            ("total_bytes", "total bytes", self.max_bytes, "bytes"),
            ("materials", "materials", self.max_materials, "mats"),
            ("bones", "bones", self.max_bones, "bones"),
            ("animations", "animations", self.max_animations, "anims"),
        ]
        return [(key, name, limit, unit) for key, name, limit, unit in pairs if limit is not None]

    def is_empty(self) -> bool:
        return not self.limits()

    def as_dict(self) -> dict:
        return {
            "max_tris": self.max_tris,
            "max_vertices": self.max_vertices,
            "max_draw_calls": self.max_draw_calls,
            "max_texture_res": self.max_texture_res,
            "max_bytes": self.max_bytes,
            "max_materials": self.max_materials,
            "max_bones": self.max_bones,
            "max_animations": self.max_animations,
        }


@dataclass
class Violation:
    asset: str
    metric: str
    label: str
    limit: int
    actual: int
    unit: str

    def message(self) -> str:
        return f"{self.metric} {self.actual:,} exceeds {self.limit:,}"

    def as_dict(self) -> dict:
        return {
            "asset": self.asset,
            "metric": self.metric,
            "limit": self.limit,
            "actual": self.actual,
            "unit": self.unit,
        }


def evaluate(stats: AssetStats, budget: Budget) -> list[Violation]:
    violations = []
    for key, label, limit, unit in budget.limits():
        actual = getattr(stats, key, 0) or 0
        if actual > limit:
            violations.append(
                Violation(
                    asset=stats.path,
                    metric=key,
                    label=label,
                    limit=limit,
                    actual=actual,
                    unit=unit,
                )
            )
    return violations


def evaluate_all(assets: list[AssetStats], budget: Budget) -> list[Violation]:
    violations: list[Violation] = []
    for stats in assets:
        violations.extend(evaluate(stats, budget))
    return violations
