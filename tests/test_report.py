from __future__ import annotations

import json

from glb_budget_check.asset import AssetStats
from glb_budget_check.budget import Budget, evaluate_all
from glb_budget_check.report import (
    human_bytes,
    render_json,
    render_markdown,
    render_table,
)


def stats(path="hero.glb", **kwargs) -> AssetStats:
    base = {
        "bytes": 1_400_000,
        "total_bytes": 1_500_000,
        "meshes": 2,
        "primitives": 6,
        "draw_calls": 7,
        "vertices": 12_480,
        "triangles": 8_240,
        "materials": 2,
        "textures": 3,
        "animations": 2,
        "bones": 24,
        "bbox_min": (-1.0, -0.5, -1.0),
        "bbox_max": (1.0, 1.5, 1.0),
    }
    base.update(kwargs)
    return AssetStats(path=path, kind="glb", **base)


def test_human_bytes_small():
    assert human_bytes(900) == "900 B"


def test_human_bytes_kb():
    assert human_bytes(1500) == "1.5 KB"


def test_human_bytes_mb():
    assert human_bytes(2_000_000) == "2 MB"


def test_table_has_metrics():
    text = render_table([stats()], Budget(max_tris=10_000), [])
    for needle in [
        "hero.glb",
        "meshes / primitives",
        "draw calls",
        "vertices",
        "8,240",
        "bounds",
    ]:
        assert needle in text


def test_table_pass():
    text = render_table([stats()], Budget(max_tris=10_000), [])
    assert "Result: PASS" in text


def test_table_fail():
    budget = Budget(max_tris=100)
    violations = evaluate_all([stats()], budget)
    text = render_table([stats()], budget, violations)
    assert "Result: FAIL" in text
    assert "FAIL" in text.split("Budget", 1)[1]


def test_table_no_limits():
    text = render_table([stats()], Budget(), [])
    assert "no limits set" in text


def test_table_multiple_assets_names_rows():
    budget = Budget(max_tris=1)
    assets = [stats("a.glb"), stats("b.glb")]
    text = render_table(assets, budget, evaluate_all(assets, budget))
    assert "a.glb triangles" in text
    assert "b.glb triangles" in text


def test_table_warnings_listed():
    text = render_table([stats(warnings=["external file not found: tex.png"])], Budget(), [])
    assert "warning: external file not found" in text


def test_markdown_headings():
    budget = Budget(max_tris=100)
    violations = evaluate_all([stats()], budget)
    text = render_markdown([stats()], budget, violations)
    assert text.startswith("# glb-budget-check")
    assert "## Assets" in text
    assert "## Budget" in text
    assert "## Bounds" in text
    assert "**FAIL**" in text


def test_markdown_pass():
    text = render_markdown([stats()], Budget(max_tris=100_000), [])
    assert "**PASS**" in text


def test_markdown_no_limits():
    assert "No limits set." in render_markdown([stats()], Budget(), [])


def test_markdown_escapes_pipe():
    text = render_markdown([stats("a|b.glb")], Budget(), [])
    assert "a\\|b.glb" in text


def test_json_structure():
    budget = Budget(max_tris=100)
    violations = evaluate_all([stats()], budget)
    payload = json.loads(render_json([stats()], budget, violations, checked=True))
    assert payload["tool"] == "glb-budget-check"
    assert payload["version"] == "0.1.1"
    assert payload["assets"][0]["triangles"] == 8_240
    assert payload["gate"] == {"checked": True, "failed": True}
    assert payload["violations"][0]["metric"] == "triangles"


def test_json_gate_passes():
    payload = json.loads(
        render_json([stats()], Budget(max_tris=10_000), [], checked=True)
    )
    assert payload["gate"]["failed"] is False


def test_json_unchecked():
    payload = json.loads(render_json([stats()], Budget(), [], checked=False))
    assert payload["gate"]["checked"] is False
