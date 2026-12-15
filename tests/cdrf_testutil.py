"""Helpers shared by the cdrf tests (not `conftest`, which the repo's own tests import by name)."""
import copy
import json
from pathlib import Path

import pytest

import cdrf

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"


def make(space: dict, graph: dict = None, base: Path = None) -> cdrf.CDRF:
    """A document from dicts, its graph named `g`; the graph's space reference is filled in with the space's real hash."""
    data = {"cdrf": cdrf.VERSION, "space": copy.deepcopy(space)}
    if graph is not None:
        h = cdrf.space_hash(cdrf.read({"cdrf": cdrf.VERSION, "space": space}).space)
        data["graphs"] = {"g": {"space": {"name": space["name"], "hash": h}, **copy.deepcopy(graph)}}
    d = cdrf.read(data)
    return d if base is None else cdrf.CDRF(d.cdrf, d.meta, d.space, d.graphs, base)


def arm_space(**extra):
    """A torso with one jointed arm; the arm takes a rigid tip (no body) or a sensed pad."""
    cyl = {"frame": {"xyz": [0.025, 0, 0], "rpy": [0, 1.5707963267948966, 0]},
           "cylinder": {"radius": 0.006, "length": 0.05}, "density": 1000}
    s = {"name": "t/arm",
         "node_types": {
             "Torso": {"ports": {"s0": {"xyz": [0.02, 0, 0]}},
                       "body": {"collision": [{"sphere": {"radius": 0.02}, "density": 1000}]}},
             "Arm": {"ports": {"in": {}, "out": {"xyz": [0.05, 0, 0]}}, "body": {"collision": [cyl]},
                     "drives": {"main": {"control": "torque", "gear": 2, "effort": 3, "velocity": 4,
                                         "action_range": [-1, 1], "axis": [0, 0, 1], "limit": [-1, 1]}}},
             "Tip": {"ports": {"in": {}}, "sites": {"touch": {"xyz": [0.01, 0, 0], "sensor": {"kind": "touch"}}}},
             "Pad": {"ports": {"in": {}}, "sites": {"touch": {"sensor": {"kind": "touch"}}},
                     "body": {"collision": [{"box": {"size": [0.01, 0.01, 0.002]}, "density": 500}]}}},
         "edge_types": {"torso_arm": {"child_port": "in", "parent": "Torso", "parent_port": "s0", "child": "Arm",
                                      "joints": [{"type": "revolute", "driver": "child"}]},
                        "arm_end": {"parent_port": "out", "child_port": "in", "parent": "Arm", "child": ["Tip", "Pad"]}}}
    s["node_types"]["Torso"].update(extra)
    return s


def arm_graph(end: str):
    return {"nodes": {"t": {"type": "Torso"}, "a": {"type": "Arm"}, "e": {"type": end}},
            "edges": {"a": {"child_port": "in", "type": "torso_arm", "parent": "t", "child": "a", "parent_port": "s0"},
                      "e": {"parent_port": "out", "child_port": "in", "type": "arm_end", "parent": "a", "child": "e"}}}


def messages(problems) -> str:
    return "\n".join(problems)


@pytest.fixture
def walker() -> dict:
    return json.loads((ROOT / "examples" / "walker.cdrf").read_text())


@pytest.fixture
def gripper() -> dict:
    return json.loads((ROOT / "examples" / "gripper.cdrf").read_text())


def coupled(couplings, joints=({}, {}), serial: bool = False, fixed: dict = None, **drive):
    """A welded base with joints side by side (a joint moves no other except through a coupling), no shapes touching.

    - `couplings`: `(leader, follower, ratio, offset)` each, joints by index; hyperedge `h<i>`.
    - `joints`: each joint's fields (`None` leaves one out), over a passive revolute one with limits ±3 and 0.01
      armature and damping. Joint `i` is `e<i>/0`.
    - `serial`: put the joints in series on one edge instead: joint `i` is `e0/<i>`.
    - `fixed`: a fixed tendon `t`: its fields, with `coefs` a list of `(joint, coef)` in place of `joints`.
    - `drive`: the links' torque drive `main`'s fields, for joints with `driver: "child"`.
    """
    full = [{k: x for k, x in {"type": "revolute", "axis": [0, 1, 0], "driver": "none", "limit": [-3, 3],
             "dynamics": {"armature": 0.01, "damping": 0.01}, **j}.items() if x is not None} for j in joints]
    edges = [full] if serial else [[j] for j in full]
    at = (lambda i: {"member": "r0", "index": i}) if serial else (lambda i: {"member": f"r{i}"})
    members = {f"r{i}": {"edge": f"j{i}"} for i in range(len(edges))}
    inertia = {"inertia": {"ixx": 1e-3, "iyy": 1e-3, "izz": 1e-3}}
    space = {
        "name": "t/coupled",
        "node_types": {
            "Base": {"features": {"anchor": {"type": "anchor", "value": "weld", "values": {"weld": {"joints": []}}}},
                     "ports": {f"s{i}": {"xyz": [0, 0.1 * (i + 1), 0]} for i in range(len(edges))},
                     "body": {"inertial": {"mass": 0.1, **inertia}}},
            "Link": {"ports": {"in": {}}, "body": {"inertial": {"mass": 0.1, **inertia}},
                     "drives": {"main": {"control": "torque", **drive}}}},
        "edge_types": {f"j{i}": {"child_port": "in", "parent": "Base", "parent_port": f"s{i}", "child": "Link", "joints": js}
                       for i, js in enumerate(edges)},
        "hyperedge_types": {f"H{k}": {"kind": "coupling", "members": members, "joints": [at(a), at(b)],
                                      "ratio": ratio, "offset": offset}
                            for k, (a, b, ratio, offset) in enumerate(couplings)}}
    roles = {f"r{i}": f"e{i}" for i in range(len(edges))}
    hyperedges = {f"h{k}": {"type": f"H{k}", "members": roles} for k in range(len(couplings))}
    if fixed is not None:
        fixed = dict(fixed)
        coefs = fixed.pop("coefs")
        space["hyperedge_types"]["T"] = {"kind": "fixed_tendon", "members": members, **fixed,
                                         "joints": [{**at(i), "coef": c} for i, c in coefs]}
        hyperedges["t"] = {"type": "T", "members": roles}
    return make(space, {
        "nodes": {"base": {"type": "Base"}, **{f"l{i}": {"type": "Link"} for i in range(len(edges))}},
        "edges": {f"e{i}": {"child_port": "in", "type": f"j{i}", "parent": "base", "parent_port": f"s{i}", "child": f"l{i}"}
                  for i in range(len(edges))},
        "hyperedges": hyperedges})


def step(conv, doc, torque=(), start=(), ctrl=(), seconds=0.4, coast=0.0):
    """Step `doc` in MuJoCo without gravity. Returns each joint's position and the fastest any joint moved.

    - `torque`, `start`: joint name → the torque (or force) held on it, its first position.
    - `ctrl`: actuator name → the control held on it.
    - `coast`: seconds to step on afterwards without `torque`. URDF holds no stiffness for a coupling, and MuJoCo's
      default one lags while a torque acts.
    """
    import mujoco
    m = mujoco.MjModel.from_xml_string(conv.convert(doc).xml)
    m.opt.gravity[:] = 0
    m.opt.timestep = 0.001
    d = mujoco.MjData(m)
    names = [m.joint(i).name for i in range(m.njnt)]
    for n, q in dict(start).items():
        d.joint(n).qpos[0] = q
    for n, t in dict(torque).items():
        d.joint(n).qfrc_applied[0] = t
    for n, c in dict(ctrl).items():
        d.actuator(n).ctrl[0] = c
    fastest = 0.0
    for i in range(round((seconds + coast) / m.opt.timestep)):
        if i == round(seconds / m.opt.timestep):
            d.qfrc_applied[:] = 0
        mujoco.mj_step(m, d)
        fastest = max(fastest, abs(d.qvel).max())
    assert not any(w.number for w in d.warning)
    return {n: d.joint(n).qpos[0] for n in names}, fastest
