from __future__ import annotations

import pytest

from glb_budget_check.asset import AssetError, analyze_asset, load_asset

from .conftest import geometry_doc, write_glb, write_gltf


def test_analyze_simple_glb(tmp_path):
    doc, binary = geometry_doc()
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.kind == "glb"
    assert stats.meshes == 1
    assert stats.primitives == 1
    assert stats.vertices == 3
    assert stats.triangles == 1
    assert stats.draw_calls == 1
    assert stats.materials == 1
    assert stats.textures == 0


def test_analyze_gltf_external_buffer(tmp_path):
    doc, binary = geometry_doc()
    path = write_gltf(tmp_path / "t.gltf", doc, binary)
    stats = analyze_asset(str(path))
    assert stats.kind == "gltf"
    assert stats.total_bytes == stats.bytes + len(binary)


def test_analyze_gltf_data_uri(tmp_path):
    doc, binary = geometry_doc()
    path = write_gltf(tmp_path / "t.gltf", doc, binary, external=False)
    stats = analyze_asset(str(path))
    assert stats.vertices == 3
    assert stats.total_bytes == stats.bytes


def test_bbox_from_accessor_min_max(tmp_path):
    doc, binary = geometry_doc(vertices=4)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.bbox_min == (0.0, 1.0, 0.0)
    assert stats.bbox_max == (3.0, 4.0, 0.0)


def test_bbox_computed_from_bin_when_missing(tmp_path):
    doc, binary = geometry_doc(vertices=4, minmax=False)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.bbox_min == (0.0, 1.0, 0.0)
    assert stats.bbox_max == (3.0, 4.0, 0.0)


def test_triangles_with_six_indices(tmp_path):
    doc, binary = geometry_doc(vertices=4, indices=6)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.triangles == 2


def test_triangle_strip(tmp_path):
    doc, binary = geometry_doc(vertices=6, indices=6, mode=5)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.triangles == 4


def test_triangle_fan(tmp_path):
    doc, binary = geometry_doc(vertices=5, indices=5, mode=6)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.triangles == 3


def test_points_have_no_triangles(tmp_path):
    doc, binary = geometry_doc(vertices=8, indices=None, mode=0)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.triangles == 0


def test_triangles_without_indices(tmp_path):
    doc, binary = geometry_doc(vertices=6, indices=None)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.triangles == 2


def test_draw_calls_count_node_instances(tmp_path):
    doc, binary = geometry_doc(node_instances=3)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.primitives == 1
    assert stats.draw_calls == 3


def test_unreachable_nodes_are_ignored(tmp_path):
    doc, binary = geometry_doc(node_instances=1, unreachable_nodes=2)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.draw_calls == 1


def test_no_nodes_uses_primitive_total(tmp_path):
    doc, binary = geometry_doc(mesh_count=2)
    doc.pop("nodes")
    doc["scenes"] = [{}]
    doc.pop("scene")
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.primitives == 2
    assert stats.draw_calls == 2


def test_two_meshes_two_nodes(tmp_path):
    doc, binary = geometry_doc(mesh_count=2, node_instances=2)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.primitives == 2
    assert stats.draw_calls == 2


def test_second_scene_selected(tmp_path):
    doc, binary = geometry_doc(node_instances=1, scenes=2)
    doc["scene"] = 1
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.draw_calls == 0


def test_animations_count(tmp_path):
    doc, binary = geometry_doc(animations=3)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.animations == 3


def test_skin_bones(tmp_path):
    doc, binary = geometry_doc(skin_joints=24)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.skins == 1
    assert stats.bones == 24


def test_max_bones_across_skins(tmp_path):
    doc, binary = geometry_doc(skin_joints=10)
    doc["skins"].append({"joints": list(range(30))})
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.bones == 30
    assert stats.skins == 2


def test_materials_count(tmp_path):
    doc, binary = geometry_doc(material_count=4)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.materials == 4


def test_nodes_count(tmp_path):
    doc, binary = geometry_doc(node_instances=2, unreachable_nodes=3)
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.nodes == 5


def test_file_bytes(tmp_path):
    doc, binary = geometry_doc()
    path = write_glb(tmp_path / "t.glb", doc, binary)
    stats = analyze_asset(str(path))
    assert stats.bytes == path.stat().st_size


def test_empty_meshes_list(tmp_path):
    doc, binary = geometry_doc()
    doc["meshes"] = []
    doc["nodes"] = []
    doc["scenes"] = [{}]
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.meshes == 0
    assert stats.draw_calls == 0


def test_generator_and_extensions(tmp_path):
    doc, binary = geometry_doc()
    doc["extensionsUsed"] = ["KHR_materials_unlit", "EXT_texture_webp"]
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    assert stats.generator == "fixture-gen"
    assert stats.extensions == ["KHR_materials_unlit", "EXT_texture_webp"]


def test_as_dict_shape(tmp_path):
    doc, binary = geometry_doc()
    stats = analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))
    payload = stats.as_dict()
    assert payload["triangles"] == 1
    assert payload["bbox_min"] == [0.0, 1.0, 0.0]
    assert payload["kind"] == "glb"
    assert payload["images"] == []


def test_invalid_mesh_reference(tmp_path):
    doc, binary = geometry_doc()
    doc["nodes"][0]["mesh"] = 99
    with pytest.raises(AssetError, match="mesh 99"):
        analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))


def test_invalid_accessor_index(tmp_path):
    doc, binary = geometry_doc()
    doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"] = 5
    with pytest.raises(AssetError, match="accessor 5"):
        analyze_asset(str(write_glb(tmp_path / "t.glb", doc, binary)))


def test_missing_asset_version(tmp_path):
    doc, binary = geometry_doc()
    del doc["asset"]["version"]
    path = write_glb(tmp_path / "t.glb", doc, binary)
    with pytest.raises(AssetError, match="asset.version"):
        analyze_asset(str(path))


def test_missing_file(tmp_path):
    with pytest.raises(AssetError, match="not found"):
        load_asset(str(tmp_path / "nope.glb"))


def test_directory_path(tmp_path):
    with pytest.raises(AssetError, match="directory"):
        load_asset(str(tmp_path))
