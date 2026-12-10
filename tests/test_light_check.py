"""`validate(full=False)`: the structural rules alone, pointing where the full check points."""
import copy
import time

import pytest

import cdrf
from cdrf_testutil import make, walker  # noqa: F401 (fixture)


def edited(walker, edit):
    w = copy.deepcopy(walker)
    edit(w["graphs"]["walker"], w["space"])
    g = w["graphs"]["walker"]
    g.pop("space")
    return make(w["space"], g)


CASES = {
    "unknown node type": lambda g, s: g["nodes"]["l1"].update(type="Nope"),
    "missing port": lambda g, s: g["edges"]["e1"].update(parent_port="tip"),
    "port used twice": lambda g, s: g["edges"]["e4"].update(parent="l1", child="f1"),
    "wrong child type": lambda g, s: g["edges"]["e1"].update(child="f0"),
    "unknown edge end": lambda g, s: g["edges"]["e1"].update(child="ghost"),
    "where false": lambda g, s: (s["edge_types"]["knee_foot"].update(where="child.pattern == 'plain'",
                                                                     child="Foot/Ball"),
                                 g["nodes"]["f0"].update(type="Foot/Ball")),
    "torso not a torso type": lambda g, s: g.update(torso="l0"),
}


@pytest.mark.parametrize("case", list(CASES))
def test_flags_what_the_full_check_flags(walker, case):
    doc = edited(walker, CASES[case])
    light = cdrf.validate(doc, full=False)
    full = cdrf.validate(doc)
    assert light, case
    assert {p.pointer for p in light} <= {p.pointer for p in full}, (light, full)


def test_a_valid_graph_passes(walker):
    doc = cdrf.read(walker)
    assert cdrf.validate(doc, full=False) == [] == cdrf.validate(doc)


def test_skips_values(walker):
    doc = edited(walker, lambda g, s: g["nodes"]["l0"]["features"].update(length=5))
    assert cdrf.validate(doc, full=False) == [] and cdrf.validate(doc)


def test_faster_than_resolving(walker):
    w = copy.deepcopy(walker)
    w["graphs"] = {f"w{i}": copy.deepcopy(w["graphs"]["walker"]) for i in range(200)}
    doc = cdrf.read(w)
    cdrf.validate(doc), cdrf.validate(doc, full=False)
    t = time.perf_counter()
    cdrf.validate(doc, full=False)
    light = time.perf_counter() - t
    t = time.perf_counter()
    cdrf.validate(doc)
    assert light < (time.perf_counter() - t) / 3
