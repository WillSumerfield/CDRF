"""Fixed references validate targets without copying graphs or recursively hashing their contents."""
import copy

import pytest

import cdrf
from cdrf.model import Graph, Node, SpaceRef
from cdrf_testutil import make


def space():
    return {"name": "reference-example", "node_types": {"Part": {}}, "parameters": {
        "selected_part": {"type": "node_type", "value": "Part"},
        "selected_graph": {"type": "graph", "value": "example"}}}


def document():
    doc = make(space())
    graph = Graph(SpaceRef(doc.space.name, doc.hash), nodes={"part": Node("Part")})
    return doc.with_graph("example", graph)


def test_references_round_trip_and_are_not_expression_values():
    doc = document()
    assert cdrf.validate(doc) == []
    back = cdrf.read(cdrf.write(doc))
    assert back == doc
    assert cdrf.resolve(doc).parameters == {}
    assert list(back.graphs) == ["example"]


def test_missing_graph_is_reported_even_without_any_graphs():
    problems = cdrf.validate(make(space()))
    assert any(p.pointer == "/space/parameters/selected_graph/value" and "containing document" in p for p in problems)


def test_reference_target_name_affects_hash_but_graph_contents_do_not():
    doc = document()
    changed = doc.with_graph("example", Graph(SpaceRef(doc.space.name, doc.hash)))
    assert changed.hash == doc.hash
    assert changed.with_parameter("selected_graph", type="graph", value="another").hash != doc.hash


@pytest.mark.parametrize("kind", ["node_type", "graph"])
def test_reference_is_not_graph_overridable(kind):
    doc = document()
    param = "selected_part" if kind == "node_type" else "selected_graph"
    graph = copy.deepcopy(doc.graphs["example"])
    from dataclasses import replace
    doc = doc.with_graph("example", replace(graph, parameters={param: "Part"}))
    assert any("not a value" in p for p in cdrf.validate(doc))


@pytest.mark.parametrize("parameter", [
    {"type": "tree", "value": ["Part"]},
    {"type": "node_type", "default": "Part"},
    {"type": "graph", "value": "example", "default": "example"},
])
def test_legacy_trees_and_free_references_are_refused(parameter):
    s = space()
    s["parameters"]["bad"] = parameter
    with pytest.raises(cdrf.ValidationError):
        make(s)
