"""The MJCF converter (SPEC §11.6): bodies, joints, motors, sites, anchors, exclusions, meshes and the sidecar."""
import hashlib
import xml.etree.ElementTree as ET

import numpy as np
import pytest

import cdrf
from cdrf.convert import mjcf
from cdrf_testutil import FIXTURES, ROOT, arm_graph, arm_space, make

mujoco = pytest.importorskip("mujoco")

RAIL = {"anchor": {"type": "anchor", "value": "rail",
                   "values": {"rail": {"joints": [
                       {"type": "prismatic", "axis": [1, 0, 0], "driver": "none"},
                       {"type": "continuous", "axis": [0, 0, 1], "driver": "none"}]}}},
        "mujoco.stage_mass": {"type": "real", "value": 0.01},
        "mujoco.stage_inertia": {"type": "real", "value": 1e-6}}


def _compile(b, tmp_path):
    m = mujoco.MjModel.from_xml_path(str(mjcf.save(b, tmp_path / "robot.xml")))
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    return m, d


def test_a_jointed_arm_on_a_free_base(tmp_path):
    b = mjcf.convert(make(arm_space(), arm_graph("Tip")))
    assert b.name == "t" and not b.fixed
    assert b.links == {"t": ["t"], "a": ["a", "e"]} and b.joints == {"a/0": "a"}
    assert b.drivers == {"a/0": ("a", "main")} and b.gears == {"a/0": 2.0}
    assert b.sensors == {"e.touch": ("a", "e.touch")}
    root = ET.fromstring(b.xml)
    assert root.find("worldbody/body[@name='t']/freejoint") is not None
    a = root.find(".//body[@name='a']")
    assert a.get("pos") == "0.02 0.0 0.0"
    assert a.find("joint").attrib == {"name": "a/0", "type": "hinge", "pos": "0.0 0.0 0.0", "axis": "0.0 0.0 1.0",
                                      "range": "-1.0 1.0", "actuatorfrcrange": "-3.0 3.0"}
    assert root.find("actuator/motor").attrib == {"name": "a/0", "joint": "a/0", "gear": "2.0",
                                                  "ctrlrange": "-1.0 1.0"}
    assert root.find("sensor/touch").attrib == {"name": "e.touch", "site": "e.touch"}
    assert a.find("geom").get("size") == "0.006 0.025"  # MuJoCo's cylinder size is radius, half length
    assert any(r["what"].startswith("a velocity limit") for r in b.sidecar["report"])

    m, d = _compile(b, tmp_path)
    arm = m.body("a").id
    assert m.body_mass[arm] == pytest.approx(1000 * np.pi * 0.006 ** 2 * 0.05)  # a true cylinder
    assert d.xipos[arm] == pytest.approx([0.045, 0.0, 0.0])
    assert m.site_size[m.site("e.touch").id][0] >= 0.04  # the site holds the arm, so it reads its contacts


@pytest.mark.parametrize("off_diagonal", [{}, {"ixy": 0.1}, {"ixz": 0.1}, {"iyz": 0.1}, {"ixy": 1e-15}])
def test_inertia_representation_preserves_the_tensor(off_diagonal, tmp_path):
    tensor = {"ixx": 2, "iyy": 3, "izz": 4, "ixy": 0, "ixz": 0, "iyz": 0, **off_diagonal}
    s = arm_space()
    s["node_types"]["Torso"]["body"]["inertial"] = {"mass": 1, "inertia": tensor}
    b = mjcf.convert(make(s, arm_graph("Tip")))
    inertial = ET.fromstring(b.xml).find("worldbody/body[@name='t']/inertial")
    attr, absent = ("fullinertia", "diaginertia") if off_diagonal else ("diaginertia", "fullinertia")
    keys = ("ixx", "iyy", "izz", "ixy", "ixz", "iyz") if off_diagonal else ("ixx", "iyy", "izz")
    assert [float(x) for x in inertial.get(attr).split()] == [tensor[k] for k in keys]
    assert inertial.get(absent) is None
    m, _ = _compile(b, tmp_path)
    rotation = np.empty(9)
    mujoco.mju_quat2Mat(rotation, m.body_iquat[m.body("t").id])
    rotation = rotation.reshape(3, 3)
    compiled = rotation @ np.diag(m.body_inertia[m.body("t").id]) @ rotation.T
    expected = np.array([[2, tensor["ixy"], tensor["ixz"]],
                         [tensor["ixy"], 3, tensor["iyz"]],
                         [tensor["ixz"], tensor["iyz"], 4]])
    assert compiled == pytest.approx(expected)


def test_a_sensed_body_is_its_own_body_welded_on():
    b = mjcf.convert(make(arm_space(), arm_graph("Pad")))
    root = ET.fromstring(b.xml)
    e = root.find(".//body[@name='a']/body[@name='e']")
    assert e is not None and e.find("joint") is None


def test_an_anchor_puts_stages_between_world_and_base(tmp_path):
    b = mjcf.convert(make(arm_space(features=RAIL), arm_graph("Tip")))
    assert b.fixed and b.joints["t.anchor/0"] == "t.anchor/0.stage" and b.joints["t.anchor/1"] == "t"
    root = ET.fromstring(b.xml)
    stage = root.find("worldbody/body[@name='t.anchor/0.stage']")
    assert stage.find("inertial").get("mass") == "0.01"
    assert stage.find("body[@name='t']/joint").get("type") == "hinge"
    assert stage.find("body[@name='t']/joint").get("range") is None  # continuous
    m, _ = _compile(b, tmp_path)
    assert m.nu == 1 and m.njnt == 3


def test_serial_joints_get_a_stage_and_an_exclusion():
    s = arm_space()
    s["edge_types"]["torso_arm"]["joints"] = [{"type": "revolute", "driver": "child", "axis": [0, 1, 0]},
                                              {"type": "revolute", "driver": "child"}]
    b = mjcf.convert(make(s, arm_graph("Tip")))
    root = ET.fromstring(b.xml)
    assert root.find(".//body[@name='a/0.stage']/body[@name='a']") is not None
    assert root.find("contact/exclude").attrib == {"body1": "a", "body2": "t"}


def test_an_exclusion_between_non_adjacent_bodies():
    b = mjcf.convert(make({**arm_space(), "collision": {"exclude": [["Torso", "Pad"]]}}, arm_graph("Pad")))
    assert ET.fromstring(b.xml).find("contact/exclude").attrib == {"body1": "e", "body2": "t"}


def test_a_cycle_is_refused_naming_its_edge():
    with pytest.raises(cdrf.ValidationError, match="e3"):
        mjcf.convert(cdrf.read(FIXTURES / "fourbar.cdrf"))


def test_strict_refuses_what_is_dropped():
    doc = cdrf.read(ROOT / "examples" / "gripper.cdrf")
    assert any(r["action"] == "dropped" for r in mjcf.convert(doc).sidecar["report"])
    with pytest.raises(cdrf.ValidationError, match="compliance"):
        mjcf.convert(doc, strict=True)


def test_save_copies_meshes_and_writes_ascii_stl_binary(tmp_path):
    import trimesh
    src = tmp_path / "src"
    (src / "meshes").mkdir(parents=True)
    trimesh.creation.box((0.02, 0.02, 0.02)).export(src / "meshes" / "cube.stl", file_type="stl_ascii")
    s = arm_space()
    s["node_types"]["Pad"]["body"]["collision"] = [{"mesh": {"path": "meshes/cube.stl"}, "density": 500}]
    digest = hashlib.sha256((src / "meshes" / "cube.stl").read_bytes()).hexdigest()
    s["assets"] = {"meshes/cube.stl": f"sha256:{digest}"}
    b = mjcf.convert(make(s, arm_graph("Pad"), base=src))
    assert b.assets == {"meshes/cube.stl": (src / "meshes" / "cube.stl").resolve()}
    out = tmp_path / "out"
    m, _ = _compile(b, out)
    assert (out / "meshes" / "cube.stl").read_bytes()[:5] != b"solid"
    assert m.nmesh == 1 and (out / "robot.xml.json").is_file()


def test_sidecar():
    doc = cdrf.read(FIXTURES / "chain.cdrf")
    b = mjcf.convert(doc)
    assert set(b.sidecar) == {"cdrf", "target", "space", "applied", "user_features", "report"}
    assert b.sidecar["target"] == "mjcf" and b.sidecar["applied"] == {}


@pytest.mark.parametrize("path", [FIXTURES / "chain.cdrf", FIXTURES / "palm" / "robot.cdrf",
                                  ROOT / "examples" / "walker.cdrf"], ids=lambda p: p.name)
def test_fixtures_compile_in_mujoco(path, tmp_path):
    doc = cdrf.read(path)
    r = cdrf.resolve(doc)
    m, _ = _compile(mjcf.convert(r), tmp_path)
    assert m.nbody > 1


def _hip_and_pads():
    """A torso, a two-joint hip, and two rigid plates on the arm."""
    s = arm_space()
    s["node_types"]["Plate"] = {"ports": {"in": {}},
                                "body": {"collision": [{"box": {"size": [0.01, 0.01, 0.002]}, "density": 500}]}}
    s["edge_types"]["torso_arm"]["joints"] = [
        {"type": "revolute", "axis": [1, 0, 0], "limit": [-1, 1], "driver": "none"},
        {"type": "revolute", "driver": "child"}]
    s["node_types"]["Arm"]["ports"]["out2"] = {"xyz": [0.05, 0, 0.01]}
    s["edge_types"]["arm_end"]["child"] = "Plate"
    s["edge_types"]["arm_end2"] = {"child_port": "in", "parent": "Arm", "parent_port": "out2", "child": "Plate"}
    g = arm_graph("Plate")
    g["nodes"]["p"] = {"type": "Plate"}
    g["edges"]["p"] = {"child_port": "in", "type": "arm_end2", "parent": "a", "child": "p", "parent_port": "out2"}
    return make(s, g)


def test_keep_bodies_keeps_rigid_parts_and_puts_both_hip_joints_on_one_body(tmp_path):
    doc = _hip_and_pads()
    merged, kept = mjcf.convert(doc), mjcf.convert(doc, keep_bodies=True)
    assert merged.links["a"] == ["a", "e", "p"] and "a/0.stage" in merged.xml
    assert kept.links == {"t": ["t"], "a": ["a"], "e": ["e"], "p": ["p"]} and ".stage" not in kept.xml
    a = ET.fromstring(kept.xml).find(".//body[@name='a']")
    assert [j.get("name") for j in a.findall("joint")] == ["a/0", "a/1"]
    assert {b.get("name") for b in a.findall("body")} == {"e", "p"}
    m1, d1 = _compile(merged, tmp_path / "m")
    m2, d2 = _compile(kept, tmp_path / "k")
    # the same robot, less the stage's mass
    stage = m1.body("a/0.stage").id
    m_stage, M = m1.body_mass[stage], m1.body_subtreemass[1]
    assert m2.body_subtreemass[1] == pytest.approx(M - m_stage)
    want = (d1.subtree_com[1] * M - d1.xipos[stage] * m_stage) / (M - m_stage)
    assert d2.subtree_com[1] == pytest.approx(want, abs=1e-12)
