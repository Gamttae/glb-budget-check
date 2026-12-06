from __future__ import annotations

import argparse

import pytest

from glb_budget_check.asset import AssetStats
from glb_budget_check.budget import Budget, evaluate, evaluate_all, parse_size


def stats(**kwargs) -> AssetStats:
    return AssetStats(path="a.glb", kind="glb", **kwargs)


def test_parse_size_plain():
    assert parse_size("1500") == 1500


def test_parse_size_kb():
    assert parse_size("500KB") == 500_000


def test_parse_size_mb():
    assert parse_size("2MB") == 2_000_000


def test_parse_size_mib():
    assert parse_size("1MiB") == 1024**2


def test_parse_size_gib():
    assert parse_size("1GiB") == 1024**3


def test_parse_size_float():
    assert parse_size("1.5MB") == 1_500_000


def test_parse_size_spaces():
    assert parse_size(" 2 mb ") == 2_000_000


def test_parse_size_bytes_suffix():
    assert parse_size("900B") == 900


def test_parse_size_invalid():
    with pytest.raises(argparse.ArgumentTypeError, match="invalid size"):
        parse_size("big")


def test_parse_size_zero():
    with pytest.raises(argparse.ArgumentTypeError, match="greater than zero"):
        parse_size("0")


def test_parse_size_negative():
    with pytest.raises(argparse.ArgumentTypeError):
        parse_size("-5MB")


def test_budget_limits_order():
    budget = Budget(max_bytes=10, max_tris=5, max_bones=3)
    keys = [key for key, _, _, _ in budget.limits()]
    assert keys == ["triangles", "total_bytes", "bones"]


def test_budget_empty():
    assert Budget().is_empty()
    assert Budget(max_tris=1).is_empty() is False


def test_evaluate_pass():
    assert evaluate(stats(triangles=10), Budget(max_tris=20)) == []


def test_evaluate_fail_triangles():
    violations = evaluate(stats(triangles=25), Budget(max_tris=20))
    assert len(violations) == 1
    assert violations[0].metric == "triangles"
    assert violations[0].actual == 25
    assert violations[0].limit == 20


def test_evaluate_multiple_metrics():
    violations = evaluate(
        stats(triangles=100, draw_calls=5, total_bytes=2000),
        Budget(max_tris=10, max_draw_calls=4, max_bytes=1000),
    )
    assert [v.metric for v in violations] == ["triangles", "draw_calls", "total_bytes"]


def test_evaluate_texture_res():
    violations = evaluate(stats(images=[]), Budget(max_texture_res=1024))
    assert violations == []


def test_evaluate_bones():
    assert evaluate(stats(bones=40), Budget(max_bones=40)) == []
    assert evaluate(stats(bones=41), Budget(max_bones=40)) != []


def test_evaluate_all_across_assets():
    a = AssetStats(path="a.glb", kind="glb", triangles=100)
    b = AssetStats(path="b.glb", kind="glb", triangles=5)
    violations = evaluate_all([a, b], Budget(max_tris=50))
    assert len(violations) == 1
    assert violations[0].asset == "a.glb"


def test_violation_message():
    violation = evaluate(stats(triangles=12345), Budget(max_tris=10000))[0]
    assert violation.message() == "triangles 12,345 exceeds 10,000"
    assert violation.as_dict()["limit"] == 10000


def test_budget_as_dict():
    payload = Budget(max_tris=1, max_bytes=2).as_dict()
    assert payload["max_tris"] == 1
    assert payload["max_texture_res"] is None
