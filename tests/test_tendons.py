"""Tendons in the MJCF converter (SPEC §8, §11.6): the forces their springs, dampers, limits and drives put on joints
in MuJoCo, the lengths of cords that wrap, what is reported, and the routes a space may have."""
import math
import xml.etree.ElementTree as ET

import pytest

import cdrf
from cdrf.convert import mjcf, urdf, vsim
from cdrf_testutil import ROOT, coupled, gripper, make, messages, step  # noqa: F401 (fixture)

mujoco = pytest.importorskip("mujoco")

INERTIAL = {"mass": 0.5, "inertia": {"ixx": 1e-3, "iyy": 1e-3, "izz": 1e-3}}


def _cord(route=("base.a", "link.b"), base=None, link=None, friction=0, **fields):
    """A cord `c` from a welded base to a link sliding along x on `e/0`: with the default route, `L = 0.1 + q`.

    - `route`: its steps: `role.site`, or `wrap role.site`.
    - `base`, `link`: more sites on each.
    - `friction`: the joint's damping.
    - `fields`: the tendon's.
    """
    steps = [{"wrap": s[5:]} if s.startswith("wrap ") else {"site": s} for s in route]
    return make({
        "name": "t/cord",
        "node_types": {
            "Base": {"features": {"anchor": {"type": "anchor", "value": "weld", "values": {"weld": {"joints": []}}}},
                     "ports": {"out": {"xyz": [0.1, 0, 0]}}, "sites": {"a": {}, **(base or {})},
                     "body": {"inertial": INERTIAL}},
            "Link": {"ports": {"in": {}}, "sites": {"b": {}, **(link or {})}, "body": {"inertial": INERTIAL}}},
        "edge_types": {"slide": {"parent_port": "out", "child_port": "in", "parent": "Base", "child": "Link", "joints": [
            {"type": "prismatic", "axis": [1, 0, 0], "driver": "none", "limit": [-1, 1],
             "dynamics": {"damping": friction}}]}},
        "hyperedge_types": {"Cord": {"kind": "spatial_tendon", "route": steps, **fields,
                                     "members": {"base": {"node": "Base"}, "link": {"node": "Link"}}}}},
        {"nodes": {"base": {"type": "Base"}, "link": {"type": "Link"}},
         "edges": {"e": {"parent_port": "out", "child_port": "in", "type": "slide", "parent": "base", "child": "link"}},
         "hyperedges": {"c": {"type": "Cord", "members": {"base": "base", "link": "link"}}}})


def _at(doc, q=None, qd=None, u=None):
    """MuJoCo's model and data at joint positions `q`, speeds `qd` (joint name → value) and the tendon drive's
    control `u`."""
    m = mujoco.MjModel.from_xml_string(mjcf.convert(doc).xml)
    d = mujoco.MjData(m)
    for n, x in (q or {}).items():
        d.joint(n).qpos[0] = x
    for n, x in (qd or {}).items():
        d.joint(n).qvel[0] = x
    if u is not None:
        d.ctrl[0] = u
    mujoco.mj_forward(m, d)
    return m, d


def _drive_force(doc, u, q=0.0, qd=0.0) -> float:
    """The force the cord's drive puts on its joint; negative shortens the cord."""
    return _at(doc, {"e/0": q}, {"e/0": qd}, u)[1].joint("e/0").qfrc_actuator[0]


def _report(b, element="hyperedges/c", action="dropped") -> list[str]:
    return [x["what"] for x in b.sidecar["report"] if (x["element"], x["action"]) == (element, action)]


# --- spatial tendons: springs, dampers, limits ---------------------------------------------------------------

@pytest.mark.parametrize("q", [-0.05, 0.0, 0.02, 0.1])
def test_a_cords_spring_pulls_and_never_pushes(q):
    _, d = _at(_cord(stiffness=200, rest_length=0.12), {"e/0": q})
    assert d.ten_length[0] == pytest.approx(0.1 + q)
    assert d.qfrc_passive[0] == pytest.approx(-200 * max(0.0, 0.1 + q - 0.12))


def test_a_rest_length_of_0_always_pulls():
    assert _at(_cord(stiffness=200, rest_length=0))[1].qfrc_passive[0] == pytest.approx(-20)


@pytest.mark.parametrize("qd", [-2, 2])
def test_a_cords_damping_acts_even_when_slack(qd):
    for q in (-0.05, 0.05):  # slack and taut, against the rest length
        spring = -200 * max(0.0, 0.1 + q - 0.12)
        _, d = _at(_cord(stiffness=200, rest_length=0.12, damping=3), {"e/0": q}, {"e/0": qd})
        assert d.qfrc_passive[0] == pytest.approx(spring - 3 * qd)


def test_without_stiffness_or_damping_a_cord_is_free():
    assert _at(_cord(rest_length=0.05), {"e/0": 0.2}, {"e/0": 1})[1].qfrc_passive[0] == 0


@pytest.mark.parametrize("force, at", [(5, 0.15), (-5, 0.06)])
def test_limits_hold_the_cords_length(force, at):
    q, _ = step(mjcf, _cord(limit=[0.06, 0.15]), torque={"e/0": force}, seconds=3)
    assert 0.1 + q["e/0"] == pytest.approx(at, abs=5e-3)
    assert abs(step(mjcf, _cord(), torque={"e/0": force}, seconds=3)[0]["e/0"]) > 0.9  # with none, the joint's


def test_equal_limits_hold_the_cord_at_one_length():
    for force in (-1, 1):
        q, _ = step(mjcf, _cord(limit=[0.1, 0.1]), torque={"e/0": force}, seconds=1)
        assert q["e/0"] == pytest.approx(0, abs=5e-3)


# --- spatial tendons: drives ---------------------------------------------------------------------------------

DRIVES = {  # each drive, and its force on the cord before any cap, from the control, length and speed
    "torque": ({"control": "torque", "gear": 2}, lambda u, L, v: 2 * u),
    "torque, negative gear": ({"control": "torque", "gear": -2}, lambda u, L, v: -2 * u),
    "torque, small gear": ({"control": "torque", "gear": 0.8}, lambda u, L, v: 0.8 * u),
    "position": ({"control": "position", "gains": {"kp": 30, "kd": 4}}, lambda u, L, v: 30 * (u - L) - 4 * v),
    "velocity": ({"control": "velocity", "gains": {"kp": 6}}, lambda u, L, v: 6 * (u - v)),
}


@pytest.mark.parametrize("effort", [None, 1.5, 0])
@pytest.mark.parametrize("case", list(DRIVES))
def test_a_cords_drive_pulls_up_to_its_effort_and_never_pushes(case, effort):
    drive, force = DRIVES[case]
    doc = _cord(drive={**drive, **({} if effort is None else {"effort": effort})})
    free = [force(u, 0.1 + q, v) for u, q, v in STATES]
    assert min(free) < -1.5 and max(free) > 0.1 and any(-1.5 < x < -0.1 for x in free)  # capped, pushing, between
    for (u, q, v), x in zip(STATES, free):
        assert _drive_force(doc, u, q, v) == pytest.approx(max(-math.inf if effort is None else -effort, min(0, x)),
                                                           abs=1e-8)


STATES = [(-2, 0, 0), (2, 0, 0), (-0.2, 0, 0), (0.2, 0, 0), (0.08, 0, 0), (0, 0, 0.5), (0, 0, -1), (0, 0.2, 0.1),
          (0, -0.08, 0)]


@pytest.mark.parametrize("gear", [1, -1000, 0.001])
def test_an_unlimited_pull_stays_unlimited(gear):
    doc = _cord(drive={"control": "torque", "gear": gear})
    assert _drive_force(doc, -1e7 / gear) == pytest.approx(-1e7)


def test_a_gear_of_0_gives_no_force():
    assert _drive_force(_cord(drive={"control": "torque", "gear": 0, "effort": 2}), -5) == 0


def test_a_cords_action_range_clips_its_action():
    doc = _cord(drive={"control": "torque", "action_range": [-0.5, 1]})
    assert _drive_force(doc, -9) == pytest.approx(-0.5)


def test_a_position_drive_reels_the_cord_in_but_never_out():
    doc = _cord(friction=10, drive={"control": "position", "gains": {"kp": 50}})  # friction: a cord can't brake
    assert 0.1 + step(mjcf, doc, ctrl={"c": 0.06}, seconds=4)[0]["e/0"] == pytest.approx(0.06, abs=1e-3)
    assert step(mjcf, doc, ctrl={"c": 0.2}, seconds=4) == ({"e/0": 0}, 0)


# --- spatial tendons: routes ---------------------------------------------------------------------------------

def test_a_route_goes_through_its_sites_in_order():
    doc = _cord(route=["base.a", "base.up", "link.b", "link.side"], base={"up": {"xyz": [0, 0, 0.1]}},
                link={"side": {"xyz": [0.03, 0.04, 0]}})
    for q in (0.0, 0.2):
        _, d = _at(doc, {"e/0": q})
        assert d.ten_length[0] == pytest.approx(0.1 + math.hypot(0.1 + q, 0.1) + 0.05)


def _around(half: float, off: float, radius: float) -> float:
    """The length of a cord between two points `half` either side of a circle's centre and `off` above it, around
    the circle."""
    far = math.hypot(half, off)
    if off >= radius:
        return 2 * half
    arc = 2 * math.atan2(half, off) - 2 * math.acos(radius / far)
    return 2 * math.sqrt(far ** 2 - radius ** 2) + radius * arc


WRAPS = {  # the cord runs along x, past a pulley 4 mm below it in y and 7 mm in z: its offset from each shape
    "sphere": ({"sphere": {"radius": 0.02}}, [0, 0, 0], math.hypot(0.004, 0.007), 0.02),
    "cylinder along z": ({"cylinder": {"radius": 0.02, "length": 0.1}}, [0, 0, 0], 0.004, 0.02),
    "cylinder along y": ({"cylinder": {"radius": 0.02, "length": 0.1}}, [math.pi / 2, 0, 0], 0.007, 0.02),
    "a sphere too small to touch": ({"sphere": {"radius": 0.005}}, [0, 0, 0], math.hypot(0.004, 0.007), 0.005),
}


@pytest.mark.parametrize("case", list(WRAPS))
def test_a_wrapped_cords_length(case):
    wrap, rpy, off, radius = WRAPS[case]
    doc = _cord(route=["base.a", "wrap base.pulley", "link.b"],
                base={"pulley": {"xyz": [0.05, -0.004, -0.007], "rpy": rpy, "wrap": wrap}})
    m, d = _at(doc)
    assert d.ten_length[0] == pytest.approx(_around(0.05, off, radius), abs=1e-6)
    geom = m.geom("base.pulley.wrap")
    assert geom.contype[0] == geom.conaffinity[0] == 0
    assert m.body("base").mass[0] == 0.5  # no added mass


def test_a_wrap_moves_with_its_node():
    doc = _cord(route=["base.a", "wrap link.pulley", "link.end"],
                link={"pulley": {"xyz": [0, -0.004, 0], "wrap": {"sphere": {"radius": 0.02}}},
                      "end": {"xyz": [0.1, 0, 0]}})
    for q, start in ((0.0, 0.1), (0.1, 0.2)):
        _, d = _at(doc, {"e/0": q})
        half = (_around(start, 0.004, 0.02) + _around(0.1, 0.004, 0.02)) / 2  # a half on each side
        assert d.ten_length[0] == pytest.approx(half, abs=1e-6)


def test_a_wrap_cylinders_length_is_reported_once_and_a_spheres_is_not():
    route = ["base.a", "wrap base.pulley", "base.mid", "wrap base.pulley", "link.b"]
    sites = {"mid": {"xyz": [0, 0.1, 0]}, "pulley": {"wrap": {"cylinder": {"radius": 0.01, "length": 0.1}}}}
    doc = _cord(route=route, base=sites)
    b = mjcf.convert(doc)
    assert _report(b, "nodes/base/sites/pulley") == ["a wrap cylinder's length; MuJoCo's has no ends"]
    assert b.xml.count('name="base.pulley.wrap"') == 1
    with pytest.raises(cdrf.ValidationError, match="nodes/base/sites/pulley"):
        mjcf.convert(doc, strict=True)
    sites["pulley"] = {"wrap": {"sphere": {"radius": 0.01}}}
    mjcf.convert(_cord(route=route, base=sites), strict=True)


def test_a_routed_site_is_written_once_whatever_its_sensor():
    base = {"a": {"sensor": {"kind": "imu"}}, "r": {"xyz": [0, 0.1, 0], "sensor": {"kind": "rangefinder"}},
            "spare": {}}
    doc = _cord(route=["base.a", "base.r", "link.b"], base=base)
    b = mjcf.convert(doc)
    assert sorted(s.get("name") for s in ET.fromstring(b.xml).iter("site") if s.get("name")) == [
        "base.a", "base.r", "link.b"]  # not the spare, which nothing uses
    assert _report(b, "nodes/base/sites/r") == ["a rangefinder sensor"]
    m, d = _at(doc)
    assert m.nsensor == 2 and d.ten_length[0] == pytest.approx(0.1 + math.hypot(0.1, 0.1))


# --- fixed tendons -------------------------------------------------------------------------------------------

Q = {"e0/0": 0.3, "e1/0": -0.4}
FIXED = {"coefs": [(0, 1), (1, -0.5)]}  # L = 0.5 at Q


@pytest.mark.parametrize("rest", [None, 0, 0.2, 0.9])
def test_a_fixed_tendons_spring_acts_both_ways(rest):
    spring = {"stiffness": 10, **({} if rest is None else {"rest_length": rest})}
    _, d = _at(coupled([], fixed={**FIXED, **spring}), Q)
    force = -10 * (0.5 - (rest or 0))
    assert d.ten_length[0] == pytest.approx(0.5)
    assert [d.joint(n).qfrc_passive[0] for n in Q] == pytest.approx([force, -0.5 * force])


def test_a_fixed_tendons_damping():
    doc = coupled([], joints=[{"dynamics": {}}] * 2, fixed={**FIXED, "damping": 3})
    _, d = _at(doc, Q, {"e0/0": 1, "e1/0": -2})  # L grows at 2
    assert [d.joint(n).qfrc_passive[0] for n in Q] == pytest.approx([-6, 3])


def test_a_fixed_tendon_limit_holds_the_sum():
    q, _ = step(mjcf, coupled([], fixed={**FIXED, "limit": [-0.2, 0.2]}), torque={"e0/0": 0.5}, seconds=4)
    assert q["e0/0"] - 0.5 * q["e1/0"] == pytest.approx(0.2, abs=5e-3)


@pytest.mark.parametrize("effort", [None, 1.5, 0])
@pytest.mark.parametrize("case", list(DRIVES))
def test_a_fixed_tendons_drive_acts_both_ways(case, effort):
    drive, force = DRIVES[case]
    doc = coupled([], fixed={**FIXED, "drive": {**drive, **({} if effort is None else {"effort": effort})}})
    cap = math.inf if effort is None else effort
    for u in (-2, -0.2, 0.2, 2):
        _, d = _at(doc, Q, {"e0/0": 0.1}, u)
        want = max(-cap, min(cap, force(u, 0.5, 0.1)))
        assert [d.joint(n).qfrc_actuator[0] for n in Q] == pytest.approx([want, -0.5 * want], abs=1e-8)


def test_a_fixed_tendon_over_joints_in_series_and_one_joint_twice():
    doc = coupled([], joints=[{}, {"axis": [0, 0, 1]}], serial=True,
                  fixed={"coefs": [(0, 1), (1, 2), (0, 0.5)], "drive": {"control": "torque"}})
    _, d = _at(doc, {"e0/0": 0.2, "e0/1": 0.1}, u=1)
    assert d.ten_length[0] == pytest.approx(1.5 * 0.2 + 2 * 0.1)
    assert [d.joint(n).qfrc_actuator[0] for n in ("e0/0", "e0/1")] == pytest.approx([1.5, 2])


# --- files and reports ---------------------------------------------------------------------------------------

def test_a_tendon_and_its_actuator_take_the_hyperedges_name():
    b = mjcf.convert(_cord(drive={"control": "torque", "gear": -2}), strict=True)
    root = ET.fromstring(b.xml)
    assert root.find("tendon/spatial").get("name") == "c"
    assert (root.find("actuator/motor").get("name"), root.find("actuator/motor").get("tendon")) == ("c", "c")
    assert b.gears == {"c": -2.0} and b.drivers == {}


NOTES = {
    "pneumatic": ({"control": "pneumatic", "pneumatic": {"area": 1e-4}, "velocity": 2}, False,
                  ["a pneumatic drive; the MJCF converter doesn't write it"]),
    "no kp": ({"control": "position", "gains": {"kd": 1}}, False, ["a position drive without kp"]),
    "at a site": ({"control": "torque", "transmission": {"site": "tip"}}, False, ["a site-transmission drive"]),
    "velocity limit and lag": ({"control": "torque", "velocity": 2, "time_constant": 0.1}, True,
                               ["drive time_constant", "a velocity limit; MuJoCo has none"]),
    "gear and ki": ({"control": "position", "gear": 2, "gains": {"kp": 1, "ki": 1}}, True,
                    ["gear; a position drive's action is its target", "ki; MuJoCo's position actuator has none"]),
}


@pytest.mark.parametrize("case", list(NOTES))
def test_what_a_tendons_drive_loses_is_reported(case):
    drive, written, want = NOTES[case]
    doc = _cord(drive=drive)
    b = mjcf.convert(doc)
    assert _report(b) == want
    assert (ET.fromstring(b.xml).find("actuator") is not None) == ("c" in b.gears) == written
    assert mujoco.MjModel.from_xml_string(b.xml).ntendon == 1  # the cord itself stays
    with pytest.raises(cdrf.ValidationError, match="hyperedges/c"):
        mjcf.convert(doc, strict=True)


def test_strict_allows_both_kinds():
    for doc in (_cord(stiffness=10, rest_length=0.1, damping=1, limit=[0, 1]),
                coupled([], fixed={**FIXED, "stiffness": 10, "drive": {"control": "torque", "effort": 1}})):
        assert mjcf.convert(doc, strict=True).sidecar["report"] == []


@pytest.mark.parametrize("conv", [vsim, urdf], ids=lambda c: c.TARGET)
def test_vsim_and_urdf_drop_and_report_tendons(conv):
    for doc, hid, kind in ((_cord(), "c", "spatial_tendon"), (coupled([], fixed=FIXED), "t", "fixed_tendon")):
        b = conv.convert(doc)
        assert [w.split()[0] for w in _report(b, f"hyperedges/{hid}")] == [kind]


def test_a_robot_without_tendons_gets_none():
    assert "<tendon>" not in mjcf.convert(cdrf.read(ROOT / "examples" / "walker.cdrf")).xml


def test_the_grippers_flexor_curls_its_finger_and_settles():
    """With MuJoCo's defaults, reeled in below its rest length."""
    m = mujoco.MjModel.from_xml_string(mjcf.convert(cdrf.read(ROOT / "examples" / "gripper.cdrf")).xml)
    d = mujoco.MjData(m)
    d.actuator("t0").ctrl[0] = 0.05
    for _ in range(1500):
        mujoco.mj_step(m, d)
    assert d.actuator("t0").force[0] < -0.1 and d.joint("e0/0").qpos[0] > 0.02
    assert d.joint("e1/0").qpos[0] == pytest.approx(0.7 * d.joint("e0/0").qpos[0], abs=1e-3)
    assert abs(d.qvel).max() < 1e-3


# --- validity ------------------------------------------------------------------------------------------------

BAD_ROUTES = {
    "a wrap first": (["wrap base.w", "link.b"], 1),
    "a wrap last": (["base.a", "wrap base.w"], 1),
    "two wraps in a row": (["base.a", "wrap base.w", "wrap base.w", "link.b"], 2),
    "only wraps": (["wrap base.w", "wrap base.w"], 2),
}


@pytest.mark.parametrize("case", list(BAD_ROUTES))
def test_a_wrap_needs_a_site_on_each_side(case):
    route, count = BAD_ROUTES[case]
    doc = _cord(route=route, base={"w": {"wrap": {"sphere": {"radius": 0.01}}}})
    found = cdrf.validate(doc)
    assert len([p for p in found if "'base.w' needs a site just before and just after it" in p]) == count
    assert len(found) == count


def test_a_spatial_tendon_with_stiffness_needs_a_rest_length():
    [problem] = cdrf.validate(_cord(stiffness=10))
    assert "hyperedge 'c'" in problem and "needs a rest_length" in problem
    for fields in ({}, {"stiffness": 0}, {"damping": 1}, {"stiffness": 10, "rest_length": 0}):
        assert cdrf.validate(_cord(**fields)) == []
    assert cdrf.validate(coupled([], fixed={**FIXED, "stiffness": 10})) == []  # a fixed one doesn't


def test_stiffness_set_in_the_graph_needs_a_rest_length(gripper):
    flexor = gripper["space"]["hyperedge_types"]["flexor"]
    del flexor["rest_length"]
    flexor["features"] = {"k": {"type": "real", "min": 0, "max": 300, "default": 200}}
    flexor["stiffness"] = "${k}"
    assert cdrf.validate(make(gripper["space"])) == []
    g = gripper["graphs"]["gripper"]
    del g["space"]
    assert "needs a rest_length" in messages(cdrf.validate(make(gripper["space"], g)))
    g["hyperedges"]["t0"]["features"] = {"k": 0}
    assert cdrf.validate(make(gripper["space"], g)) == []
