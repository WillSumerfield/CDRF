"""Space defaults select existing eligible nodes and agree across validation paths."""
import pytest

import cdrf
from cdrf_testutil import make


def space(**fields):
    return {"name": "root-selection", "default_root": "Base", "node_types": {
        "Base": {"root": True}, "Other": {"root": True}, "Part": {}}, **fields}


def test_default_selects_unique_existing_node_without_mutation():
    doc = make(space(), {"nodes": {"first": {"type": "Part"}, "base": {"type": "Base"}}})
    assert cdrf.validate(doc) == [] == cdrf.validate(doc, full=False)
    assert cdrf.resolve(doc).root == "base"
    assert cdrf.resolve(doc).layout().bases == ["base", "first"]
    assert doc.graphs["g"].root is None


@pytest.mark.parametrize("nodes,count", [({}, 0), ({"a": {"type": "Base"}, "b": {"type": "Base"}}, 2)])
def test_missing_or_ambiguous_default_requires_explicit_root(nodes, count):
    doc = make(space(), {"nodes": nodes})
    for full in (True, False):
        problems = cdrf.validate(doc, full=full)
        assert any(f"matches {count} nodes" in p and p.pointer == "/graphs/g/root" for p in problems)


def test_explicit_root_takes_precedence_and_must_be_eligible():
    nodes = {"a": {"type": "Base"}, "b": {"type": "Base"}, "c": {"type": "Other"}, "p": {"type": "Part"}}
    doc = make(space(), {"root": "c", "nodes": nodes})
    assert cdrf.validate(doc) == []
    assert cdrf.resolve(doc).root == "c"
    for full in (True, False):
        assert any("not of a root type" in p for p in cdrf.validate(make(space(), {"root": "p", "nodes": nodes}), full=full))


@pytest.mark.parametrize("default,expected", [("Missing", "no node type"), ("Part", "root: true")])
def test_space_default_requires_eligible_type(default, expected):
    problems = cdrf.validate(make(space(default_root=default)))
    assert any(p.pointer == "/space/default_root" and expected in p for p in problems)


def test_no_default_keeps_layout_fallback_and_default_affects_hash():
    s = space()
    doc = make(s, {"nodes": {"part": {"type": "Part"}, "base": {"type": "Base"}}})
    del s["default_root"]
    fallback = make(s, {"nodes": {"part": {"type": "Part"}, "base": {"type": "Base"}}})
    assert fallback.hash != doc.hash
    assert cdrf.resolve(fallback).root is None
    assert cdrf.resolve(fallback).layout().bases[0] == "part"
