"""Couplings in every converter (SPEC §8, §11.4–§11.7): how the coupled joints move in MuJoCo, from MJCF and from
URDF, and what each converter reports."""
import re
import xml.etree.ElementTree as ET

import pytest

import cdrf
from cdrf.convert import mjcf, urdf, vsim
from cdrf_testutil import ROOT, coupled

mujoco = pytest.importorskip("mujoco")

ALL = pytest.mark.parametrize("conv", [vsim, mjcf, urdf], ids=lambda c: c.TARGET)
IN_MUJOCO = pytest.mark.parametrize("conv", [mjcf, urdf], ids=lambda c: c.TARGET)
SLIDE = {"type": "prismatic", "limit": [-1, 1]}


def _step(conv, doc, torque=(), start=(), ctrl=(), seconds=0.4, coast=0.0):
    """Step `doc` in MuJoCo without gravity. Returns each joint's position and the fastest any joint moved.

    - `torque`, `start`: joint name → the torque (or force) held on it, its first position.
    - `ctrl`: actuator name → the control held on it.
    - `coast`: seconds to step on afterwards without `torque`. URDF holds no stiffness for a coupling, and MuJoCo's
      default one lags while a torque acts.
    """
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


def _report(b, element, action) -> list[str]:
    return [x["what"] for x in b.sidecar["report"] if (x["element"], x["action"]) == (element, action)]


def _pose(b, hid="h0") -> dict[str, float]:
    """The start pose coupling `hid`'s report gives."""
    [what] = [w for w in _report(b, f"hyperedges/{hid}", "default") if "start" in w]
    return {n: float(q) for n, q in re.findall(r"(e\d+/\d+) at (\S+?)(?:,|$)", what)}


# --- motion in MuJoCo ----------------------------------------------------------------------------------------

@IN_MUJOCO
@pytest.mark.parametrize("ratio", [0.7, 1.0, 2.0, -0.5])
def test_the_follower_keeps_the_ratio(conv, ratio):
    q, _ = _step(conv, coupled([(0, 1, ratio, 0)]), torque={"e0/0": 0.03}, coast=0.3)
    assert q["e0/0"] > 0.03
    assert q["e1/0"] == pytest.approx(ratio * q["e0/0"], abs=1e-4)


@IN_MUJOCO
def test_the_first_joint_leads_whatever_the_joint_order(conv):
    q, _ = _step(conv, coupled([(1, 0, 0.5, 0)]), torque={"e1/0": 0.03}, coast=0.3)
    assert q["e1/0"] > 0.03 and q["e0/0"] == pytest.approx(0.5 * q["e1/0"], abs=1e-4)


@IN_MUJOCO
def test_a_hinge_leads_a_slide_like_a_rack_and_pinion(conv):
    q, _ = _step(conv, coupled([(0, 1, 0.2, 0)], joints=[{}, SLIDE]), torque={"e0/0": 0.03}, coast=0.3)
    assert q["e0/0"] > 0.03 and q["e1/0"] == pytest.approx(0.2 * q["e0/0"], abs=1e-3)


@IN_MUJOCO
def test_joints_in_series_on_one_edge_couple(conv):
    q, _ = _step(conv, coupled([(0, 1, -0.5, 0)], joints=[{}, {"axis": [0, 0, 1]}], serial=True),
                 torque={"e0/0": 0.03}, coast=0.3)
    assert q["e0/0"] > 0.03 and q["e0/1"] == pytest.approx(-0.5 * q["e0/0"], abs=1e-4)


@IN_MUJOCO
def test_a_chain_follows_its_top_joint_in_any_order(conv):
    q, _ = _step(conv, coupled([(1, 2, -0.5, 0), (0, 1, 0.8, 0)], joints=[{}] * 3), torque={"e0/0": 0.03}, coast=0.3)
    assert q["e0/0"] > 0.03
    assert q["e1/0"] == pytest.approx(0.8 * q["e0/0"], abs=1e-4)
    assert q["e2/0"] == pytest.approx(-0.4 * q["e0/0"], abs=1e-4)


@IN_MUJOCO
def test_one_joint_leads_several(conv):
    q, _ = _step(conv, coupled([(0, 1, 0.5, 0), (0, 2, -1.5, 0)], joints=[{}] * 3), torque={"e0/0": 0.03}, coast=0.3)
    assert q["e0/0"] > 0.02
    assert [q["e1/0"], q["e2/0"]] == pytest.approx([0.5 * q["e0/0"], -1.5 * q["e0/0"]], abs=1e-4)


def test_a_followers_mjcf_drive_works_through_the_ratio():
    """Torque τ on the follower acts like ratio·τ on the leader."""
    def motors(ctrl):
        return _step(mjcf, coupled([(0, 1, 0.7, 0)], joints=[{"driver": "child"}] * 2), ctrl=ctrl)[0]
    on_follower, on_leader = motors({"e1/0": 0.1}), motors({"e0/0": 0.07})
    assert on_follower["e0/0"] > 0.1
    assert on_follower["e0/0"] == pytest.approx(on_leader["e0/0"], rel=1e-2)


def test_mjcf_holds_the_ratio_under_load():
    """Opposing torques pull the joints apart; MuJoCo's default stiffness misses this bound 30 times over."""
    q, _ = _step(mjcf, coupled([(0, 1, 1.0, 0)]), torque={"e0/0": 1.0, "e1/0": -1.0}, seconds=1.0)
    assert abs(q["e1/0"] - q["e0/0"]) < 1e-4


# --- offsets -------------------------------------------------------------------------------------------------

@ALL
def test_an_offset_is_reported_with_a_pose_that_matches(conv):
    b = conv.convert(coupled([(0, 1, 0.7, 0.3)]))
    assert _report(b, "hyperedges/h0", "default")[0] == (
        "starts 0.3 rad off; to match, start e0/0 at 0, e1/0 at 0.3")
    b = conv.convert(coupled([(0, 1, 0.7, -0.02)], joints=[{}, SLIDE]))
    assert _report(b, "hyperedges/h0", "default")[0].startswith("starts 0.02 m off;")


@ALL
def test_no_offset_reports_no_pose(conv):
    b = conv.convert(coupled([(0, 1, 0.7, 0)]))
    assert not any("start" in w for w in _report(b, "hyperedges/h0", "default"))


OFFSETS = {
    "negative ratio": dict(couplings=[(0, 1, -0.7, 0.3)]),
    "chain": dict(couplings=[(0, 1, 0.5, 0.2), (1, 2, -2.0, 0.1)], joints=[{}] * 3),
    "only the chain's first coupling": dict(couplings=[(0, 1, 0.5, 0.2), (1, 2, -2.0, 0)], joints=[{}] * 3),
    "only the chain's second coupling": dict(couplings=[(0, 1, 0.5, 0), (1, 2, -2.0, 0.1)], joints=[{}] * 3),
    "branches": dict(couplings=[(0, 1, 0.5, 0.2), (0, 2, 2.0, -0.4)], joints=[{}] * 3),
    "the follower's limit": dict(couplings=[(0, 1, -0.5, 0.3)], joints=[{}, {"limit": [-1, 0.1]}]),
    "the chain's last limit": dict(couplings=[(0, 1, -0.5, 0.2), (1, 2, 2.0, 0)],
                                   joints=[{}, {}, {"limit": [-1, 0.1]}]),
    "a limit that needs a negative pose": dict(couplings=[(0, 1, -0.5, 0.2)], joints=[{}, {"limit": [0.5, 1]}]),
    "the leader's limit": dict(couplings=[(0, 1, 0.5, 0.2)], joints=[{"limit": [0.4, 1]}, {}]),
    "series": dict(couplings=[(0, 1, 0.5, 0.2)], joints=[{}, {"axis": [0, 0, 1]}], serial=True),
}


@IN_MUJOCO
@pytest.mark.parametrize("case", list(OFFSETS))
def test_nothing_moves_from_the_reported_pose(conv, case):
    doc = coupled(**OFFSETS[case])
    r = cdrf.resolve(doc)
    hid = next(h for h in r.hyperedges if r.hyperedges[h].offset)
    pose = _pose(conv.convert(r), hid)
    joints = {j.name: j for e in r.edges.values() for j in e.joints}
    assert set(pose) == set(joints)  # every joint in the chain is named
    for n, at in pose.items():
        assert joints[n].limit[0] <= at <= joints[n].limit[1]
    q, fastest = _step(conv, doc, start=pose)
    assert fastest < 1e-5 and q == pytest.approx(pose, abs=1e-5)
    assert _step(conv, doc)[1] > 0.1  # it does move from 0


def test_the_reported_pose_is_the_nearest_to_zero():
    assert _pose(mjcf.convert(coupled(**OFFSETS["the follower's limit"]))) == {"e0/0": 0.4, "e1/0": 0.1}
    assert _pose(mjcf.convert(coupled(**OFFSETS["the leader's limit"]))) == {"e0/0": 0.4, "e1/0": 0.4}


def test_the_reported_pose_may_be_negative():
    assert _pose(mjcf.convert(coupled(**OFFSETS["a limit that needs a negative pose"]))) == {"e0/0": -0.6, "e1/0": 0.5}


def test_a_pose_names_only_its_own_chain():
    b = mjcf.convert(coupled([(0, 1, 0.5, 0.2), (2, 3, 1.0, 0)], joints=[{}] * 4))
    assert set(_pose(b)) == {"e0/0", "e1/0"}


@ALL
def test_a_continuous_joint_has_no_limit_to_keep(conv):
    b = conv.convert(coupled([(0, 1, 1.0, 9.0)], joints=[{}, {"type": "continuous", "limit": None}]))
    assert _pose(b) == {"e0/0": 0, "e1/0": 9}


@ALL
def test_an_offset_no_pose_fits_says_so(conv):
    b = conv.convert(coupled([(0, 1, 0.1, 2.0)], joints=[{}, {"limit": [-1, 1]}]))
    assert "starts 2 rad off; no pose within the joint limits matches" in _report(b, "hyperedges/h0", "default")


@IN_MUJOCO
def test_an_offset_is_reached_from_zero(conv):
    q, _ = _step(conv, coupled([(0, 1, 0.5, 0.2)]), seconds=1.0)
    assert q["e1/0"] == pytest.approx(0.5 * q["e0/0"] + 0.2, abs=1e-4)


# --- files and reports ---------------------------------------------------------------------------------------

def test_mjcf_names_the_equality_after_the_hyperedge_and_reports_its_stiffness():
    b = mjcf.convert(coupled([(0, 1, 0.7, 0.3)]))
    [eq] = ET.fromstring(b.xml).findall("equality/joint")
    assert (eq.get("name"), eq.get("joint1"), eq.get("joint2")) == ("h0", "e1/0", "e0/0")
    assert any(eq.get("solref") in w and eq.get("solimp") in w
               for w in _report(b, "hyperedges/h0", "default"))


@pytest.mark.parametrize("conv", [vsim, urdf], ids=lambda c: c.TARGET)
def test_only_the_follower_has_a_mimic(conv):
    root = ET.fromstring(conv.convert(coupled([(0, 1, -0.7, 0.3)])).xml)
    assert root.find("joint[@name='e0/0']/mimic") is None
    assert root.find("joint[@name='e1/0']/mimic").attrib == {"joint": "e0/0", "multiplier": "-0.7", "offset": "0.3"}


@pytest.mark.parametrize("conv", [vsim, mjcf], ids=lambda c: c.TARGET)
def test_the_follower_keeps_its_drive(conv):
    b = conv.convert(coupled([(0, 1, 0.7, 0)], joints=[{"driver": "child"}] * 2, gear=2), strict=True)
    assert b.drivers == {"e0/0": ("l0", "main"), "e1/0": ("l1", "main")} and b.gears == {"e0/0": 2.0, "e1/0": 2.0}
    assert {m.get("joint") for m in ET.fromstring(b.xml).findall("actuator/motor")} == {"e0/0", "e1/0"}


@pytest.mark.parametrize("control", ["torque", "position"])
def test_urdf_drops_and_reports_the_followers_drive(control):
    joints = [{"driver": "child", "dynamics": {"armature": 0}}] * 2
    doc = coupled([(0, 1, 0.7, 0)], joints=joints, control=control, action_range=[-1, 1],
                  effort=3, velocity=4)
    b = urdf.convert(doc)
    assert _report(b, "joints/e1/0", "dropped") == [
        f"a {control} drive; ros2_control takes no commands on a mimic joint"]
    led = {"e0/0"} if control == "torque" else set()
    assert set(b.drivers) == set(b.gears) == led
    assert {j.get("name") for j in ET.fromstring(b.xml).findall("transmission/joint")} == led
    limit = ET.fromstring(b.xml).find("joint[@name='e1/0']/limit")
    assert (limit.get("effort"), limit.get("velocity")) == ("3.0", "4.0")  # the joint's limits stay
    with pytest.raises(cdrf.ValidationError, match="joints/e1/0: .*mimic"):
        urdf.convert(doc, strict=True)


@ALL
def test_strict_allows_a_coupling_and_its_offset(conv):
    joints = [{"dynamics": {}}] * 2
    conv.convert(coupled([(0, 1, 0.7, 0.3)], joints=joints), strict=True)


@ALL
def test_the_gripper_writes_its_couplings_and_drops_its_tendon(conv):
    b = conv.convert(cdrf.read(ROOT / "examples" / "gripper.cdrf"))
    dropped = [x["element"] for x in b.sidecar["report"]
               if x["action"] == "dropped" and x["element"].startswith("hyperedges/")]
    assert dropped == ["hyperedges/t0"]
    root = ET.fromstring(b.xml)
    if conv is mjcf:
        pairs = [(e.get("joint1"), e.get("joint2")) for e in root.findall("equality/joint")]
    else:
        pairs = [(j.get("name"), j.find("mimic").get("joint")) for j in root.findall("joint")
                 if j.find("mimic") is not None]
    assert pairs == [("e1/0", "e0/0"), ("e4/0", "e3/0")]


@ALL
def test_a_robot_without_couplings_gets_none(conv):
    xml = conv.convert(cdrf.read(ROOT / "examples" / "walker.cdrf")).xml
    assert "<equality>" not in xml and "<mimic" not in xml
