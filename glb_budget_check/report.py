"""Report rendering for glb-budget-check: table, Markdown and JSON."""

from __future__ import annotations

import json

from . import __version__
from .asset import AssetStats
from .budget import Budget, Violation


def human_bytes(size: int) -> str:
    if size < 1000:
        return f"{size} B"
    units = ["KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        value /= 1000
        if value < 1000:
            return f"{value:.1f} {unit}".replace(".0 ", " ")
    return f"{value:.1f} PB"


def _num(value: int) -> str:
    return f"{value:,}"


def _bounds(stats: AssetStats) -> str:
    if stats.bbox_min is None or stats.bbox_max is None:
        return "unknown"
    low = ", ".join(f"{value:g}" for value in stats.bbox_min)
    high = ", ".join(f"{value:g}" for value in stats.bbox_max)
    return f"[{low}] .. [{high}]"


def _image_line(stats: AssetStats) -> str:
    if not stats.images:
        return "0"
    largest = stats.largest_image
    assert largest is not None
    res = (
        f"{largest.width}x{largest.height} {largest.format or '?'}"
        if largest.width and largest.height
        else f"{largest.format or 'unknown'}"
    )
    return f"{len(stats.images)} (largest {res}, {human_bytes(largest.bytes)})"


def render_table(
    assets: list[AssetStats], budget: Budget, violations: list[Violation], quiet: bool = False
) -> str:
    lines = [f"glb-budget-check {__version__}"]
    lines.append("")
    for stats in assets:
        lines.append(
            f"{stats.path}  ({stats.kind}, {human_bytes(stats.total_bytes)}; "
            f"{_num(stats.total_bytes)} bytes)"
        )
        rows = [
            ("meshes / primitives", f"{_num(stats.meshes)} / {_num(stats.primitives)}"),
            ("draw calls (est.)", _num(stats.draw_calls)),
            ("vertices", _num(stats.vertices)),
            ("triangles", _num(stats.triangles)),
            ("materials / textures", f"{_num(stats.materials)} / {_num(stats.textures)}"),
            ("animations / bones", f"{_num(stats.animations)} / {_num(stats.bones)}"),
            ("bounds (mesh-local)", _bounds(stats)),
            ("images", _image_line(stats)),
        ]
        width = max(len(label) for label, _ in rows)
        for label, value in rows:
            lines.append(f"  {label.ljust(width)}  {value}")
        if stats.warnings:
            for warning in stats.warnings[:5]:
                lines.append(f"  warning: {warning}")
            if len(stats.warnings) > 5:
                lines.append(f"  warning: ... {len(stats.warnings) - 5} more")
        lines.append("")

    lines.append("Budget")
    if budget.is_empty():
        lines.append(
            "  no limits set (use --max-tris, --max-draw-calls, --max-texture-res, "
            "--max-bytes, ...)"
        )
    else:
        failing = {(v.asset, v.metric) for v in violations}
        for stats in assets:
            for key, label, limit, unit in budget.limits():
                actual = getattr(stats, key, 0) or 0
                mark = "FAIL" if (stats.path, key) in failing else "OK  "
                compare = "<=" if actual <= limit else "> "
                prefix = f"{stats.path} " if len(assets) > 1 else ""
                lines.append(
                    f"  {mark}  {prefix}{label:<14} {_num(actual):>12} {compare} "
                    f"{_num(limit)} {unit}"
                )
    if violations:
        lines.append("")
        lines.append(f"Result: FAIL ({len(violations)} budget(s) exceeded)")
    elif not budget.is_empty():
        lines.append("")
        lines.append("Result: PASS (all budgets met)")
    return "\n".join(lines).rstrip() + "\n"


def _md(text: str) -> str:
    return text.replace("|", "\\|")


def render_markdown(assets: list[AssetStats], budget: Budget, violations: list[Violation]) -> str:
    lines = [f"# glb-budget-check {__version__}", ""]
    lines.append("## Assets")
    lines.append("")
    lines.append(
        "| asset | kind | size | meshes | draw calls | vertices | triangles | "
        "materials | textures | max texture | animations | bones |"
    )
    lines.append(
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    )
    for stats in assets:
        lines.append(
            f"| {_md(stats.path)} | {stats.kind} | {human_bytes(stats.total_bytes)} | "
            f"{_num(stats.meshes)} | {_num(stats.draw_calls)} | {_num(stats.vertices)} | "
            f"{_num(stats.triangles)} | {_num(stats.materials)} | {_num(stats.textures)} | "
            f"{_num(stats.max_texture_res)} | {_num(stats.animations)} | {_num(stats.bones)} |"
        )
    lines.append("")

    lines.append("## Budget")
    lines.append("")
    if budget.is_empty():
        lines.append("No limits set.")
    else:
        lines.append("| asset | metric | actual | limit | status |")
        lines.append("| --- | --- | ---: | ---: | --- |")
        failing = {(v.asset, v.metric) for v in violations}
        for stats in assets:
            for key, label, limit, unit in budget.limits():
                actual = getattr(stats, key, 0) or 0
                status = "FAIL" if (stats.path, key) in failing else "OK"
                lines.append(
                    f"| {_md(stats.path)} | {label} | {_num(actual)} {unit} | "
                    f"{_num(limit)} {unit} | {status} |"
                )
    lines.append("")

    lines.append("## Bounds")
    lines.append("")
    for stats in assets:
        lines.append(f"- **{stats.path}**: mesh-local {_bounds(stats)}")
    lines.append("")

    if violations:
        lines.append(f"**FAIL** - {len(violations)} budget(s) exceeded")
    elif not budget.is_empty():
        lines.append("**PASS** - all budgets met")
    lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_json(
    assets: list[AssetStats], budget: Budget, violations: list[Violation], checked: bool
) -> str:
    payload = {
        "tool": "glb-budget-check",
        "version": __version__,
        "assets": [stats.as_dict() for stats in assets],
        "budget": budget.as_dict(),
        "violations": [violation.as_dict() for violation in violations],
        "gate": {"checked": checked, "failed": bool(violations)},
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
