"""Graph-size limits are Space validity rules with explicit counting scope."""
import pytest

import cdrf
from cdrf_testutil import make


def document(constraint, nodes=None):
    return make({"name": "count-example", "node_types": {"Root": {"root": True}, "Part": {}, "Cap": {}},
        "parameters": {"counted": {"type": "group", "value": ["Part", "Cap"]}},
        "constraints": [constraint]}, {"root": "base", "nodes": {
            "base": {"type": "Root"}, "a": {"type": "Part"}, "b": {"type": "Cap"}} if nodes is None else nodes})


def test_counts_all_nodes_without_special_root_or_cap_exclusions():
    doc = document({"kind": "node_count", "max": 2})
    assert any("node count 3" in p for p in cdrf.validate(doc))


@pytest.mark.parametrize("types,count", [("Part", 1), ("@counted", 2), ("re:.*", 3)])
def test_counts_pattern_or_group_selection(types, count):
    assert cdrf.validate(document({"kind": "node_count", "types": types, "min": count, "max": count})) == []
    assert any("node count" in p for p in cdrf.validate(document({"kind": "node_count", "types": types, "min": count + 1})))


def test_empty_selection_and_reversed_bounds_are_invalid_spaces():
    assert any("matches no" in p for p in cdrf.validate(document({"kind": "node_count", "types": "Missing", "max": 3})))
    assert any("minimum" in p for p in cdrf.validate(document({"kind": "node_count", "min": 3, "max": 2})))


@pytest.mark.parametrize("constraint", [{"kind": "node_count"}, {"kind": "node_count", "max": -1},
                                       {"kind": "node_count", "max": 1.5}])
def test_bounds_must_be_nonnegative_integers(constraint):
    with pytest.raises(cdrf.ValidationError):
        document(constraint)


def test_count_constraints_change_space_identity():
    assert document({"kind": "node_count", "max": 3}).hash != document({"kind": "node_count", "max": 4}).hash


def tree_document(depth=2, *, edges=None, nodes=None, root="r"):
    s = {"name": "depth-example", "node_types": {"Part": {"root": True, "ports": {"a": {}, "b": {}, "c": {}}}},
         "edge_types": {"join": {"parent": "Part", "child": "Part", "parent_port": "re:.*", "child_port": "re:.*"}},
         "constraints": [{"kind": "tree_depth", "max": depth}]}
    return make(s, {"root": root, "nodes": nodes or {n: {"type": "Part"} for n in ("r", "a", "b")},
                   "edges": edges if edges is not None else {
                       "a": {"type": "join", "parent": "r", "child": "a", "parent_port": "a", "child_port": "a"},
                       "b": {"type": "join", "parent": "a", "child": "b", "parent_port": "b", "child_port": "a"}}})


def test_depth_is_attachment_edge_distance_from_selected_root():
    assert cdrf.validate(tree_document()) == []
    assert any("tree depth 2" in p for p in cdrf.validate(tree_document(1)))
    assert cdrf.validate(tree_document(1, root="a")) == []


def test_cycles_and_disconnected_graphs_are_invalid_only_when_constrained():
    from dataclasses import replace
    docs = [tree_document(edges={}), tree_document(edges={
        "self": {"type": "join", "parent": "r", "child": "r", "parent_port": "a", "child_port": "b"}})]
    for doc in docs:
        assert any("connected, acyclic" in p for p in cdrf.validate(doc))
        unconstrained = replace(doc, space=replace(doc.space, constraints=None))
        unconstrained = cdrf.edit.with_space(doc, unconstrained.space)
        assert cdrf.validate(unconstrained) == []


def test_single_root_has_zero_depth_and_empty_graph_cannot_be_a_rooted_tree():
    assert cdrf.validate(tree_document(0, nodes={"r": {"type": "Part"}}, edges={})) == []
    assert any("tree depth" in p for p in cdrf.validate(make({"name": "empty", "constraints": [
        {"kind": "tree_depth", "max": 1}]}, {})))


def test_tree_depth_ignores_coupling_hyperedges():
    from dataclasses import replace
    from pathlib import Path
    import json
    raw = json.loads((Path(__file__).parents[1] / "examples/gripper.cdrf").read_text())
    raw["space"].setdefault("constraints", []).append({"kind": "tree_depth", "max": 100})
    doc = cdrf.read(raw)
    doc = cdrf.edit.with_space(doc, doc.space)
    doc = replace(doc, graphs={name: replace(g, space=replace(g.space, hash=doc.hash)) for name, g in doc.graphs.items()})
    assert cdrf.validate(doc) == []
