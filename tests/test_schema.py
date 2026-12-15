"""The JSON Schema accepts the examples and refuses each kind of structural mistake."""
import copy
import json
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "src" / "cdrf" / "schema" / "cdrf.schema.json").read_text())
V = jsonschema.Draft202012Validator(SCHEMA)
WALKER = json.loads((ROOT / "examples" / "walker.cdrf").read_text())
GRIPPER = json.loads((ROOT / "examples" / "gripper.cdrf").read_text())


def test_schema_is_valid_2020_12():
    jsonschema.Draft202012Validator.check_schema(SCHEMA)


@pytest.mark.parametrize("name", ["walker", "gripper"])
def test_examples_validate(name):
    doc = json.loads((ROOT / "examples" / f"{name}.cdrf").read_text())
    assert [e.message for e in V.iter_errors(doc)] == []


def _knee(d):
    return d["space"]["node_types"]["Knee"]


BAD = {
    "unknown key": (WALKER, lambda d: _knee(d).__setitem__("drivez", {})),
    "rpy and quat": (WALKER, lambda d: d["space"]["node_types"]["Torso"]["ports"]["slot0"].__setitem__("quat", [0, 0, 0, 1])),
    "two geometries": (WALKER, lambda d: d["space"]["node_types"]["Foot/Ball"]["body"]["collision"][0]
                       .__setitem__("box", {"size": [1, 1, 1]})),
    "value and default": (WALKER, lambda d: _knee(d)["features"]["length"].__setitem__("value", 0.03)),
    "shared fixed feature": (WALKER, lambda d: _knee(d)["features"].__setitem__("k", {"type": "real", "value": 1,
                                                                                      "shared": True})),
    "enum without values": (WALKER, lambda d: d["space"]["node_types"]["Foot/Ball"]["features"]["pattern"].pop("values")),
    "muscle without block": (WALKER, lambda d: _knee(d)["drives"]["main"].__setitem__("control", "muscle")),
    "edge driver self": (WALKER, lambda d: d["space"]["edge_types"]["knee_knee"]["joints"][0].__setitem__("driver", "self")),
    "spherical with axis": (WALKER, lambda d: d["space"]["edge_types"]["knee_knee"]["joints"][0]
                            .update(type="spherical", axis=[0, 1, 0])),
    "passive without axis": (GRIPPER, lambda d: d["space"]["edge_types"]["proximal_distal"]["joints"][0].pop("axis")),
    "driven universal without axes": (WALKER, lambda d: d["space"]["edge_types"]["knee_knee"]["joints"][0]
                                      .update(type="universal")),
    "restitution above 1": (WALKER, lambda d: d["space"]["materials"]["plastic"].update(restitution=1.5)),
    "coupling with coef": (GRIPPER, lambda d: d["space"]["hyperedge_types"]["curl"]["joints"][0].__setitem__("coef", 1)),
    "rigid and deformable": (GRIPPER, lambda d: d["space"]["node_types"]["Pad"]["body"].__setitem__("collision", [])),
    "wrong version": (WALKER, lambda d: d.__setitem__("cdrf", "1.0")),
    "previous format version": (WALKER, lambda d: d.__setitem__("cdrf", "2.0")),
    "asset outside dir": (WALKER, lambda d: d["space"].__setitem__("assets", {"../x.stl": "sha256:" + "0" * 64})),
    "edge without child": (WALKER, lambda d: d["graphs"]["walker"]["edges"]["e0"].pop("child")),
    "edge without parent port": (WALKER, lambda d: d["graphs"]["walker"]["edges"]["e0"].pop("parent_port")),
    "edge without child port": (WALKER, lambda d: d["graphs"]["walker"]["edges"]["e0"].pop("child_port")),
    "edge type without parent selector": (WALKER, lambda d: d["space"]["edge_types"]["torso_knee"].pop("parent_port")),
    "edge type without child selector": (WALKER, lambda d: d["space"]["edge_types"]["torso_knee"].pop("child_port")),
    "graph without space ref": (WALKER, lambda d: d["graphs"]["walker"].pop("space")),
}


@pytest.mark.parametrize("case", list(BAD))
def test_schema_refuses(case):
    doc, mutate = BAD[case]
    doc = copy.deepcopy(doc)
    mutate(doc)
    assert list(V.iter_errors(doc))
