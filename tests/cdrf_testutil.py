"""Helpers shared by the cdrf tests (not `conftest`, which the repo's own tests import by name)."""
import copy
import json
from pathlib import Path

import pytest

import cdrf

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"


def make(space: dict, graph: dict = None, base: Path = None) -> cdrf.Document:
    """A document from dicts; the graph's space reference is filled in with the space's real hash."""
    data = {"cdrf": "1.0", "space": copy.deepcopy(space)}
    if graph is not None:
        h = cdrf.space_hash(cdrf.read({"cdrf": "1.0", "space": space}).space)
        data["graph"] = {"space": {"name": space["name"], "hash": h}, **copy.deepcopy(graph)}
    d = cdrf.read(data)
    return d if base is None else cdrf.Document(d.cdrf, d.meta, d.space, d.graph, base)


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
         "edge_types": {"torso_arm": {"parent": "Torso", "parent_port": "s0", "child": "Arm",
                                      "joints": [{"type": "revolute", "driver": "child"}]},
                        "arm_end": {"parent": "Arm", "child": ["Tip", "Pad"]}}}
    s["node_types"]["Torso"].update(extra)
    return s


def arm_graph(end: str):
    return {"nodes": {"t": {"type": "Torso"}, "a": {"type": "Arm"}, "e": {"type": end}},
            "edges": {"a": {"type": "torso_arm", "parent": "t", "child": "a", "parent_port": "s0"},
                      "e": {"type": "arm_end", "parent": "a", "child": "e"}}}


def messages(problems) -> str:
    return "\n".join(problems)


@pytest.fixture
def walker() -> dict:
    return json.loads((ROOT / "examples" / "walker.cdrf").read_text())


@pytest.fixture
def gripper() -> dict:
    return json.loads((ROOT / "examples" / "gripper.cdrf").read_text())
