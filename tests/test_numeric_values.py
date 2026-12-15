"""Numeric lists define feature domains across declarations, graph values and derived Spaces."""
import copy

import pytest

import cdrf
from cdrf_testutil import make, messages, walker  # noqa: F401 (fixture)


@pytest.mark.parametrize("kind", ["real", "integer"])
@pytest.mark.parametrize("key", ["value", "default"])
@pytest.mark.parametrize("values", [[1], [1, 3, 7], [1.0, 3.0]])
def test_numeric_lists_round_trip(kind, key, values):
    doc = make({"name": "choices", "parameters": {
        "choice": {"type": kind, "values": values, key: 1}}})
    assert cdrf.validate(doc) == []
    restored = cdrf.read(cdrf.write(doc))
    assert restored.space.parameters["choice"].values == values
    assert restored.hash == doc.hash


@pytest.mark.parametrize("kind", ["real", "integer"])
@pytest.mark.parametrize("values", [[], [1, 1.0], [True], ["1"], [None], {}, ["${1}"]])
def test_invalid_numeric_lists_are_rejected(kind, values):
    with pytest.raises(cdrf.ValidationError):
        make({"name": "choices", "parameters": {
            "choice": {"type": kind, "values": values, "default": 1}}})


def test_integer_list_rejects_fraction_but_real_accepts_it():
    feature = {"type": "real", "values": [0.5, 1], "default": 0.5}
    assert cdrf.validate(make({"name": "choices", "parameters": {"choice": feature}})) == []
    feature["type"] = "integer"
    feature["default"] = 1
    with pytest.raises(cdrf.ValidationError):
        make({"name": "choices", "parameters": {"choice": feature}})


@pytest.mark.parametrize("kind", ["real", "integer"])
@pytest.mark.parametrize("bounds", [{"min": 0}, {"max": 2}, {"min": 0, "max": 2}])
def test_numeric_list_cannot_coexist_with_any_bound(kind, bounds):
    with pytest.raises(cdrf.ValidationError):
        make({"name": "choices", "parameters": {
            "choice": {"type": kind, "values": [1], "default": 1, **bounds}}})


@pytest.mark.parametrize("kind", ["real", "integer"])
@pytest.mark.parametrize("key", ["value", "default"])
def test_declaration_value_must_be_listed(kind, key):
    doc = make({"name": "choices", "parameters": {
        "choice": {"type": kind, "values": [1, 3], key: 2}}})
    assert "not one of" in messages(cdrf.validate(doc))


@pytest.mark.parametrize("location", ["parameter", "node", "edge", "hyperedge", "shared"])
@pytest.mark.parametrize("kind", ["real", "integer"])
def test_graph_values_checked_everywhere(walker, location, kind):
    space = walker["space"]
    graph = copy.deepcopy(next(iter(walker["graphs"].values())))
    graph.pop("space")
    feature = {"type": kind, "values": [1, 3], "default": 1}
    if location == "parameter":
        space["parameters"]["choice"] = feature
        given = graph.setdefault("parameters", {})
    elif location == "shared":
        feature["shared"] = True
        space["node_types"]["Knee"]["features"]["choice"] = feature
        given = graph.setdefault("shared", {}).setdefault("Knee", {})
    elif location == "hyperedge":
        space.setdefault("hyperedge_types", {})["tie"] = {
            "kind": "coupling", "members": {"a": {"edge": "torso_knee"}, "b": {"edge": "torso_knee"}},
            "features": {"choice": feature}, "joints": [{"member": "a"}, {"member": "b"}], "ratio": 1}
        graph.setdefault("hyperedges", {})["tie"] = {
            "type": "tie", "members": {"a": "e0", "b": "e3"}, "features": {}}
        given = graph["hyperedges"]["tie"]["features"]
    else:
        collection, identifier = ("nodes", "l0") if location == "node" else ("edges", "e0")
        type_collection = "node_types" if location == "node" else "edge_types"
        element = graph[collection][identifier]
        space[type_collection][element["type"]].setdefault("features", {})["choice"] = feature
        given = element.setdefault("features", {})
    given["choice"] = 3
    doc = make(space, graph)
    assert cdrf.validate(doc) == []
    cdrf.resolve(doc, "g")
    cdrf.resolve_many(doc)
    given["choice"] = 2
    doc = make(space, graph)
    assert "not one of" in messages(cdrf.validate(doc))
    for resolve in (cdrf.resolve, cdrf.resolve_many):
        with pytest.raises(cdrf.ValidationError, match="not one of"):
            resolve(doc)


def test_real_membership_has_no_tolerance():
    doc = make({"name": "choices", "parameters": {
        "choice": {"type": "real", "values": [0.3], "default": 0.1 + 0.2}}})
    assert "not one of" in messages(cdrf.validate(doc))


def test_derived_space_can_switch_domains_and_replace_lists():
    source = make({"name": "range", "parameters": {
        "choice": {"type": "real", "min": 0, "max": 4, "default": 1}}})
    with pytest.raises(cdrf.ValidationError):
        cdrf.derive(source, "mixed", [{"target": "parameters", "select": "choice", "set": {"values": [1, 3]}}])
    listed = cdrf.derive(source, "listed", [{"target": "parameters", "select": "choice", "set": {
        "min": None, "max": None, "values": [1, 3]}}])
    assert cdrf.validate(listed) == []
    replaced = cdrf.derive(listed, "replaced", [{"target": "parameters", "select": "choice", "set": {
        "values": [1]}}])
    assert replaced.space.parameters["choice"].values == [1]
    ranged = cdrf.derive(listed, "ranged", [{"target": "parameters", "select": "choice", "set": {
        "values": None, "min": 0, "max": 4}}])
    assert cdrf.validate(ranged) == []
    assert ranged.space.parameters["choice"].values is None
