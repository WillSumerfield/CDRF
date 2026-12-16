"""Counts and tree depths use the ordinary graph expression API in CDRF 4."""
import pytest

import cdrf
from cdrf_testutil import make


def document(expression):
    return make({"name": "count-example", "node_types": {"Root": {"root": True}, "Part": {}, "Cap": {}},
        "parameters": {"counted": {"type": "group", "value": ["Part", "Cap"]}},
        "constraints": [{"expr": expression}]}, {"root": "base", "nodes": {
            "base": {"type": "Root"}, "a": {"type": "Part"}, "b": {"type": "Cap"}}})


def test_counts_all_nodes_without_root_or_cap_exclusions():
    assert any("is false" in p for p in cdrf.validate(document('len(graph.nodes()) <= 2')))


@pytest.mark.parametrize("pattern,count", [("Part", 1), ("@counted", 2), ("re:.*", 3)])
def test_counts_pattern_or_group_selection(pattern, count):
    assert cdrf.validate(document(f'len(graph.nodes({pattern!r})) == {count}')) == []
    assert any("is false" in p for p in cdrf.validate(document(f'len(graph.nodes({pattern!r})) >= {count + 1}')))


def test_unknown_declared_selection_is_an_error():
    assert any("matches no" in p for p in cdrf.validate(document('len(graph.nodes("Missing")) <= 3')))


@pytest.mark.parametrize("constraint", [{"kind": "node_count", "max": 3}, {"kind": "tree_depth", "max": 2}])
def test_old_structural_forms_are_rejected(constraint):
    with pytest.raises(cdrf.ValidationError):
        make({"name": "old", "constraints": [constraint]})


def test_constraints_change_space_identity():
    assert document('len(graph.nodes()) <= 3').hash != document('len(graph.nodes()) <= 4').hash


def tree_document(depth=2, *, edges=None, nodes=None, root="r"):
    space = {"name": "depth-example", "node_types": {"Part": {"root": True, "ports": {"a": {}, "b": {}, "c": {}}}},
         "edge_types": {"join": {"parent": "Part", "child": "Part", "parent_port": "re:.*", "child_port": "re:.*"}},
         "constraints": [{"expr": f"graph.depth() <= {depth}"}]}
    return make(space, {"root": root, "nodes": nodes if nodes is not None else {n: {"type": "Part"} for n in ("r", "a", "b")},
                   "edges": edges if edges is not None else {
                       "a": {"type": "join", "parent": "r", "child": "a", "parent_port": "a", "child_port": "a"},
                       "b": {"type": "join", "parent": "a", "child": "b", "parent_port": "b", "child_port": "a"}}})


def test_depth_is_attachment_edge_distance_from_selected_root():
    assert cdrf.validate(tree_document()) == []
    assert any("is false" in p for p in cdrf.validate(tree_document(1)))
    assert cdrf.validate(tree_document(1, root="a")) == []


def test_cycles_and_disconnected_graphs_are_invalid_only_when_tree_queries_run():
    from dataclasses import replace
    for doc in [tree_document(edges={}), tree_document(edges={
        "self": {"type": "join", "parent": "r", "child": "r", "parent_port": "a", "child_port": "b"}})]:
        assert any("connected acyclic" in p for p in cdrf.validate(doc))
        assert cdrf.validate(cdrf.edit.with_space(doc, replace(doc.space, constraints=None))) == []


def test_single_root_has_zero_depth_and_empty_graph_cannot_be_rooted():
    assert cdrf.validate(tree_document(0, nodes={"r": {"type": "Part"}}, edges={})) == []
    assert any("nonempty" in p for p in cdrf.validate(make({"name": "empty", "constraints": [{"expr": "graph.depth() <= 1"}]}, {})))


def test_tree_depth_ignores_coupling_hyperedges():
    from pathlib import Path
    import json
    raw = json.loads((Path(__file__).parents[1] / "examples/gripper.cdrf").read_text())
    raw["space"].setdefault("constraints", []).append({"expr": "graph.depth() <= 100"})
    doc = cdrf.read(raw)
    doc = cdrf.edit.with_space(doc, doc.space)
    from dataclasses import replace
    doc = replace(doc, graphs={name: replace(g, space=replace(g.space, hash=doc.hash)) for name, g in doc.graphs.items()})
    assert cdrf.validate(doc) == []
