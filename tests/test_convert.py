"""What the tree converters report (SPEC §11.4), and the contact and collisions they write."""
import hashlib
import xml.etree.ElementTree as ET

import pytest

import cdrf
from cdrf.convert import mjcf, urdf, vsim
from cdrf_testutil import arm_graph, arm_space, make

ALL = pytest.mark.parametrize("conv", [vsim, mjcf, urdf], ids=lambda c: c.TARGET)
WELD = {"anchor": {"type": "anchor", "value": "weld", "values": {"weld": {"joints": []}}}}


def _arm(end="Tip", torso=None, arm=None, edge=None, rigid=None, shape=None, **extra):
    """The test arm with fields merged into its types, `shape` into the arm's collision shape."""
    s = arm_space(**(torso or {}))
    s["node_types"]["Arm"].update(arm or {})
    s["node_types"]["Arm"]["body"]["collision"][0].update(shape or {})
    s["edge_types"]["torso_arm"].update(edge or {})
    s["edge_types"]["arm_end"].update(rigid or {})
    return make({**s, **extra}, arm_graph(end))


def _notes(b, element, action="dropped") -> str:
    return "\n".join(r["what"] for r in b.sidecar["report"] if r["element"] == element and r["action"] == action)


SHAPE = "nodes/a/body/collision/0"


@ALL
def test_compliance_is_reported_on_rigid_and_jointed_edges(conv):
    c = {"compliance": {"stiffness": [1] * 6}}
    b = conv.convert(_arm(edge=c, rigid=c))
    assert _notes(b, "edges/a/compliance") == _notes(b, "edges/e/compliance") == "compliance"


@ALL
def test_drives_on_their_own_node_are_reported(conv):
    drives = {**arm_space()["node_types"]["Arm"]["drives"],
              "pad": {"control": "adhesion", "adhesion": {"force": 1}},
              "jet": {"control": "torque", "transmission": {"site": "tip"}}}
    b = conv.convert(_arm(arm={"drives": drives, "sites": {"tip": {}}}))
    assert "adhesion" in _notes(b, "nodes/a/drives/pad") and "site" in _notes(b, "nodes/a/drives/jet")
    assert not _notes(b, "nodes/a/drives/main")


@ALL
def test_a_start_position_is_reported_unless_zero(conv):
    joint = {"type": "revolute", "driver": "child"}
    anchor = {"anchor": {"type": "anchor", "value": "rail", "values": {"rail": {"joints": [
        {"type": "prismatic", "axis": [1, 0, 0], "driver": "none", "initial": 0.2}]}}}}
    b = conv.convert(_arm(torso={"features": anchor}, edge={"joints": [{**joint, "initial": 0.5}]}))
    assert "0.5" in _notes(b, "joints/a/0") and "0.2" in _notes(b, "joints/t.anchor/0")
    assert "initial" not in _notes(conv.convert(_arm(edge={"joints": [{**joint, "initial": 0}]})), "joints/a/0")


@ALL
def test_unstated_contact_numbers_are_reported_as_defaults(conv):
    what = _notes(conv.convert(_arm()), SHAPE, "default")
    for k in ("sliding", "torsional", "rolling", "restitution", "stiffness", "damping"):
        assert k in what
    full = {"friction": {"dynamic": 0.5, "torsional": 0.01, "rolling": 0.001}, "restitution": 0.1,
            "contact": {"stiffness": 100, "damping": 5}}
    assert not _notes(conv.convert(_arm(shape=full)), SHAPE, "default")


@ALL
def test_contact_with_one_field_converts(conv):
    b = conv.convert(_arm(shape={"contact": {"stiffness": 100}}))
    assert "contact damping" in _notes(b, SHAPE, "default")
    if conv is mjcf:
        assert "solref" not in b.xml and "stiffness" in _notes(b, SHAPE)
    if conv is urdf:
        gz = ET.fromstring(b.xml).find("gazebo[@reference='a']")
        assert gz.find("kp").text == "100.0" and gz.find("kd") is None


@ALL
def test_collide_across_a_joint_is_reported(conv):
    assert _notes(conv.convert(_arm(edge={"collide": True})), "collision/a-t") == "collisions between a and t"
    assert not _notes(conv.convert(_arm()), "collision/a-t")
    with pytest.raises(cdrf.ValidationError, match="collisions between"):
        conv.convert(_arm(edge={"collide": True}), strict=True)


@ALL
def test_collide_that_the_rules_exclude_is_no_loss(conv):
    b = conv.convert(_arm(edge={"collide": True}, collision={"exclude": [["Torso", "Arm"]]}))
    assert not _notes(b, "collision/a-t")


@ALL
def test_a_part_merged_into_a_joined_link_is_reported(conv):
    """The tip's body merges into the arm, so it can't hit the torso, which it isn't joined to."""
    s = arm_space()
    s["node_types"]["Tip"] = {"ports": {"in": {}}, "body": {"collision": [{"sphere": {"radius": 0.01},
                                                                             "density": 500}]}}
    b = conv.convert(make(s, arm_graph("Tip")))
    assert _notes(b, "collision/a-t") == "collisions between e and t"
    assert not _notes(b, "collision/a-a")  # parts that can't move relative to each other
    s["edge_types"]["arm_end"]["collide"] = True
    assert _notes(conv.convert(make(s, arm_graph("Tip"))), "collision/a-a") == "collisions between a and e"


def test_vsim_reports_effort_and_velocity_on_a_joint_with_no_limit():
    b = vsim.convert(_arm(edge={"joints": [{"type": "continuous", "driver": "child"}]}))
    what = _notes(b, "joints/a/0")
    assert "effort" in what and "velocity" in what
    assert not _notes(vsim.convert(_arm()), "joints/a/0")


@pytest.mark.parametrize("friction, want", [
    ({"torsional": 0.01}, "1.0 0.01 0.0001"), ({"rolling": 0.002}, "1.0 0.005 0.002"),
    ({"static": 0.7}, "0.7 0.005 0.0001"), ({"dynamic": 0.5, "torsional": 0, "rolling": 0}, "0.5 0.0 0.0")])
def test_mjcf_writes_any_stated_friction(friction, want):
    g = ET.fromstring(mjcf.convert(_arm(shape={"friction": friction})).xml).find(".//geom[@name='a.collision0']")
    assert g.get("friction") == want


def test_urdf_reports_the_friction_gazebo_cannot_hold():
    fr = {"static": 0.6, "dynamic": 0.5, "torsional": 0.01, "rolling": 0.001}
    what = _notes(urdf.convert(_arm(shape={"friction": fr})), SHAPE)
    assert "torsional" in what and "rolling" in what and "dynamic" in what
    assert not _notes(urdf.convert(_arm(shape={"friction": {"static": 0.5, "dynamic": 0.5}})), SHAPE)


def test_urdf_reports_a_shape_that_takes_anothers_friction():
    s = arm_space()
    col = s["node_types"]["Arm"]["body"]["collision"]
    col.append({"sphere": {"radius": 0.01}, "density": 500, "friction": {"static": 0.7}})
    b = urdf.convert(make(s, arm_graph("Tip")))
    assert "friction differs" in _notes(b, "links/a", "emulated")
    assert ET.fromstring(b.xml).find("gazebo[@reference='a']/mu1").text == "0.7"


def test_urdf_reports_a_meshs_convex(tmp_path):
    trimesh = pytest.importorskip("trimesh")
    trimesh.creation.box((0.02, 0.02, 0.02)).export(tmp_path / "cube.stl")
    s = arm_space()
    s["node_types"]["Pad"]["body"]["collision"] = [{"mesh": {"path": "cube.stl"}, "density": 500}]
    s["assets"] = {"cube.stl": "sha256:" + hashlib.sha256((tmp_path / "cube.stl").read_bytes()).hexdigest()}
    b = urdf.convert(make(s, arm_graph("Pad"), base=tmp_path))
    assert "mesh convex 'hull'" in _notes(b, "nodes/e/body/collision/0")


@pytest.mark.parametrize("weld", [False, True])
@pytest.mark.parametrize("collide", [False, True])
@pytest.mark.parametrize("double", [False, True])
def test_mujoco_collides_what_the_report_says(weld, collide, double, tmp_path):
    """The torso (grown to overlap) touches the arm exactly when `collide` is true and nothing is reported lost."""
    mujoco = pytest.importorskip("mujoco")
    j = {"type": "revolute", "driver": "child"}
    torso = {"body": {"collision": [{"sphere": {"radius": 0.04}, "density": 1000}]},
             **({"features": WELD} if weld else {})}
    b = mjcf.convert(_arm(end="Pad", torso=torso, edge={
        "collide": collide, "joints": [{**j, "axis": [0, 1, 0]}, j] if double else [j]}))
    m = mujoco.MjModel.from_xml_path(str(mjcf.save(b, tmp_path / "r.xml")))
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    hits = {frozenset((m.geom(c.geom1).name, m.geom(c.geom2).name)) for c in d.contact}
    touching = frozenset(("t.collision0", "a.collision0")) in hits
    assert touching == (collide and not _notes(b, "collision/a-t"))
    assert touching == (collide and (weld or double))  # MuJoCo skips only a free or jointed body's own child
