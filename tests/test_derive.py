"""Derived Spaces change effective validity, retain source-relative imports/assets and never prune dependencies."""
import json
from dataclasses import replace

import pytest

import cdrf
from cdrf_testutil import FIXTURES, make


def source():
    return make({"name": "catalogue", "parameters": {"parts": {"type": "group", "value": ["Arm", "Wheel"]}},
        "node_types": {
            "Arm": {"features": {"radius": {"type": "real", "min": 0.01, "max": 0.1, "default": 0.05}},
                    "ports": {"socket": {}, "tip": {}}, "sites": {"marker": {"xyz": [1, 2, 3]}}},
            "Wheel": {"ports": {"socket": {}}}},
        "edge_types": {"joint": {"parent": "Arm", "child": "Wheel", "parent_port": "tip", "child_port": "socket"}}})


def test_overrides_inherit_fields_and_replace_lists_without_mutation():
    original = source()
    doc = cdrf.derive(original, "custom", [
        {"target": "node_types", "select": "@parts", "set": {"description": "selected"}},
        {"target": "node_types", "select": "Arm", "set": {"features": {"radius": {"min": 0.02, "max": 0.2}},
                                                                  "sites": {"marker": {"xyz": [4, 5, 6]}}}}])
    radius = doc.space.node_types["Arm"].features["radius"]
    assert (radius.min, radius.max, radius.default) == (0.02, 0.2, 0.05)
    assert doc.space.node_types["Arm"].sites["marker"].xyz == [4, 5, 6]
    assert cdrf.validate(doc) == []
    assert original.space.node_types["Arm"].features["radius"].max == 0.1
    assert doc.hash != original.hash
    assert cdrf.read(cdrf.write(doc)).hash == doc.hash


def test_ordered_overrides_allow_specific_exceptions_and_new_features():
    doc = cdrf.derive(source(), "custom", [
        {"target": "node_types", "select": "re:.*", "set": {"features": {"extra": {"type": "real", "value": 1}}}},
        {"target": "node_types", "select": "Arm", "set": {"features": {"extra": {"value": 2}}}}])
    assert doc.space.node_types["Arm"].features["extra"].value == 2
    assert doc.space.node_types["Wheel"].features["extra"].value == 1
    assert cdrf.validate(doc) == []


def test_removed_types_are_absent_and_dependencies_are_never_pruned():
    doc = cdrf.derive(source(), "restricted", [{"target": "node_types", "select": "Wheel", "remove": True}])
    assert "Wheel" not in doc.space.node_types
    assert "joint" in doc.space.edge_types
    assert any("Wheel" in problem for problem in cdrf.validate(doc))
    fixed = cdrf.derive(source(), "restricted", [
        {"target": "parameters", "select": "parts", "set": {"value": ["Arm"]}},
        {"target": "edge_types", "select": "joint", "remove": True},
        {"target": "node_types", "select": "Wheel", "remove": True}])
    assert cdrf.validate(fixed) == []


def test_derivation_can_add_types_and_delete_individual_fields():
    doc = cdrf.derive(source(), "extended", [{"target": "node_types", "select": "Arm", "set": {
        "features": {"radius": {"min": None}}, "sites": {"marker": None}}}], node_types={"NewPart": {}})
    assert doc.space.node_types["Arm"].features["radius"].min is None
    assert not doc.space.node_types["Arm"].sites
    assert "NewPart" in doc.space.node_types
    assert cdrf.validate(doc) == []


def test_empty_selection_and_incomplete_new_features_fail_clearly():
    with pytest.raises(cdrf.ValidationError, match="matches no existing declaration"):
        cdrf.derive(source(), "bad", [{"target": "node_types", "select": "Missing", "set": {"root": True}}])
    with pytest.raises(cdrf.ValidationError):
        cdrf.derive(source(), "bad", [{"target": "node_types", "select": "Arm", "set": {"features": {"missing": {"max": 1}}}}])


def test_namespace_fields_merge_individually():
    doc = cdrf.derive(source(), "new", [{"target": "node_types", "select": "Arm", "set": {"features": {
        "dimensions": [{"width": {"type": "real", "value": 0.4}}]}}}])
    assert doc.space.node_types["Arm"].features["dimensions.width"].value == 0.4
    assert doc.space.node_types["Arm"].features["radius"].default == 0.05


def test_file_derivation_pins_source_and_materializes_without_inheriting_graphs(tmp_path):
    original = source().with_graph("example", cdrf.Graph(cdrf.edit.ref(source())))
    cdrf.save(original, tmp_path / "source.cdrf")
    raw = {"cdrf": cdrf.VERSION, "space": {"name": "derived", "extends": {
        "name": original.space.name, "hash": original.hash, "path": "source.cdrf"}, "overrides": [
        {"target": "node_types", "select": "Arm", "set": {"root": True}}]}}
    path = tmp_path / "derived.cdrf"
    path.write_text(json.dumps(raw))
    doc = cdrf.read(path)
    assert doc.space.node_types["Arm"].root and doc.graphs is None
    assert "extends" not in json.loads(cdrf.write(doc))["space"]
    assert cdrf.read(cdrf.write(doc)).hash == doc.hash
    raw["space"]["extends"]["hash"] = "sha256:" + "0" * 64
    with pytest.raises(cdrf.ValidationError, match="source hashes to"):
        path.write_text(json.dumps(raw))
        cdrf.read(path, search=[tmp_path])


def test_derivation_cycles_are_refused(tmp_path):
    raw = {"cdrf": cdrf.VERSION, "space": {"name": "loop", "extends": {
        "name": "loop", "hash": "sha256:" + "0" * 64, "path": "loop.cdrf"}}}
    path = tmp_path / "loop.cdrf"
    path.write_text(json.dumps(raw))
    with pytest.raises(cdrf.ValidationError, match="derivation cycle"):
        cdrf.read(path)


def test_imported_declarations_are_derived_at_their_owner(tmp_path):
    original = source()
    cdrf.save(original, tmp_path / "source.cdrf")
    importer = make({"name": "importer", "imports": {"vendor": {
        "name": original.space.name, "hash": original.hash, "path": "source.cdrf"}}}, base=tmp_path)
    with pytest.raises(cdrf.ValidationError, match="owning Space"):
        cdrf.derive(importer, "custom", [{"target": "node_types", "select": "vendor.Arm", "set": {"root": True}}])


def test_source_relative_imports_and_assets_survive_derivation_and_save(tmp_path):
    import shutil
    src = tmp_path / "src"
    shutil.copytree(FIXTURES / "palm", src)
    palm_source = cdrf.read(src / "palm.cdrf")
    parent = make({"name": "importer", "imports": {"palm": {"name": palm_source.space.name,
        "hash": palm_source.hash, "path": "palm.cdrf"}}}, base=src)
    cdrf.save(parent, src / "importer.cdrf")
    destination = tmp_path / "elsewhere"
    destination.mkdir()
    raw = {"cdrf": cdrf.VERSION, "space": {"name": "derived", "extends": {
        "name": parent.space.name, "hash": parent.hash, "path": "../src/importer.cdrf"}}}
    path = destination / "derived.cdrf"
    path.write_text(json.dumps(raw))
    doc = cdrf.read(path)
    assert cdrf.validate(doc) == []
    moved = tmp_path / "moved"
    moved.mkdir()
    cdrf.save(doc, moved / "importer.cdrf")
    assert cdrf.validate(cdrf.read(moved / "importer.cdrf")) == []
    palm = cdrf.read(src / "palm.cdrf")
    derived = cdrf.derive(palm, "copied")
    exported = destination / "copied.cdrf"
    cdrf.save(derived, exported)
    assert (destination / "meshes/palm.stl").read_bytes() == (src / "meshes/palm.stl").read_bytes()
    assert cdrf.validate(cdrf.read(exported)) == []


@pytest.mark.parametrize("operation", [{"set": {}}, {"target": "node_types", "select": "Arm"},
                                       {"target": "node_types", "select": "Arm", "remove": False}])
def test_python_api_refuses_malformed_override_operations(operation):
    with pytest.raises(cdrf.ValidationError):
        cdrf.derive(source(), "bad", [operation])


def test_partial_pattern_selection_does_not_hide_unknown_names():
    with pytest.raises(cdrf.ValidationError, match="Missing"):
        cdrf.derive(source(), "bad", [{"target": "node_types", "select": ["Arm", "Missing"], "set": {"root": True}}])


def test_import_identity_checks_name_even_when_hash_matches(tmp_path):
    original = source()
    cdrf.save(original, tmp_path / "source.cdrf")
    wrong = make({"name": "importer", "imports": {"vendor": {
        "name": "wrong-name", "hash": original.hash, "path": "source.cdrf"}}}, base=tmp_path)
    assert any(p.pointer == "/space/imports/vendor/name" for p in cdrf.validate(wrong))
