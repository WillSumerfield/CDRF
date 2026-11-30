"""The URDF converter (SPEC §11.7): links, joints, stages, the world link, extension tags and the sidecar."""
import xml.etree.ElementTree as ET

import pytest

import cdrf
from cdrf.convert import urdf
from cdrf_testutil import FIXTURES, ROOT, arm_graph, arm_space, make

RAIL = {"anchor": {"type": "anchor", "value": "rail",
                   "values": {"rail": {"joints": [
                       {"type": "prismatic", "axis": [1, 0, 0], "driver": "none"},
                       {"type": "continuous", "axis": [0, 0, 1], "driver": "none"}]}}},
        "urdf:stage_mass": {"type": "real", "value": 0.01},
        "urdf:stage_inertia": {"type": "real", "value": 1e-6}}


def _notes(b) -> list[str]:
    return [r["what"] for r in b.sidecar["report"]]


def test_a_jointed_arm_on_a_floating_base():
    b = urdf.convert(make(arm_space(), arm_graph("Tip")))
    assert b.name == "t" and not b.fixed
    assert b.joints == {"a/0": ("t", "a")} and b.gears == {"a/0": 2.0} and b.sensors == {"e.touch": "a"}
    root = ET.fromstring(b.xml)
    assert root.find("link[@name='world']") is None  # the loader's fixed/floating flag decides
    j = root.find("joint[@name='a/0']")
    assert j.get("type") == "revolute" and j.find("origin").get("xyz") == "0.02 0.0 0.0"
    assert j.find("limit").attrib == {"lower": "-1.0", "upper": "1.0", "effort": "3.0", "velocity": "4.0"}
    assert root.find("transmission/actuator/mechanicalReduction").text == "2.0"
    gz = root.find("gazebo[@reference='a']")
    assert gz.find("selfCollide").text == "true"
    assert gz.find("sensor").get("type") == "contact"
    assert [c.text for c in gz.findall("sensor/contact/collision")] == ["a.collision0"]
    assert root.find("mujoco/compiler").get("fusestatic") == "false"
    assert "the action range; URDF has none" in _notes(b)


def test_stiffness_goes_to_gazebo_and_armature_is_reported():
    s = arm_space()
    s["node_types"]["Arm"]["drives"]["main"]["dynamics"] = {"stiffness": 0.5, "damping": 0.1, "armature": 1e-4}
    b = urdf.convert(make(s, arm_graph("Tip")))
    root = ET.fromstring(b.xml)
    assert root.find("joint[@name='a/0']/dynamics").attrib == {"damping": "0.1", "friction": "0.0"}
    assert root.find("gazebo[@reference='a/0']/springStiffness").text == "0.5"
    assert "armature; URDF has none" in _notes(b)


def test_a_capsule_is_a_cylinder_and_two_spheres():
    s = arm_space()
    cyl = s["node_types"]["Arm"]["body"]["collision"][0]
    cyl["capsule"] = cyl.pop("cylinder")
    b = urdf.convert(make(s, arm_graph("Tip")))
    geoms = [c.find("geometry")[0].tag for c in ET.fromstring(b.xml).findall("link[@name='a']/collision")]
    assert geoms == ["cylinder", "sphere", "sphere"]
    assert any(r["action"] == "emulated" and "capsule" in r["what"] for r in b.sidecar["report"])


def test_an_anchor_hangs_on_a_world_link_through_stages():
    b = urdf.convert(make(arm_space(features=RAIL), arm_graph("Tip")))
    assert b.fixed
    assert b.joints["t.anchor/0"] == ("world", "t.anchor/0.stage")
    assert b.joints["t.anchor/1"] == ("t.anchor/0.stage", "t")
    root = ET.fromstring(b.xml)
    assert root.find("link[@name='t.anchor/0.stage']/inertial/mass").get("value") == "0.01"
    assert root.find("joint[@name='t.anchor/1']").get("type") == "continuous"


def test_a_weld_is_a_fixed_joint_to_the_world():
    anchor = {"anchor": {"type": "anchor", "value": "weld", "values": {"weld": {"joints": []}}}}
    b = urdf.convert(make(arm_space(features=anchor), arm_graph("Tip")))
    assert b.joints["t.anchor"] == ("world", "t")


def test_a_cycle_is_refused_naming_its_edge():
    with pytest.raises(cdrf.ValidationError, match="e3"):
        urdf.convert(cdrf.read(FIXTURES / "fourbar.cdrf"))


def test_sidecar_and_save(tmp_path):
    b = urdf.convert(cdrf.read(FIXTURES / "palm" / "robot.cdrf"))
    assert b.sidecar["target"] == "urdf" and set(b.assets) == {"meshes/palm.stl"}
    path = urdf.save(b, tmp_path / "robot.urdf")
    assert (tmp_path / "meshes" / "palm.stl").is_file() and (tmp_path / "robot.urdf.json").is_file()
    assert 'filename="meshes/palm.stl"' in path.read_text()


@pytest.mark.parametrize("path", [FIXTURES / "chain.cdrf", FIXTURES / "palm" / "robot.cdrf",
                                  ROOT / "examples" / "walker.cdrf"], ids=lambda p: p.name)
def test_fixtures_load_in_mujoco(path, tmp_path):
    mujoco = pytest.importorskip("mujoco")
    b = urdf.convert(cdrf.read(path))
    root = ET.fromstring(b.xml)
    names = {l.get("name") for l in root.findall("link")}
    for j in root.findall("joint"):  # not a transmission's
        assert j.find("parent").get("link") in names and j.find("child").get("link") in names
    m = mujoco.MjModel.from_xml_path(str(urdf.save(b, tmp_path / "robot.urdf")))
    assert m.nbody >= len(names) - (1 if "world" in names else 0)
