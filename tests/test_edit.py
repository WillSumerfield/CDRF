"""Copy-on-write edits and `GraphBuilder`: a new space each edit, graphs re-pointed, caches never stale."""
import json

import pytest

import cdrf
from cdrf.model import Feature
from cdrf_testutil import ROOT, arm_graph, arm_space, make


@pytest.fixture
def doc():
    return cdrf.read(ROOT / "examples" / "walker.cdrf")


def test_an_edit_makes_a_new_space_and_repoints_every_graph(doc):
    doc = doc.with_graph("copy", doc.graphs["walker"])
    old = doc.hash
    new = doc.with_feature("Knee", "length", default=0.06)
    assert new.space is not doc.space and new.hash != old
    assert doc.hash == old and doc.space.node_types["Knee"].features["length"].default == 0.05  # unchanged
    assert {g.space.hash for g in new.graphs.values()} == {new.hash}
    assert cdrf.validate(new) == []
    assert cdrf.resolve(new, "walker").nodes["r0"].features["length"] == pytest.approx(0.06)


def test_parameter_and_setting_edits(doc):
    new = doc.with_parameter("scale", default=1.5).with_setting("mujoco.integrator", "RK4")
    assert new.space.parameters["scale"].default == 1.5 and new.space.settings.mujoco.integrator == "RK4"
    assert cdrf.validate(new) == []
    assert "scale" not in (new.with_parameter("scale", remove=True).space.parameters or {})
    added = doc.with_parameter("gain", type="real", value=2.0)
    assert added.space.parameters["gain"] == Feature("real", value=2.0)
    with pytest.raises(KeyError):
        doc.with_setting("mujoco.nope", 1)


def test_type_edits(doc):
    knee = doc.space.node_types["Knee"]
    new = doc.with_node_type("Knee2", knee)
    assert list(new.space.node_types)[-1] == "Knee2" and new.hash != doc.hash
    assert "Knee2" not in new.with_node_type("Knee2", None).space.node_types
    with pytest.raises(KeyError):
        doc.with_feature("Nope", "length", default=1)


def test_graphs_are_added_and_dropped(doc):
    g = doc.graphs["walker"]
    new = doc.with_graph("b", g).with_graph("walker", None)
    assert list(new.graphs) == ["b"] and list(doc.graphs) == ["walker"]


def test_builder_infers_edge_types_and_matches_a_hand_written_graph():
    want = make(arm_space(root=True), {"root": "t", **arm_graph("Pad")})
    b = cdrf.GraphBuilder(make(arm_space(root=True)))
    b.node("t", "Torso", root=True)
    b.node("a", "Arm")
    b.node("e", "Pad")
    b.edge("t", "a", "s0", "in")
    b.edge("a", "e", "out", "in")
    doc = make(arm_space(root=True)).with_graph("g", b.build())
    assert cdrf.model.encode(doc.graphs["g"]) == cdrf.model.encode(want.graphs["g"])
    assert cdrf.validate(doc) == []


def test_builder_refuses_a_join_no_edge_type_takes():
    b = cdrf.GraphBuilder(make(arm_space(root=True)))
    b.node("t", "Torso")
    b.node("e", "Pad")
    with pytest.raises(cdrf.ValidationError, match="no edge type joins Torso.s0 to Pad.in"):
        b.edge("t", "e", "s0", "in")


def test_writes_and_reads_back(doc, tmp_path):
    new = doc.with_feature("Knee", "length", default=0.06).with_graph("b", doc.graphs["walker"])
    cdrf.save(new, tmp_path / "w.cdrf")
    back = cdrf.read(tmp_path / "w.cdrf")
    assert back.hash == new.hash and list(back.graphs) == ["walker", "b"] and cdrf.validate(back) == []
