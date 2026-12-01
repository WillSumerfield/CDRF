"""Position and velocity drives in the MJCF converter (SPEC §6.4, §11.6): the force each puts on its joint in MuJoCo,
where the joint ends up, and what is reported."""
import xml.etree.ElementTree as ET

import pytest

import cdrf
from cdrf.convert import mjcf, urdf, vsim
from cdrf_testutil import ROOT, coupled, step

mujoco = pytest.importorskip("mujoco")

POSITION = {"control": "position", "gains": {"kp": 5, "kd": 0.5}}
VELOCITY = {"control": "velocity", "gains": {"kp": 0.5}}
SLIDE = {"type": "prismatic", "limit": [-1, 1]}


def _doc(joint=None, **drive):
    """One driven joint, `e0/0`, with `joint`'s fields."""
    return coupled([], joints=[{"driver": "child", **(joint or {})}], **drive)


def _force(doc, u, q=0.0, qd=0.0, joint="e0/0") -> float:
    """The force the joint's actuator puts on it in MuJoCo, at control `u`, position `q` and speed `qd`."""
    m = mujoco.MjModel.from_xml_string(mjcf.convert(doc).xml)
    d = mujoco.MjData(m)
    d.actuator(joint).ctrl[0] = u
    d.joint(joint).qpos[0], d.joint(joint).qvel[0] = q, qd
    mujoco.mj_forward(m, d)
    return d.joint(joint).qfrc_actuator[0]


def _report(b, element="joints/e0/0", action="dropped") -> list[str]:
    return [x["what"] for x in b.sidecar["report"] if (x["element"], x["action"]) == (element, action)]


# --- forces and motion ---------------------------------------------------------------------------------------

STATES = pytest.mark.parametrize("u, q, qd", [(0.4, 0, 0), (0, 0.3, 0), (0, 0, 2), (-0.4, 0.3, -2)])
TYPES = pytest.mark.parametrize("joint", [{}, SLIDE, {"type": "continuous", "limit": None}],
                                ids=["revolute", "prismatic", "continuous"])


@TYPES
@STATES
def test_position_force(joint, u, q, qd):
    assert _force(_doc(joint, **POSITION), u, q, qd) == pytest.approx(5 * (u - q) - 0.5 * qd)


@STATES
def test_position_force_without_kd(u, q, qd):
    assert _force(_doc(control="position", gains={"kp": 5}), u, q, qd) == pytest.approx(5 * (u - q))


@STATES
def test_position_with_kp_0_is_a_damper(u, q, qd):
    assert _force(_doc(control="position", gains={"kp": 0, "kd": 0.5}), u, q, qd) == pytest.approx(-0.5 * qd)


@TYPES
@STATES
def test_velocity_force(joint, u, q, qd):
    assert _force(_doc(joint, **VELOCITY), u, q, qd) == pytest.approx(0.5 * (u - qd))


def test_torque_force_still_has_its_gear():
    assert _force(_doc(control="torque", gear=3), 0.4, 0.3, 2) == pytest.approx(1.2)


@pytest.mark.parametrize("drive", [POSITION, VELOCITY], ids=lambda d: d["control"])
def test_effort_caps_the_force_both_ways(drive):
    doc = _doc(effort=0.2, **drive)
    assert _force(doc, 1) == pytest.approx(0.2) and _force(doc, -1) == pytest.approx(-0.2)
    assert 0 < _force(doc, 0.01) < 0.2


@pytest.mark.parametrize("drive", [POSITION, VELOCITY], ids=lambda d: d["control"])
def test_action_range_clips_the_target(drive):
    doc = _doc(action_range=[-0.1, 0.2], **drive)
    free = _doc(**drive)
    assert _force(doc, 9) == pytest.approx(_force(free, 0.2))
    assert _force(doc, -9) == pytest.approx(_force(free, -0.1))
    assert _force(free, 9) > 10 * _force(free, 0.2)  # no range, no clipping


@TYPES
def test_a_position_drive_reaches_its_target(joint):
    q, _ = step(mjcf, _doc(joint, **POSITION), ctrl={"e0/0": -0.4}, seconds=3)
    assert q["e0/0"] == pytest.approx(-0.4, abs=1e-3)


def test_a_velocity_drive_reaches_its_speed():
    doc = _doc({"type": "continuous", "limit": None, "dynamics": {"armature": 0.01}}, **VELOCITY)
    q1, q2 = (step(mjcf, doc, ctrl={"e0/0": -2.0}, seconds=s)[0]["e0/0"] for s in (1.0, 1.5))
    assert q2 - q1 == pytest.approx(-1.0, abs=1e-3)


def test_joints_in_series_each_get_their_own_target():
    doc = coupled([], joints=[{"driver": "child"}, {"driver": "child", "axis": [0, 0, 1]}], serial=True, **POSITION)
    q, _ = step(mjcf, doc, ctrl={"e0/0": 0.3, "e0/1": -0.5}, seconds=3)
    assert q == pytest.approx({"e0/0": 0.3, "e0/1": -0.5}, abs=1e-3)


def test_a_followers_position_drive_moves_its_leader():
    doc = coupled([(0, 1, 0.5, 0)], joints=[{}, {"driver": "child"}], **POSITION)
    q, _ = step(mjcf, doc, ctrl={"e1/0": 0.3}, seconds=4)
    assert q == pytest.approx({"e0/0": 0.6, "e1/0": 0.3}, abs=2e-3)


@pytest.mark.parametrize("drive", [POSITION, VELOCITY, {"control": "torque"}], ids=lambda d: d["control"])
def test_zero_effort_gives_no_force(drive):
    assert _force(_doc(effort=0, **drive), 1) == pytest.approx(0, abs=1e-8)


@pytest.mark.parametrize("at", [0.2, 0.0, -0.2])
def test_an_action_range_of_one_value_fixes_the_action(at):
    for u in (-9, 9):
        assert _force(_doc(control="torque", action_range=[at, at]), u) == pytest.approx(at, abs=1e-8)


def test_equal_joint_limits_lock_the_joint():
    doc = _doc({"limit": [0.2, 0.2]}, control="torque")
    for u in (-0.1, 0.1):
        q, _ = step(mjcf, doc, start={"e0/0": 0.2}, ctrl={"e0/0": u}, seconds=2)
        assert q["e0/0"] == pytest.approx(0.2, abs=0.01)


# --- files and reports ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("drive", [POSITION, VELOCITY], ids=lambda d: d["control"])
def test_a_servo_is_named_after_its_joint_and_reports_nothing(drive):
    b = mjcf.convert(_doc(effort=3, action_range=[-1, 1], **drive), strict=True)
    [act] = ET.fromstring(b.xml).find("actuator")
    assert (act.tag, act.get("name"), act.get("joint")) == (drive["control"], "e0/0", "e0/0")
    assert b.drivers == {"e0/0": ("l0", "main")} and b.gears == {"e0/0": 1.0}
    assert _report(b) == []


@pytest.mark.parametrize("drive", [POSITION, VELOCITY], ids=lambda d: d["control"])
def test_a_servos_gear_is_dropped_and_reported(drive):
    doc = _doc(gear=3, **drive)
    assert _force(doc, 0.4, 0.1, 1) == pytest.approx(_force(_doc(**drive), 0.4, 0.1, 1))
    b = mjcf.convert(doc)
    assert b.gears == {"e0/0": 1.0}
    assert _report(b) == [f"gear; a {drive['control']} drive's action is its target"]


REPORTS = {
    "position ki": ("position", {"kp": 5, "kd": 0.5, "ki": 1}, ["ki; MuJoCo's position actuator has none"]),
    "velocity kd and ki": ("velocity", {"kp": 5, "kd": 0.5, "ki": 1},
                           ["kd; MuJoCo's velocity actuator has none", "ki; MuJoCo's velocity actuator has none"]),
    "zero gains": ("velocity", {"kp": 5, "kd": 0, "ki": 0}, []),
}


@pytest.mark.parametrize("case", list(REPORTS))
def test_gains_mujoco_lacks_are_reported(case):
    control, gains, want = REPORTS[case]
    doc = _doc(control=control, gains=gains)
    assert _report(mjcf.convert(doc)) == want
    assert set(mjcf.convert(doc).drivers) == {"e0/0"}  # the drive is still written
    if want:
        with pytest.raises(cdrf.ValidationError, match="joints/e0/0: k[di];"):
            mjcf.convert(doc, strict=True)


def test_a_servos_lag_is_reported():
    assert _report(mjcf.convert(_doc(time_constant=0.1, **POSITION))) == ["drive time_constant"]


UNWRITTEN = {
    "position without gains": ({"control": "position"}, "a position drive without kp"),
    "position with only kd": ({"control": "position", "gains": {"kd": 2}}, "a position drive without kp"),
    "velocity with only kd": ({"control": "velocity", "gains": {"kd": 2}}, "a velocity drive without kp"),
    "pneumatic": ({"control": "pneumatic", "pneumatic": {"area": 1e-4}}, "a pneumatic drive"),
    "muscle": ({"control": "muscle", "muscle": {"force": 10}}, "a muscle drive"),
}


@pytest.mark.parametrize("case", list(UNWRITTEN))
def test_a_drive_mjcf_cannot_write_is_dropped_whole(case):
    drive, want = UNWRITTEN[case]
    doc = _doc(gear=3, time_constant=0.1, **drive)
    b = mjcf.convert(doc)
    [what] = _report(b)  # one entry: what else it has goes with it
    assert what.startswith(want)
    assert ET.fromstring(b.xml).find("actuator") is None and b.drivers == {} and b.gears == {}
    with pytest.raises(cdrf.ValidationError, match=want):
        mjcf.convert(doc, strict=True)


@pytest.mark.parametrize("drive", [POSITION, VELOCITY], ids=lambda d: d["control"])
@pytest.mark.parametrize("conv", [vsim, urdf], ids=lambda c: c.TARGET)
def test_vsim_and_urdf_drop_and_report_servos(conv, drive):
    b = conv.convert(_doc(**drive))
    assert b.drivers == {} and any(w.startswith(f"a {drive['control']} drive") for w in _report(b))


def test_the_gripper_drives_its_anchor_joints():
    b = mjcf.convert(cdrf.read(ROOT / "examples" / "gripper.cdrf"))
    assert b.drivers == {"palm.anchor/0": ("palm", "slide"), "palm.anchor/1": ("palm", "yaw")}
    assert mujoco.MjModel.from_xml_string(b.xml).nu == 3  # and the flexor's


def test_the_gripper_reaches_its_targets_with_mujocos_defaults():
    """The effort limit hides an unstable servo from MuJoCo's warnings, so check where the joints end up."""
    m = mujoco.MjModel.from_xml_string(mjcf.convert(cdrf.read(ROOT / "examples" / "gripper.cdrf")).xml)
    assert m.opt.integrator == mujoco.mjtIntegrator.mjINT_EULER and m.opt.timestep == 0.002
    d = mujoco.MjData(m)
    target = {"palm.anchor/0": 0.1, "palm.anchor/1": 0.3}
    for n, u in target.items():
        d.actuator(n).ctrl[0] = u
    for _ in range(1500):
        mujoco.mj_step(m, d)
    for n, u in target.items():
        assert d.joint(n).qpos[0] == pytest.approx(u, abs=1e-3)
        assert d.joint(n).qvel[0] == pytest.approx(0, abs=1e-3)
