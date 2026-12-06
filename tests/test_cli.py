from __future__ import annotations

import json

import pytest

from glb_budget_check.cli import main

from .conftest import geometry_doc, make_png, write_glb, write_gltf


def make_glb(tmp_path, name="hero.glb", **kwargs):
    doc, binary = geometry_doc(**kwargs)
    return write_glb(tmp_path / name, doc, binary)


def test_basic_run_exits_zero(tmp_path, capsys):
    path = make_glb(tmp_path)
    assert main([str(path)]) == 0
    out = capsys.readouterr().out
    assert "glb-budget-check 0.1.0" in out
    assert "hero.glb" in out


def test_budget_pass(tmp_path):
    path = make_glb(tmp_path)
    assert main([str(path), "--max-tris", "10"]) == 0


def test_budget_fail_exits_one(tmp_path, capsys):
    path = make_glb(tmp_path)
    assert main([str(path), "--max-tris", "0"]) == 1
    assert "Result: FAIL" in capsys.readouterr().out


def test_json_output(tmp_path, capsys):
    path = make_glb(tmp_path)
    main([str(path), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["assets"][0]["triangles"] == 1
    assert payload["gate"]["checked"] is False


def test_json_budget_failure(tmp_path, capsys):
    path = make_glb(tmp_path)
    main([str(path), "--json", "--max-tris", "0"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["gate"]["failed"] is True
    assert payload["violations"][0]["metric"] == "triangles"


def test_markdown_output(tmp_path, capsys):
    path = make_glb(tmp_path)
    main([str(path), "--markdown"])
    assert capsys.readouterr().out.startswith("# glb-budget-check")


def test_conflicting_formats(tmp_path):
    path = make_glb(tmp_path)
    with pytest.raises(SystemExit) as exc:
        main([str(path), "--json", "--markdown"])
    assert exc.value.code == 2


def test_missing_file_exits_two(tmp_path, capsys):
    assert main([str(tmp_path / "missing.glb")]) == 2
    assert "not found" in capsys.readouterr().err


def test_broken_glb_exits_two(tmp_path, capsys):
    path = tmp_path / "broken.glb"
    path.write_bytes(b"glTF\x02\x00\x00\x00\xff\xff\xff\xff")
    assert main([str(path)]) == 2
    assert "error:" in capsys.readouterr().err


def test_gltf_input(tmp_path, capsys):
    doc, binary = geometry_doc()
    path = write_gltf(tmp_path / "scene.gltf", doc, binary)
    assert main([str(path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["assets"][0]["kind"] == "gltf"


def test_multiple_assets(tmp_path, capsys):
    a = make_glb(tmp_path, "a.glb")
    b = make_glb(tmp_path, "b.glb")
    assert main([str(a), str(b), "--json"]) == 0
    assert len(json.loads(capsys.readouterr().out)["assets"]) == 2


def test_max_bytes_size_suffix(tmp_path, capsys):
    path = make_glb(tmp_path)
    assert main([str(path), "--max-bytes", "500B"]) == 1
    assert "total bytes" in capsys.readouterr().out


def test_max_texture_res(tmp_path, capsys):
    path = make_glb(tmp_path, image_data=make_png(4096, 4096))
    assert main([str(path), "--max-texture-res", "2048"]) == 1
    assert "max texture" in capsys.readouterr().out


def test_quiet_suppresses_output(tmp_path, capsys):
    path = make_glb(tmp_path)
    assert main([str(path), "--quiet"]) == 0
    assert capsys.readouterr().out == ""


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "0.1.0" in capsys.readouterr().out


def test_invalid_size_argument(tmp_path):
    path = make_glb(tmp_path)
    with pytest.raises(SystemExit) as exc:
        main([str(path), "--max-bytes", "huge"])
    assert exc.value.code == 2


def test_negative_limit(tmp_path):
    path = make_glb(tmp_path)
    with pytest.raises(SystemExit) as exc:
        main([str(path), "--max-tris", "-1"])
    assert exc.value.code == 2


def test_no_budget_does_not_claim_pass(tmp_path, capsys):
    path = make_glb(tmp_path)
    main([str(path)])
    assert "Result:" not in capsys.readouterr().out


def test_format_json_flag(tmp_path, capsys):
    path = make_glb(tmp_path)
    main([str(path), "--format", "json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["tool"] == "glb-budget-check"


def test_max_bones(tmp_path):
    path = make_glb(tmp_path, skin_joints=8)
    assert main([str(path), "--max-bones", "4"]) == 1
    assert main([str(path), "--max-bones", "8"]) == 0
