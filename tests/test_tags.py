"""Type tags select within their owning Space and survive resolution and conversion without changing physics."""
import copy

import pytest

import cdrf
from cdrf.convert import mjcf, urdf, vsim
from cdrf.model import encode
from cdrf_testutil import coupled, make, messages


def tagged_data():
    data = encode(coupled([(0, 1, 1, 0)]), namespaces=False)
    space = data["space"]
    space["node_types"]["Base"]["tags"] = ["root"]
    space["node_types"]["Link"]["tags"] = ["motor", "sensor"]
    for edge in space["edge_types"].values():
        edge["tags"] = ["joint"]
    space["hyperedge_types"]["H0"]["tags"] = ["coupling"]
    space["parameters"] = {"motor": {"type": "group", "value": ["Base"]}}
    return data


def document(data):
    graph = copy.deepcopy(data["graphs"]["g"])
    graph.pop("space")
    return make(data["space"], graph)


@pytest.mark.parametrize("collection,name", [("node_types", "Link"), ("edge_types", "j0"),
                                           ("hyperedge_types", "H0")])
@pytest.mark.parametrize("tags", [["motor", "motor"], [""], ["bad tag"], ["bad-tag"], ["a.b"], ["#motor"],
                                  ["motor\n"], ["mötör"], [3], [True], None, "motor"])
def test_invalid_tag_declarations_are_rejected(collection, name, tags):
    data = tagged_data()
    data["space"][collection][name]["tags"] = tags
    with pytest.raises(cdrf.ValidationError):
        document(data)


def test_type_tags_round_trip_and_match_all_kinds_without_group_collisions():
    doc = document(tagged_data())
    assert cdrf.validate(doc) == []
    assert cdrf.read(cdrf.write(doc)).space == doc.space
    registry = cdrf.load(doc.space, None)
    for pattern, kind, expected in [("#motor", "node", {"Link"}), ("@motor", "node", {"Base"}),
                                    (["#motor", "#sensor"], "node", {"Link"}),
                                    ("#joint", "edge", {"j0", "j1"}), ("#coupling", "hyperedge", {"H0"})]:
        assert registry.match(registry.root, pattern, kind, "/test") == expected
    assert registry.problems == []
    assert registry.match(registry.root, "#motor", "edge", "/test") == set()
    assert any("matches no edge type" in p for p in registry.problems)


@pytest.mark.parametrize("pattern", ["#Motor", "#missing", "#unknown.motor"])
def test_missing_and_case_mismatched_tags_fail_as_type_patterns(pattern):
    data = tagged_data()
    data["space"]["constraints"] = [{"expr": f"len(graph.nodes({pattern!r})) <= 3"}]
    assert "matches no node type" in messages(cdrf.validate(document(data)))


def test_tag_patterns_work_for_ends_members_groups_collision_and_counts():
    data = tagged_data()
    space = data["space"]
    for edge in space["edge_types"].values():
        edge.update(parent="#root", child="#motor")
    space["hyperedge_types"]["H0"]["members"] = {"r0": {"edge": "#joint"}, "r1": {"edge": "#joint"}}
    space["parameters"]["counted"] = {"type": "group", "value": ["#motor", "#sensor"]}
    space["collision"] = {"exclude": [["#root", "#motor"]]}
    space["constraints"] = [{"expr": 'len(graph.nodes("@counted")) == 2'}]
    doc = document(data)
    assert cdrf.validate(doc) == [] == cdrf.validate(doc, full=False)
    resolved = cdrf.resolve(doc)
    assert frozenset(("base", "l0")) in resolved.collision.excluded
    space["constraints"][0]["expr"] = 'len(graph.nodes("@counted")) <= 1'
    assert "is false" in messages(cdrf.validate(document(data)))


def test_tagged_node_members_and_no_matching_graph_instances():
    data = tagged_data()
    data["space"]["node_types"]["Unused"] = {"tags": ["unused"]}
    data["space"]["constraints"] = [{"expr": 'len(graph.nodes("#unused")) == 0'}]
    data["space"]["hyperedge_types"]["H0"] = {
        "kind": "spatial_tendon", "members": {"r0": {"node": "#motor"}, "r1": {"node": "#motor"}},
        "route": [{"site": "r0.tip"}, {"site": "r1.tip"}], "tags": ["cord"]}
    data["space"]["node_types"]["Link"]["sites"] = {"tip": {}}
    data["graphs"]["g"]["hyperedges"]["h0"]["members"] = {"r0": "l0", "r1": "l1"}
    assert cdrf.validate(document(data)) == []


def test_tag_order_empty_defaults_and_membership_identity():
    data = tagged_data()
    original = document(data)
    data["space"]["node_types"]["Link"]["tags"].reverse()
    assert document(data).hash == original.hash
    data["space"]["node_types"]["Link"]["tags"].append("other")
    assert document(data).hash != original.hash
    for collection in ("node_types", "edge_types", "hyperedge_types"):
        for declaration in data["space"][collection].values():
            declaration.pop("tags", None)
    no_tags = document(data)
    for collection in ("node_types", "edge_types", "hyperedge_types"):
        for declaration in data["space"][collection].values():
            declaration["tags"] = []
    assert document(data).hash == no_tags.hash


def test_local_namespaces_do_not_scope_tags_and_imports_do(tmp_path):
    inner = make({"name": "inner", "node_types": {"nested": [{"Motor": {"tags": ["motor"]}}]}})
    cdrf.save(inner, tmp_path / "inner.cdrf")
    middle = make({"name": "middle", "imports": {"nested": [{"inner": {
        "name": inner.space.name, "hash": inner.hash, "path": "inner.cdrf"}}]},
        "node_types": {"parts": [{"Motor": {"tags": ["motor"]}}]},
        "parameters": {"own": {"type": "group", "value": ["#motor"]}}}, base=tmp_path)
    cdrf.save(middle, tmp_path / "middle.cdrf")
    doc = make({"name": "root", "imports": {"vendor": {
        "name": middle.space.name, "hash": middle.hash, "path": "middle.cdrf"}},
        "node_types": {"local": [{"Motor": {"tags": ["motor"]}}]},
        "parameters": {"all_motors": {"type": "group", "value": ["#motor", "#vendor.motor",
                                                                   "#vendor.nested.inner.motor"]}}},
        {"nodes": {"a": {"type": "local.Motor"}, "b": {"type": "vendor.parts.Motor"},
                   "c": {"type": "vendor.nested.inner.nested.Motor"}}}, base=tmp_path)
    assert cdrf.validate(doc) == []
    registry = cdrf.load(doc.space, doc.base)
    for selector, expected in [("#motor", {"local.Motor"}), ("#vendor.motor", {"vendor.parts.Motor"}),
        ("#vendor.nested.inner.motor", {"vendor.nested.inner.nested.Motor"}),
        ("@vendor.own", {"vendor.parts.Motor"}),
        ("@all_motors", {"local.Motor", "vendor.parts.Motor", "vendor.nested.inner.nested.Motor"})]:
        assert registry.match(registry.root, selector, "node", "/test") == expected
    tags = {name: element.tags for name, element in cdrf.resolve(doc).nodes.items()}
    assert tags == {"a": frozenset(["motor"]), "b": frozenset(["vendor.motor"]),
                    "c": frozenset(["vendor.nested.inner.motor"])}


def test_ordered_overrides_retag_replace_and_remove_without_mutating_source():
    source = document(tagged_data())
    derived = cdrf.derive(source, "retagged", [
        {"target": "node_types", "select": "#motor", "set": {"tags": ["actuator"]}},
        {"target": "node_types", "select": "#actuator", "set": {"description": "retagged"}},
        {"target": "edge_types", "select": "#joint", "set": {"tags": None}},
        {"target": "hyperedge_types", "select": "#coupling", "set": {"tags": []}}])
    assert derived.space.node_types["Link"].tags == ["actuator"]
    assert derived.space.node_types["Link"].description == "retagged"
    assert derived.space.edge_types["j0"].tags is None
    assert derived.space.hyperedge_types["H0"].tags == []
    assert source.space.node_types["Link"].tags == ["motor", "sensor"]
    with pytest.raises(cdrf.ValidationError, match="matches no"):
        cdrf.derive(source, "bad", [
            {"target": "node_types", "select": "#motor", "set": {"tags": []}},
            {"target": "node_types", "select": "#motor", "set": {"description": "gone"}}])


def test_imported_tags_survive_all_resolved_kinds_and_cannot_be_retagged_by_importer(tmp_path):
    source = document(tagged_data())
    cdrf.save(source, tmp_path / "source.cdrf")
    graph = copy.deepcopy(encode(source, namespaces=False)["graphs"]["g"])
    graph.pop("space")
    for kind in ("nodes", "edges", "hyperedges"):
        for element in graph[kind].values():
            element["type"] = "vendor." + element["type"]
    doc = make({"name": "consumer", "imports": {"vendor": {
        "name": source.space.name, "hash": source.hash, "path": "source.cdrf"}}}, graph, base=tmp_path)
    resolved = cdrf.resolve(doc)
    assert resolved.nodes["l0"].tags == {"vendor.motor", "vendor.sensor"}
    assert resolved.edges["e0"].tags == {"vendor.joint"}
    assert resolved.hyperedges["h0"].tags == {"vendor.coupling"}
    for converter in (mjcf, urdf, vsim):
        assert converter.convert(resolved).sidecar["tags"]["nodes"]["l0"] == ["vendor.motor", "vendor.sensor"]
    with pytest.raises(cdrf.ValidationError, match="cannot override imported"):
        cdrf.derive(doc, "bad", [{"target": "node_types", "select": "#vendor.motor", "set": {"tags": []}}])
    with pytest.raises(cdrf.ValidationError, match="tags select types"):
        cdrf.derive(source, "bad", [{"target": "parameters", "select": "#motor", "set": {"description": "bad"}}])


def test_resolved_tags_are_immutable_and_survive_batch_rows():
    doc = document(tagged_data())
    doc = doc.with_graph("another", doc.graphs["g"])
    batch = cdrf.resolve_many(doc)
    for resolved in batch:
        for kind, name, expected in [("nodes", "l0", {"motor", "sensor"}), ("edges", "e0", {"joint"}),
                                      ("hyperedges", "h0", {"coupling"})]:
            tags = getattr(resolved, kind)[name].tags
            assert isinstance(tags, frozenset) and tags == expected


@pytest.mark.parametrize("kind", ["nodes", "edges", "hyperedges"])
def test_graph_elements_cannot_override_tags(kind):
    data = tagged_data()
    next(iter(data["graphs"]["g"][kind].values()))["tags"] = ["instance"]
    with pytest.raises(cdrf.ValidationError):
        document(data)


@pytest.mark.parametrize("converter", [mjcf, urdf, vsim], ids=lambda module: module.TARGET)
def test_sidecars_separate_kind_collisions_and_preserve_merged_nodes(converter, tmp_path):
    data = tagged_data()
    graph = data["graphs"]["g"]
    graph["nodes"]["same"] = graph["nodes"].pop("l0")
    graph["edges"]["same"] = graph["edges"].pop("e0")
    graph["edges"]["same"]["child"] = "same"
    graph["hyperedges"]["same"] = graph["hyperedges"].pop("h0")
    graph["hyperedges"]["same"]["members"]["r0"] = "same"
    data["space"]["node_types"]["Tip"] = {"tags": ["fingertip"], "ports": {"in": {}}}
    data["space"]["edge_types"]["rigid"] = {
        "parent": "Link", "child": "Tip", "parent_port": "out", "child_port": "in"}
    data["space"]["node_types"]["Link"].setdefault("ports", {})["out"] = {}
    graph["nodes"]["tip"] = {"type": "Tip"}
    graph["edges"]["rigid"] = {"type": "rigid", "parent": "same", "child": "tip",
                                 "parent_port": "out", "child_port": "in"}
    tagged = converter.convert(document(data))
    assert tagged.link_of["tip"] == tagged.link_of["same"]
    metadata = tagged.sidecar["tags"]
    assert metadata["nodes"]["same"] == ["motor", "sensor"]
    assert metadata["edges"]["same"] == ["joint"]
    assert metadata["hyperedges"]["same"] == ["coupling"]
    assert metadata["nodes"]["tip"] == ["fingertip"]
    if converter is vsim:
        renamed = converter.convert(document(data), names=lambda kind, name: "export_" + name)
        assert renamed.sidecar["tags"] == metadata
    path = converter.save(tagged, tmp_path / (converter.TARGET + ".xml"))
    import json
    assert json.loads(path.with_suffix(path.suffix + ".json").read_text())["tags"] == metadata
    for collection in ("node_types", "edge_types", "hyperedge_types"):
        for declaration in data["space"][collection].values():
            declaration.pop("tags", None)
    untagged = converter.convert(document(data))
    assert tagged.xml == untagged.xml
    assert "tags" not in untagged.sidecar


@pytest.mark.parametrize("converter", [mjcf, urdf, vsim], ids=lambda module: module.TARGET)
def test_tags_are_preserved_in_strict_conversion(converter):
    data = tagged_data()
    for edge in data["space"]["edge_types"].values():
        for joint in edge.get("joints", []):
            (joint.get("dynamics") or {}).pop("armature", None)
    body = converter.convert(document(data), strict=True)
    assert body.sidecar["tags"]["nodes"]["l0"] == ["motor", "sensor"]
