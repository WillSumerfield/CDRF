"""The JSON resolver reproduces the XML prototype's numbers on the same three robots.

`fixtures/prototype_golden.json` was dumped from the prototype resolver (commit 0e187c9) before it was deleted;
the `.cdrf` fixtures are those robots rewritten in CDRF 1.0.
"""
import json
import math
from pathlib import Path

import pytest

import cdrf

F = Path(__file__).parent / "fixtures"
GOLDEN = json.loads((F / "prototype_golden.json").read_text())
FILES = {"chain": F / "chain.cdrf", "fourbar": F / "fourbar.cdrf", "palm": F / "palm" / "robot.cdrf"}


def close(a, b, tol=1e-12):
    a, b = list(a), list(b)
    return len(a) == len(b) and all(
        close(x, y, tol) if isinstance(x, (list, tuple)) else math.isclose(x, y, rel_tol=1e-9, abs_tol=tol)
        for x, y in zip(a, b))


def tf_close(t, g):
    return close(t.R, g["R"]) and close(t.p, g["p"])


def size(s):
    d = s.dims
    return {"box": lambda: d["size"], "sphere": lambda: (d["radius"],), "mesh": lambda: d["scale"]}.get(
        s.kind, lambda: (d["radius"], d["length"]))()


@pytest.mark.parametrize("name", list(FILES))
def test_matches_prototype(name):
    g = GOLDEN[name]
    r = cdrf.resolve(cdrf.read(FILES[name]))
    lay = r.layout()
    assert lay.order == g["order"]
    assert lay.cycles == [f"e{i}" for i in g["leftover"]]
    for nid, gn in g["nodes"].items():
        n = r.nodes[nid]
        assert tf_close(lay.pose[nid], gn["pose"]), nid
        assert set(n.ports) == set(gn["ports"]) and all(tf_close(n.ports[p], gn["ports"][p]) for p in n.ports)
        if gn["body"] is None:
            assert n.body is None
            continue
        for mine, theirs in ((n.body.collision, gn["body"]["collision"]), (n.body.visual, gn["body"]["visual"])):
            if not theirs:  # the prototype drew nothing; 1.0 draws the collision shapes
                continue
            assert [s.kind for s in mine] == [s["kind"] for s in theirs]
            assert all(close(size(s), t["size"]) and tf_close(s.frame, t["frame"]) for s, t in zip(mine, theirs))
        gi = gn["body"]["inertial"]
        if gi["density"] is not None:
            assert all(s.density == gi["density"] for s in n.body.collision)
            assert not n.body.explicit
        else:
            m = n.body.mass
            assert n.body.explicit and math.isclose(m.mass, gi["mass"])
            assert close(m.com, gi["com"]) and close(m.inertia, gi["inertia"], 1e-15)
    for index, ge in g["edges"].items():
        e = r.edges[f"e{index}"]
        assert (e.parent, e.child) == (ge["parent"], ge["child"]) and tf_close(e.mate, ge["mate"])
        assert len(e.joints) == len(ge["joints"])
        for j, gj in zip(e.joints, ge["joints"]):
            assert j.type == gj["type"] and close(j.axis, gj["axis"])
            assert (j.driver is None) == (gj["driver"] == "none")
            assert (j.limit is None and gj["limit"] == [None, None]) or close(j.limit, gj["limit"])
            assert all(j.dynamics[k] == gj["dynamics"].get(k, 0.0) for k in j.dynamics)
            assert j.initial == gj["initial"]
