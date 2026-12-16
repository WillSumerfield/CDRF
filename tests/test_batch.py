"""`resolve_many`: a batch resolves to what each graph resolves to alone, and reports problems per graph."""
import copy
import dataclasses
import json
import random

import numpy as np
import pytest

import cdrf
from cdrf import expr as X
from cdrf_testutil import ROOT, make


def close(a, b, path="", tol=1e-9):
    """`a` and `b` are the same resolved data: same types and structure, numbers within `tol`."""
    if dataclasses.is_dataclass(a) and not isinstance(a, type):
        assert type(a) is type(b), path
        for f in dataclasses.fields(a):
            close(getattr(a, f.name), getattr(b, f.name), f"{path}.{f.name}", tol)
    elif isinstance(a, dict):
        assert list(a) == list(b), path
        for k in a:
            close(a[k], b[k], f"{path}[{k!r}]", tol)
    elif isinstance(a, (list, tuple)):
        assert type(a) is type(b) and len(a) == len(b), path
        for i, (x, y) in enumerate(zip(a, b)):
            close(x, y, f"{path}[{i}]", tol)
    elif isinstance(a, float) or isinstance(b, float):
        assert isinstance(b, (int, float)) and abs(a - b) <= tol * max(1.0, abs(a)), (path, a, b)
    else:
        assert a == b and type(a) is type(b), (path, a, b)


def walkers(n: int, seed: int = 0, visuals: bool = True) -> cdrf.CDRF:
    """One document of `n` walkers `w0`, `w1`, … with random scale, lengths, radius, anchor and foot pattern.

    - `visuals`: `False` drops every visual shape, so each body's visual shapes are its collision shapes.
    """
    rng = random.Random(seed)
    data = json.loads((ROOT / "examples" / "walker.cdrf").read_text())
    if not visuals:
        for t in data["space"]["node_types"].values():
            for b in [t.get("body"), *(o.get("body") for o in t.get("options", {}).values())]:
                if isinstance(b, dict):
                    b.pop("visual", None)
        from cdrf.hashing import space_hash
        data["graphs"]["walker"]["space"]["hash"] = space_hash(cdrf.read({"cdrf": "4.0", "space": data["space"]}).space)
    out = {}
    for i in range(n):
        g = copy.deepcopy(data["graphs"]["walker"])
        g["parameters"]["scale"] = rng.choice([0.5, 1.0, 1.5])
        g["shared"]["Knee"]["radius"] = rng.uniform(0.004, 0.01)
        g["nodes"]["torso"]["features"]["anchor"] = rng.choice(["free", "planar"])
        for k in ("l0", "l1", "r0"):
            g["nodes"][k]["features"] = {"length": rng.uniform(0.02, 0.08)}  # constraint: length >= 2 * radius
        g["nodes"]["f1"]["features"]["pattern"] = rng.choice(["plain", "spotted"])
        g["edges"]["e3"]["initial"] = [rng.uniform(-1, 1)] if rng.random() < 0.5 else None
        if g["edges"]["e3"]["initial"] is None:
            del g["edges"]["e3"]["initial"]
        out[f"w{i}"] = g
    return cdrf.read({"cdrf": "4.0", "space": data["space"], "graphs": out})


def test_batch_matches_each_graph_alone():
    doc = walkers(40)
    batch = cdrf.resolve_many(doc)
    assert len(batch) == 40
    for i, name in enumerate(doc.graphs):
        close(cdrf.resolve(doc, name), batch[i], f"[{i}]")


def test_batch_with_hyperedges_matches_each_graph_alone():
    rng = random.Random(1)
    data = json.loads((ROOT / "examples" / "gripper.cdrf").read_text())
    graphs = {}
    for i in range(20):
        g = copy.deepcopy(data["graphs"]["gripper"])
        for k, lo, hi in (("p0", 0.02, 0.06), ("p1", 0.02, 0.06), ("d0", 0.015, 0.04), ("d1", 0.015, 0.04)):
            g["nodes"][k]["features"] = {"length": rng.uniform(lo, hi)}
        graphs[f"g{i}"] = g
    doc = cdrf.read({"cdrf": "4.0", "space": data["space"], "graphs": graphs})
    batch = cdrf.resolve_many(doc)
    for i, name in enumerate(graphs):
        close(cdrf.resolve(doc, name), batch[i], f"[{i}]")


def test_values_that_differ_are_per_row_arrays():
    batch = cdrf.resolve_many(walkers(12))
    knees = [g for g in batch.nodes if g.type == "Knee"]
    assert len(knees) == 1 and len(knees[0]) == 36
    out = knees[0].rec.ports["out"]
    assert isinstance(out.p, np.ndarray) and out.p.shape == (36, 3)
    mass = knees[0].rec.body.mass.mass
    assert isinstance(mass, np.ndarray) and mass.shape == (36,)
    assert type(knees[0].rec.ports["in"].p) is tuple  # the same for every row: plain Python


def test_problems_name_their_graph():
    doc = walkers(3)
    w1 = doc.graphs["w1"]
    bad = dataclasses.replace(w1, nodes={**w1.nodes, "l0": cdrf.model.Node("Knee", {"length": 0.5})})
    doc = dataclasses.replace(doc, graphs={**doc.graphs, "w1": bad})
    with pytest.raises(cdrf.ValidationError) as e:
        cdrf.resolve_many(doc)
    msgs = [p.message for p in e.value.problems]
    assert msgs and all(m.startswith("graph 'w1': ") for m in msgs), msgs
    assert all(p.pointer.startswith("/graphs/w1/") for p in e.value.problems)


def test_a_failing_row_fails_alone():
    """A formula that fails on one row reports that row only, and an untaken branch is never evaluated."""
    space = {"name": "t/rows", "node_types": {
        "Seg": {"features": {"k": {"type": "real", "default": 1.0, "min": -1.0, "max": 1.0}},
                "ports": {"in": {}, "out": {"xyz": ['${(sqrt(k) if (k > 0.0) else 0.1)}', 0, 0]}},
                "body": {"collision": [{"sphere": {"radius": "${0.01 / k}"}, "density": 1000}]}},
        "Root": {"ports": {"s": {}}, "root": True}},
        "edge_types": {"r": {"child_port": "in", "parent": "Root", "parent_port": "s", "child": "Seg"}}}
    graph = lambda k: {"root": "r", "nodes": {"r": {"type": "Root"}, "s": {"type": "Seg", "features": {"k": k}}},
                       "edges": {"e": {"child_port": "in", "type": "r", "parent": "r", "child": "s", "parent_port": "s"}}}
    base = make(space, graph(0.25))
    ref = base.graphs["g"].space
    doc = cdrf.read({"cdrf": "4.0", "space": space, "graphs": {
        f"k{i}": {"space": {"name": ref.name, "hash": ref.hash}, **graph(k)} for i, k in enumerate((0.25, -0.5, 1.0))}})
    good = cdrf.resolve_many(doc, ["k0", "k2"])
    assert good[0].nodes["s"].ports["out"].p[0] == pytest.approx(0.5)
    with pytest.raises(cdrf.ValidationError) as e:
        cdrf.resolve_many(doc)
    assert [p.message[:11] for p in e.value.problems] == ["graph 'k1':"]
    assert "must be >= 0" in e.value.problems[0].message


@pytest.mark.parametrize("text", [
    "a / b", '(sqrt(a) if (a > 0.0) else (-a))', "max(a, b, 1)", "clamp(a, 0, 1)", '((a > b) and (b != 0.0))', "((not (a < b)) or (s == 'x'))",
    "(1.0 if (s == 'x') else 2.0)", "atan2(a, b)", 'pow(a, 0.5)', '((b == 0.0) or ((a / b) > 1.0))', '(a if k else b)', "s + 1", '(2.0 if 1.0 else 3.0)',
    "('s' if k else 1.0)"])
def test_evaluate_many_matches_evaluate_row_by_row(text):
    rng = random.Random(0)
    n = 64
    cols = {"a": np.array([rng.choice([-1.5, 0.0, 2.0, 0.5]) for _ in range(n)]),
            "b": np.array([rng.choice([0.0, 1.0, -2.0]) for _ in range(n)]),
            "s": np.array([rng.choice(["x", "y"]) for _ in range(n)]),
            "k": np.array([rng.random() < 0.5 for _ in range(n)])}
    tree = X.parse(text)
    vals, errs = X.evaluate_many(tree, cols, n, text)
    for i in range(n):
        try:
            want = X.evaluate(tree, {k: c[i].item() for k, c in cols.items()}, text)
        except X.ExprError as e:
            assert errs[i].kind == e.kind
            continue
        assert i not in errs
        got = vals[i].item() if isinstance(vals[i], np.generic) else vals[i]
        assert got == want and isinstance(got, bool) == isinstance(want, bool)


def test_a_view_keeps_visual_shapes_that_are_the_collision_shapes():
    batch = cdrf.resolve_many(walkers(3, 1, visuals=False))
    bodies = [(i, n, node.body) for i in range(3) for n, node in batch[i].nodes.items() if node.body is not None]
    assert bodies
    for i, n, b in bodies:
        assert b.visual is b.collision, (i, n)
