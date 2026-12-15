"""Slider-cranks in the MJCF converter (SPEC §8, §11.6): the force their drives put on joints in MuJoCo, against the
rod's geometry, what is reported, and the rod lengths a space may have."""
import math
import xml.etree.ElementTree as ET

import pytest

import cdrf
from cdrf.convert import mjcf, urdf, vsim
from cdrf_testutil import ROOT, make, messages, step

mujoco = pytest.importorskip("mujoco")

INERTIAL = {"mass": 0.5, "inertia": {"ixx": 1e-3, "iyy": 1e-3, "izz": 1e-3}}
RAIL, PIN, ROD = 0.06, 0.03, 0.05  # the rail's x, the crank's radius, the rod's length
TORQUE = {"control": "torque"}


def _crank(drive=TORQUE, rod=ROD, pin=None, rail=None, features=None, damping=0.0):
    """A welded base and an arm turning about y on `e/0`, with the slider-crank `s` between them: its crank 0.03 up
    the arm's z, its slider's z along the base's -x, from x = 0.06.

    - `drive`, `rod`, `features`: the slider-crank type's.
    - `pin`, `rail`: more fields of the crank's and slider's sites.
    - `damping`: the joint's.
    """
    return make({
        "name": "t/crank",
        "node_types": {
            "Base": {"features": {"anchor": {"type": "anchor", "value": "weld", "values": {"weld": {"joints": []}}}},
                     "ports": {"out": {}}, "body": {"inertial": INERTIAL},
                     "sites": {"spare": {}, "rail": {"xyz": [RAIL, 0, 0], "rpy": [0, -math.pi / 2, 0],
                                                     **(rail or {})}}},
            "Arm": {"ports": {"in": {}}, "body": {"inertial": INERTIAL},
                    "sites": {"spare": {}, "pin": {"xyz": [0, 0, PIN], **(pin or {})}}}},
        "edge_types": {"hinge": {"parent_port": "out", "child_port": "in", "parent": "Base", "child": "Arm", "joints": [
            {"type": "revolute", "axis": [0, 1, 0], "driver": "none", "limit": [-3, 3],
             "dynamics": {"damping": damping}}]}},
        "hyperedge_types": {"Piston": {"kind": "slider_crank", "crank": "arm.pin", "slider": "base.rail",
                                       "rod_length": rod, "drive": drive, "features": features or {},
                                       "members": {"base": {"node": "Base"}, "arm": {"node": "Arm"}}}}},
        {"nodes": {"base": {"type": "Base"}, "arm": {"type": "Arm"}},
         "edges": {"e": {"parent_port": "out", "child_port": "in", "type": "hinge", "parent": "base", "child": "arm"}},
         "hyperedges": {"s": {"type": "Piston", "members": {"base": "base", "arm": "arm"}}}})


def _travel(q: float, rod: float = ROD) -> float:
    """The sliding pin's travel along the rail: level with the crank, less the rod's reach along the rail."""
    return RAIL - PIN * math.sin(q) - math.sqrt(rod ** 2 - (PIN * math.cos(q)) ** 2)


def _slope(q: float, rod: float = ROD) -> float:
    """How fast the pin travels as the arm turns: a force on the pin times this is its torque on the arm."""
    return (_travel(q + 1e-6, rod) - _travel(q - 1e-6, rod)) / 2e-6


def _at(doc, q=0.0, qd=0.0, u=0.0):
    """MuJoCo's data at the arm's angle `q` and speed `qd`, with the control `u`."""
    m = mujoco.MjModel.from_xml_string(mjcf.convert(doc).xml)
    d = mujoco.MjData(m)
    d.qpos[0], d.qvel[0], d.ctrl[0] = q, qd, u
    mujoco.mj_forward(m, d)
    return d


def _report(b, element="hyperedges/s") -> list[str]:
    return [x["what"] for x in b.sidecar["report"] if (x["element"], x["action"]) == (element, "dropped")]


# --- the rod -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("rod", [0.04, 0.05, 0.2])
@pytest.mark.parametrize("q", [-2.0, -1.0, 0.0, 0.4, 1.0, 2.5])
def test_a_force_on_the_pin_turns_the_arm_through_the_rod(q, rod):
    d = _at(_crank(rod=rod), q, u=1.5)
    assert d.actuator_length[0] == pytest.approx(_travel(q, rod))
    assert d.qfrc_actuator[0] == pytest.approx(1.5 * _slope(q, rod), abs=1e-7)


@pytest.mark.parametrize("q", [-1.0, 0.0, 1.0])
def test_the_rod_spans_from_the_crank_to_the_pin(q):
    d = _at(_crank(), q)
    z = d.site("base.rail").xmat.reshape(3, 3)[:, 2]
    assert z == pytest.approx([-1, 0, 0])
    pin, crank = d.site("base.rail").xpos + d.actuator_length[0] * z, d.site("arm.pin").xpos
    assert math.dist(pin, crank) == pytest.approx(ROD)
    assert (crank - pin) @ z > 0  # ahead of the pin, so pushing along z pushes the crank


def test_the_rod_constrains_nothing():
    doc = _crank()
    d = _at(doc, 0.5, 1.0)
    assert d.nefc == 0 and d.qfrc_actuator[0] == d.qfrc_passive[0] == 0
    free = step(mjcf, doc, torque={"e/0": 1e-3}, seconds=0.3)[0]["e/0"]
    assert free == pytest.approx(0.5 * (1e-3 / 1e-3) * 0.3 ** 2, rel=0.01)  # only the arm's own inertia


def test_out_of_the_rods_reach_the_pin_is_level_with_the_crank():
    for q in (0.0, 0.5):  # the crank is over 0.02 from the rail
        d = _at(_crank(rod=0.02), q, u=2)
        assert d.actuator_length[0] == pytest.approx(RAIL - PIN * math.sin(q))
        assert d.qfrc_actuator[0] == pytest.approx(-2 * PIN * math.cos(q))


# --- drives --------------------------------------------------------------------------------------------------

DRIVES = {  # each drive, and its force on the pin before any cap, from the control, the pin's travel and speed
    "torque": ({"control": "torque", "gear": 2}, lambda u, x, v: 2 * u),
    "torque, negative gear": ({"control": "torque", "gear": -2}, lambda u, x, v: -2 * u),
    "torque, small gear": ({"control": "torque", "gear": 0.8}, lambda u, x, v: 0.8 * u),
    "position": ({"control": "position", "gains": {"kp": 30, "kd": 4}}, lambda u, x, v: 30 * (u - x) - 4 * v),
    "velocity": ({"control": "velocity", "gains": {"kp": 6}}, lambda u, x, v: 6 * (u - v)),
}
CONTROLS = (-2, -0.2, 0.0, 0.2, 2)


@pytest.mark.parametrize("effort", [None, 1.5, 0])
@pytest.mark.parametrize("case", list(DRIVES))
def test_a_drive_pushes_and_pulls_the_pin_up_to_its_effort(case, effort):
    drive, force = DRIVES[case]
    doc = _crank({**drive, **({} if effort is None else {"effort": effort})})
    cap = math.inf if effort is None else effort
    q, qd = 0.4, 3.0
    free = [force(u, _travel(q), _slope(q) * qd) for u in CONTROLS]
    assert min(free) < -1.5 and max(free) > 1.5 and any(0 < abs(x) < 1.5 for x in free)  # capped and not
    for u, x in zip(CONTROLS, free):
        want = max(-cap, min(cap, x)) * _slope(q)
        assert _at(doc, q, qd, u).qfrc_actuator[0] == pytest.approx(want, abs=1e-7)


def test_a_servos_effort_ignores_its_dropped_gear():
    doc = _crank({"control": "position", "gear": 4, "gains": {"kp": 30}, "effort": 1.5})
    assert _at(doc, u=2).qfrc_actuator[0] == pytest.approx(1.5 * _slope(0))


def test_a_gear_of_0_gives_no_force():
    assert _at(_crank({**TORQUE, "gear": 0, "effort": 2}), u=5).qfrc_actuator[0] == 0


def test_an_action_range_clips_the_action():
    doc = _crank({**TORQUE, "gear": 2, "action_range": [-0.5, 1]})
    for u, force in ((-9, -1), (9, 2)):
        assert _at(doc, u=u).qfrc_actuator[0] == pytest.approx(force * _slope(0))


@pytest.mark.parametrize("q", [-0.5, 0.5])
def test_a_position_drive_moves_the_pin_to_its_target(q):
    doc = _crank({"control": "position", "gains": {"kp": 200}}, damping=0.02)
    end, _ = step(mjcf, doc, ctrl={"s": _travel(q)}, seconds=4)
    assert end["e/0"] == pytest.approx(q, abs=1e-3)


# --- files and reports ---------------------------------------------------------------------------------------

def test_a_slider_crank_is_one_actuator_named_after_it():
    b = mjcf.convert(_crank({**TORQUE, "gear": -2, "effort": 3}), strict=True)
    root = ET.fromstring(b.xml)
    [motor] = root.find("actuator")
    assert (motor.get("name"), motor.get("cranksite"), motor.get("slidersite")) == ("s", "arm.pin", "base.rail")
    assert root.find("tendon") is None and root.find("equality") is None
    assert b.gears == {"s": -2.0} and b.drivers == {} and b.sidecar["report"] == []


def test_its_sites_are_written_once_whatever_their_sensors():
    doc = _crank(pin={"sensor": {"kind": "imu"}}, rail={"sensor": {"kind": "rangefinder"}})
    b = mjcf.convert(doc)
    assert sorted(s.get("name") for s in ET.fromstring(b.xml).iter("site")) == ["arm.pin", "base.rail"]  # no spares
    assert _report(b, "nodes/base/sites/rail") == ["a rangefinder sensor"]
    d = _at(doc, 0.4, u=1)
    assert len(d.sensordata) == 6 and d.qfrc_actuator[0] == pytest.approx(_slope(0.4))


NOTES = {
    "pneumatic": ({"control": "pneumatic", "pneumatic": {"area": 1e-4}, "velocity": 2}, False,
                  ["a pneumatic drive; the MJCF converter doesn't write it"]),
    "no kp": ({"control": "velocity"}, False, ["a velocity drive without kp"]),
    "at a site": ({**TORQUE, "transmission": {"site": "pin"}}, False, ["a site-transmission drive"]),
    "velocity limit and lag": ({**TORQUE, "velocity": 2, "time_constant": 0.1}, True,
                               ["drive time_constant", "a velocity limit; MuJoCo has none"]),
    "gear": ({"control": "position", "gear": 2, "gains": {"kp": 1}}, True,
             ["gear; a position drive's action is its target"]),
}


@pytest.mark.parametrize("case", list(NOTES))
def test_what_its_drive_loses_is_reported(case):
    drive, written, want = NOTES[case]
    doc = _crank(drive)
    b = mjcf.convert(doc)
    assert _report(b) == want
    assert mujoco.MjModel.from_xml_string(b.xml).nu == len(b.gears) == written
    with pytest.raises(cdrf.ValidationError, match="hyperedges/s"):
        mjcf.convert(doc, strict=True)


@pytest.mark.parametrize("conv", [vsim, urdf], ids=lambda c: c.TARGET)
def test_vsim_and_urdf_drop_and_report_slider_cranks(conv):
    assert [w.split()[0] for w in _report(conv.convert(_crank()))] == ["slider_crank"]
    with pytest.raises(cdrf.ValidationError, match="hyperedges/s"):
        conv.convert(_crank(), strict=True)


def test_a_robot_without_slider_cranks_gets_none():
    assert "cranksite" not in mjcf.convert(cdrf.read(ROOT / "examples" / "gripper.cdrf")).xml


# --- validity ------------------------------------------------------------------------------------------------

def test_a_rod_needs_a_length():
    [problem] = cdrf.validate(_crank(rod=0))
    assert "hyperedge 's'" in problem and "/rod_length" in problem and "must not be 0" in problem
    assert cdrf.validate(_crank(rod=1e-3)) == []


def test_a_rod_length_that_is_0_at_its_defaults_is_refused_only_in_a_graph():
    doc = _crank(rod="${l}", features={"l": {"type": "real", "min": 0, "max": 1, "default": 0}})
    assert "must not be 0" in messages(cdrf.validate(doc))
    assert cdrf.validate(make(cdrf.model.encode(doc)["space"])) == []


@pytest.mark.parametrize("rod, why", [("${1 / l}", "zero"), ("${l - 1}", ">= 0")])
def test_a_rod_length_that_cant_be_used_is_reported_once(rod, why):
    [problem] = cdrf.validate(_crank(rod=rod, features={"l": {"type": "real", "min": 0, "max": 1, "default": 0}}))
    assert "/rod_length" in problem and why in problem
