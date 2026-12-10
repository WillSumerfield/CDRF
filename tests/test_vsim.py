"""The VSim converter (SPEC §11, §11.5): links, merging, names, anchors, refusals and the sidecar."""
import xml.etree.ElementTree as ET

import pytest

import cdrf
from cdrf.convert import vsim
from cdrf_testutil import FIXTURES, ROOT, arm_graph as _graph, arm_space as _space, make


def test_a_jointed_arm_and_a_bodiless_tip_merged_into_it():
    b = vsim.convert(make(_space(), _graph("Tip")))
    assert b.name == "t" and not b.fixed
    assert b.links == {"t": ["t"], "a": ["a", "e"]} and b.link_of["e"] == "a"
    assert b.joints == {"a/0": ("t", "a")} and b.drivers == {"a/0": ("a", "main")} and b.gears == {"a/0": 2.0}
    link, off, rot = b.sensors["e.touch"]
    assert link == "a" and off == pytest.approx((0.06, 0.0, 0.0)) and rot == pytest.approx((0.0, 0.0, 0.0, 1.0))
    root = ET.fromstring(b.xml)
    j = root.find("joint")
    assert j.find("origin").get("xyz") == "0.02 0.0 0.0" and j.find("axis").get("xyz") == "0.0 0.0 1.0"
    assert j.find("limit").attrib == {"lower": "-1.0", "upper": "1.0", "effort": "3.0", "velocity": "4.0"}
    assert root.find("actuator/motor").attrib == {"name": "a/0", "joint": "a/0", "gear": "2.0",
                                                  "lowLimit": "-1.0", "highLimit": "1.0"}
    cyl = root.find("link[@name='a']/collision/geometry/cylinder")
    assert cyl.attrib == {"length": "0.025", "radius": "0.006"}  # VSim's length is the half length


def test_a_sensed_body_keeps_its_own_link_on_a_fixed_joint_named_after_the_edge():
    b = vsim.convert(make(_space(), _graph("Pad")))
    assert b.links["e"] == ["e"] and b.joints["e"] == ("a", "e")
    root = ET.fromstring(b.xml)
    assert root.find("joint[@name='e']").get("type") == "fixed"
    assert root.find("link[@name='e']/inertial/density").get("value") == "500.0"
    assert b.shapes == {"t": [("t", 0)], "a": [("a", 0)], "e": [("e", 0)]}


def test_an_anchor_pins_a_link_with_stages_between_its_joints():
    anchor = {"anchor": {"type": "anchor", "value": "rail",
                         "values": {"rail": {"joints": [
                             {"type": "prismatic", "axis": [1, 0, 0], "driver": "none"},
                             {"type": "continuous", "axis": [0, 0, 1], "driver": "none"}]}}},
              "vsim:stage_mass": {"type": "real", "value": 0.01},
              "vsim:stage_inertia": {"type": "real", "value": 1e-6}}
    b = vsim.convert(make(_space(features=anchor), _graph("Tip")))
    assert b.fixed
    root = ET.fromstring(b.xml)
    assert root.find("link").get("name") == "t.anchor"  # link 0: what the importer pins
    assert b.joints["t.anchor/0"] == ("t.anchor", "t.anchor/0.stage")
    assert b.joints["t.anchor/1"] == ("t.anchor/0.stage", "t")
    for k in (0, 1):  # unlimited, and passive: no limit, no motor
        assert root.find(f"joint[@name='t.anchor/{k}']/limit") is None
    assert root.find("link[@name='t.anchor']/inertial/mass").get("value") == "0.01"
    # the arm's cylinder is the one emulation: VSim builds it as a capsule
    assert [r["element"] for r in b.sidecar["report"] if r["action"] != "default"] == ["nodes/a/body/collision/0"]


def test_a_weld_pins_the_base_itself():
    anchor = {"anchor": {"type": "anchor", "value": "weld", "values": {"weld": {"joints": []}}}}
    b = vsim.convert(make(_space(features=anchor), _graph("Tip")))
    assert b.fixed and ET.fromstring(b.xml).find("link").get("name") == "t"


def test_a_cycle_is_refused_naming_its_edge():
    with pytest.raises(cdrf.ValidationError, match="e3"):
        vsim.convert(cdrf.read(FIXTURES / "fourbar.cdrf"))


def test_strict_refuses_what_is_dropped():
    doc = cdrf.read(ROOT / "examples" / "gripper.cdrf")
    assert any(r["action"] == "dropped" for r in vsim.convert(doc).sidecar["report"])
    with pytest.raises(cdrf.ValidationError, match="tendon"):
        vsim.convert(doc, strict=True)


def test_sidecar(tmp_path):
    doc = cdrf.read(FIXTURES / "chain.cdrf")
    b = vsim.convert(doc)
    assert set(b.sidecar) == {"cdrf", "target", "space", "applied", "user_features", "report"}
    assert b.sidecar["space"] == {"name": doc.space.name, "hash": cdrf.space_hash(doc.space)}
    path = vsim.save(b, tmp_path / "chain.vsim")
    assert path.read_text().startswith("<robot") and (tmp_path / "chain.vsim.json").is_file()
    vsim.apply(b.sidecar, None, None)
    with pytest.raises(NotImplementedError):
        vsim.apply({"applied": {"materials": {}}}, None, None)


@pytest.mark.parametrize("path", [FIXTURES / "chain.cdrf", FIXTURES / "palm" / "robot.cdrf",
                                  ROOT / "examples" / "walker.cdrf"], ids=lambda p: p.name)
def test_fixtures_convert_to_wellformed_xml(path):
    b = vsim.convert(cdrf.read(path))
    root = ET.fromstring(b.xml)
    names = {l.get("name") for l in root.iter("link")}
    for j in root.iter("joint"):
        assert j.find("parent").get("link") in names and j.find("child").get("link") in names
    assert len(root.findall("link")) == len(root.findall("joint")) + 1


def _world(b):
    """Per link, its frame chained from the XML's joint origins, and its collisions' and joint axes' world frames."""
    from cdrf.frames import Tf, quat_matrix
    root = ET.fromstring(b.xml)

    def tf(o):
        return Tf(quat_matrix(*map(float, o.get("rot").split())), tuple(map(float, o.get("xyz").split())))
    at = {b.name: Tf()} if not b.fixed else {root.find("link").get("name"): Tf()}
    axes = {}
    js = root.findall("joint")
    while len(at) < len(root.findall("link")):
        for j in js:
            p, c = j.find("parent").get("link"), j.find("child").get("link")
            if p in at and c not in at:
                at[c] = at[p] * tf(j.find("origin"))
                if j.find("axis") is not None:
                    axes[j.get("name")] = at[c].rotate(tuple(map(float, j.find("axis").get("xyz").split())))
    shapes = {ln: [at[ln] * tf(c.find("origin")) for c in root.findall(f"link[@name='{ln}']/collision")]
              for ln in at}
    return at, shapes, axes


@pytest.mark.parametrize("example", ["walker", "gripper"])
def test_the_body_reports_every_nodes_layout_pose(example):
    r = cdrf.resolve(cdrf.read(ROOT / "examples" / f"{example}.cdrf"))
    pose = r.layout().pose
    body = vsim.convert(r)
    assert body.pose.keys() == pose.keys() and all(body.pose[n].close(F) for n, F in pose.items())


@pytest.mark.parametrize("example", ["walker", "gripper"])
def test_joint_frames_build_the_same_body_with_links_at_their_ports(example):
    r = cdrf.resolve(cdrf.read(ROOT / "examples" / f"{example}.cdrf"))
    base, joint = vsim.convert(r), vsim.convert(r, frames="joint")
    at_b, shapes_b, axes_b = _world(base)
    at_j, shapes_j, axes_j = _world(joint)
    assert at_j.keys() == at_b.keys()
    for ln, F in at_j.items():
        assert (at_j[joint.name].inverse() * F).close(joint.frames[ln])  # the XML's chain is the reported frame
        assert all(a.close(c) for a, c in zip(shapes_j[ln], shapes_b[ln]))
    assert axes_j.keys() == axes_b.keys()
    assert all(axes_j[k] == pytest.approx(axes_b[k], abs=1e-12) for k in axes_j)
    rotated = [ln for ln in at_j if not all(abs(F.R[i][k] - (i == k)) < 1e-12 for i in range(3) for k in range(3))]
    assert rotated  # some link really is turned
    with pytest.raises(ValueError, match="frames"):
        vsim.convert(r, frames="world")


def test_names_and_order_rename_and_reorder_every_element_and_the_reported_maps():
    r = cdrf.resolve(cdrf.read(ROOT / "examples" / "walker.cdrf"))
    plain = vsim.convert(r)

    def names(kind, x):
        return f"{kind[0]}:{x}"

    def order(kind, x):
        return [-ord(c) for c in x]  # reverse name order
    b = vsim.convert(r, names=names, order=order)
    root = ET.fromstring(b.xml)
    assert [e.get("name") for e in root.findall("link")] == [
        names("link", x) for x in sorted(plain.links, key=lambda x: order('link', x))]
    assert [e.get("name") for e in root.findall("joint")] == [
        names("joint", x) for x in sorted(plain.joints, key=lambda x: order('joint', x))]
    assert [e.get("joint") for e in root.findall("actuator/motor")] == [
        names("joint", x) for x in sorted(plain.drivers, key=lambda x: order('motor', x))]
    assert [e.get("name") for e in root.findall("forceSensor/sensor")] == [
        names("sensor", x) for x in sorted(plain.sensors, key=lambda x: order('sensor', x))]
    assert {j.find("child").get("link") for j in root.findall("joint")} <= set(b.links)
    assert b.links == {names("link", k): v for k, v in plain.links.items()}
    assert b.link_of == {k: names("link", v) for k, v in plain.link_of.items()}
    assert b.joints == {names("joint", k): (names("link", a), names("link", c)) for k, (a, c) in plain.joints.items()}
    assert b.sensors.keys() == {names("sensor", k) for k in plain.sensors}
    assert b.gears == {names("joint", k): v for k, v in plain.gears.items()}


def test_a_link_writes_its_members_shapes_in_order_collisions_before_visuals():
    space = _space()
    box, ball = {"box": {"size": [0.01, 0.01, 0.01]}, "density": 500}, {"sphere": {"radius": 0.004}}
    space["node_types"]["Arm"]["body"]["visual"] = [ball]
    space["node_types"]["Tip"] = {"ports": {"in": {}}, "body": {"collision": [box], "visual": [ball]}}
    r = cdrf.resolve(make(space, _graph("Tip")))
    for key, owners in (((lambda kind, x: x), ["a", "e"]), ((lambda kind, x: {"e": 0}.get(x, 1)), ["e", "a"])):
        b = vsim.convert(r, order=key)
        assert b.links["a"] == ["a", "e"]
        link = ET.fromstring(b.xml).find("link[@name='a']")
        assert [e.tag for e in link][1:] == ["collision", "collision", "visual", "visual"]
        assert [n for n, _ in b.shapes["a"]] == owners
        sizes = [e.find("geometry/box") is not None for e in link.findall("collision")]
        assert sizes == [n == "e" for n in owners]
