"""Namespaces preserve qualified identity across expressions, graphs, imports and serialization."""
from dataclasses import replace

import pytest

import cdrf
from cdrf.model import encode
from cdrf_testutil import make


def document():
    space = {"name": "namespace-example", "default_root": "parts.Base", "parameters": {
        "dimensions": [{"length": {"type": "real", "min": 0.1, "max": 1, "default": 0.2}}],
        "selection": [{"base": {"type": "node_type", "value": "parts.Base"}}]},
        "node_types": {"parts": [{
            "Base": {"root": True, "features": {"size": [{"width": {"type": "real", "value": 0.1}}]},
                     "ports": {"attachment": [{"tip": {"xyz": ["${dimensions.length + size.width}", 0, 0]}}]}},
            "Link": {"ports": {"attachment": [{"socket": {}}]}}}]},
        "edge_types": {"connections": [{"rigid": {"parent": "parts.Base", "child": "parts.Link",
            "parent_port": "attachment.tip", "child_port": "attachment.socket"}}]}}
    return make(space, {"nodes": {"assembly": [{"base": {"type": "parts.Base"}, "link": {"type": "parts.Link"}}]},
                       "edges": {"assembly": [{"join": {"type": "connections.rigid", "parent": "assembly.base",
                            "child": "assembly.link", "parent_port": "attachment.tip", "child_port": "attachment.socket"}}]}})


def test_nested_collections_resolve_and_round_trip():
    doc = document()
    assert cdrf.validate(doc) == [] == cdrf.validate(doc, full=False)
    resolved = cdrf.resolve(doc)
    assert resolved.root == "assembly.base"
    assert resolved.nodes["assembly.base"].ports["attachment.tip"].p[0] == pytest.approx(0.3)
    assert resolved.layout().pose["assembly.link"].p[0] == pytest.approx(0.3)
    assert cdrf.read(cdrf.write(doc)).space == doc.space
    assert encode(doc)["space"]["node_types"]["parts"][0]["Base"]["root"] is True


def test_full_paths_and_nested_maps_have_same_identity():
    doc = document()
    flat = cdrf.read(encode(doc, namespaces=False))
    assert flat.hash == doc.hash
    assert flat.space == doc.space


def test_deep_namespaces_and_duplicate_short_names_are_independent():
    doc = make({"name": "deep", "parameters": {"first": [{"nested": [{"x": {"type": "real", "value": 1}}]}],
                                               "second": [{"nested": [{"x": {"type": "real", "value": 2}}]}]}})
    assert list(doc.space.parameters) == ["first.nested.x", "second.nested.x"]
    assert cdrf.validate(doc) == []
    from cdrf import expr
    assert expr.evaluate(expr.parse("first.nested.x + second.nested.x"), {"first.nested.x": 1, "second.nested.x": 2}) == 3


@pytest.mark.parametrize("entries", [[], [{}], [{}, {}], [3], [{"nested": [{}]}]])
def test_namespace_arrays_contain_exactly_one_map(entries):
    with pytest.raises(cdrf.ValidationError):
        make({"name": "bad", "parameters": {"dimensions": entries}})


def test_empty_namespace_is_rejected_without_schema_validation():
    with pytest.raises(cdrf.ValidationError, match="namespace 'dimensions' must contain a declaration"):
        cdrf.read({"cdrf": cdrf.VERSION, "space": {"name": "bad", "parameters": {"dimensions": [{}]}}},
                  schema=False)


def test_empty_collections_and_empty_declarations_remain_valid():
    doc = make({"name": "empty", "parameters": {}, "node_types": {
        "parts": [{"Blank": {}, "Socket": {"ports": {"in": {}}}}]}})
    assert cdrf.validate(doc) == []
    back = cdrf.read(cdrf.write(doc))
    assert set(back.space.node_types) == {"parts.Blank", "parts.Socket"}
    assert "in" in back.space.node_types["parts.Socket"].ports


@pytest.mark.parametrize("parameters", [
    {"a": [{"x": {"type": "real", "value": 1}}], "a.x": {"type": "real", "value": 2}},
    {"a": {"type": "real", "value": 1}, "a.x": {"type": "real", "value": 2}},
    {"old:name": {"type": "real", "value": 1}},
])
def test_collisions_and_old_colon_qualification_are_refused(parameters):
    with pytest.raises(cdrf.ValidationError):
        make({"name": "bad", "parameters": parameters})


def test_imports_keep_source_scope_and_use_full_dot_paths(tmp_path):
    source = document()
    path = tmp_path / "source.cdrf"
    cdrf.save(source, path)
    imported = make({"name": "consumer", "imports": {"vendor": {"name": source.space.name, "hash": source.hash,
            "path": "source.cdrf"}}, "parameters": {"dimensions": [{"length": {"type": "real", "value": 9}}]},
        "default_root": "vendor.parts.Base"}, {"nodes": {"base": {"type": "vendor.parts.Base"}},
            "parameters": {"vendor.dimensions.length": 0.4}}, base=tmp_path)
    assert cdrf.validate(imported) == []
    r = cdrf.resolve(imported)
    assert r.nodes["base"].ports["attachment.tip"].p[0] == pytest.approx(0.5)
    bad = replace(imported, space=replace(imported.space, node_types={"vendor.local": source.space.node_types["parts.Link"]}))
    assert any("collides with an import namespace" in p for p in cdrf.validate(bad))


def test_graph_names_and_shared_features_accept_namespaces():
    doc = document()
    base = doc.space.node_types["parts.Base"]
    from cdrf.model import Feature
    doc = doc.with_node_type("parts.Base", replace(base, features={"size.width": Feature("real", default=0.1, min=0, max=1, shared=True)}))
    graph = replace(doc.graphs["g"], shared={"parts.Base": {"size.width": 0.4}})
    doc = doc.with_graph("assemblies.small", graph).with_graph("g", None)
    assert cdrf.validate(doc) == []
    back = cdrf.read(cdrf.write(doc))
    assert list(back.graphs) == ["assemblies.small"]
    assert cdrf.resolve(back).nodes["assembly.base"].features["size.width"] == 0.4


def test_only_actual_expression_name_clashes_are_rejected():
    doc = document().with_parameter("parent.size.width", type="real", value=1)
    assert any("ambiguous expression name 'parent.size.width'" in p for p in cdrf.validate(doc))
    assert cdrf.validate(document().with_parameter("parent.other", type="real", value=1)) == []


def test_errors_point_into_the_original_namespace_containers():
    raw = encode(document())
    raw["space"]["node_types"]["parts"][0]["Base"]["features"]["size"][0]["width"]["value"] = -1
    raw["space"]["node_types"]["parts"][0]["Base"]["features"]["size"][0]["width"]["min"] = 0
    doc = cdrf.read(raw)
    assert any(p.pointer == "/space/node_types/parts/0/Base/features/size/0/width" for p in cdrf.validate(doc))
    doc = document()
    raw = encode(doc)
    raw["graphs"]["g"]["edges"]["assembly"][0]["join"]["child_port"] = "missing"
    bad = cdrf.read(raw)
    expected = "/graphs/g/edges/assembly/0/join/child_port"
    assert any(p.pointer == expected for p in cdrf.validate(bad, full=False))
    with pytest.raises(cdrf.ValidationError) as error:
        cdrf.resolve(bad)
    assert any(p.pointer == expected for p in error.value.problems)


def test_nonvalue_references_do_not_shadow_expression_values():
    from dataclasses import replace
    from cdrf.model import Feature
    doc = document()
    base = doc.space.node_types["parts.Base"]
    doc = doc.with_node_type("parts.Base", replace(base, features={**base.features,
        "selection.base": Feature("real", value=1)}))
    assert cdrf.validate(doc) == []


def test_writing_interleaved_paths_preserves_declaration_order():
    raw = {"cdrf": cdrf.VERSION, "space": {"name": "order", "node_types": {"Part": {"ports": {
        "attachment.left": {}, "middle": {}, "attachment.right": {}}}}}}
    doc = cdrf.read(raw)
    back = cdrf.read(cdrf.write(doc))
    assert list(back.space.node_types["Part"].ports) == ["attachment.left", "middle", "attachment.right"]
    assert back.hash == doc.hash
