"""Simulator settings (SPEC §7.1, §7.3): margins, MuJoCo- and VSim-only fields, space defaults, collision bits."""
import itertools
import xml.etree.ElementTree as ET

import pytest

import cdrf
from cdrf.convert import mjcf, urdf, vsim
from cdrf_testutil import arm_graph, arm_space, make

mujoco = pytest.importorskip("mujoco")

HOPPER = {"density": 1000, "friction": {"dynamic": 0.9}, "margin": 0.001, "contact": {"stiffness": 1e4,
          "damping": 10}, "mujoco": {"condim": 1, "solimp": [0.8, 0.8, 0.01], "solref": [0.02, 1]},
          "vsim": {"roughness": 0.2}}


def _space(settings=None, materials=None, **shape):
    s = arm_space()
    s["materials"] = materials if materials is not None else {"hopper": HOPPER}
    if settings is not None:
        s["settings"] = settings
    s["node_types"]["Arm"]["body"]["collision"][0].update(shape)
    return s


def _geom(b, body):
    return ET.fromstring(b.xml).find(f".//body[@name='{body}']/geom[@class='collision']")


def _reported(b, text):
    return any(text in r["what"] for r in b.sidecar["report"])


def test_a_materials_settings_reach_mujoco_and_its_solref_beats_contact():
    b = mjcf.convert(make(_space(material="hopper"), arm_graph("Tip")))
    g = _geom(b, "a").attrib
    assert (g["margin"], g["condim"], g["solimp"], g["solref"]) == ("0.001", "1", "0.8 0.8 0.01", "0.02 1.0")
    assert _reported(b, "`mujoco.solref` is written instead") and _reported(b, "vsim.roughness")


def test_shapes_without_a_material_take_the_settings_one_and_their_own_fields_win():
    b = mjcf.convert(make(_space({"material": "hopper"}, mujoco={"condim": 3}), arm_graph("Tip")))
    g = _geom(b, "a").attrib
    assert (g["condim"], g["solimp"], g["margin"]) == ("3", "0.8 0.8 0.01", "0.001")
    assert _geom(b, "t").get("condim") == "1"  # the torso names no material either


def test_joint_settings_default_from_the_space_and_a_joint_overrides_them(tmp_path):
    s = _space({"mujoco": {"joint": {"solreflimit": [0.02, 1], "solimplimit": [0, 0.8, 0.03]}}})
    j = ET.fromstring(mjcf.convert(make(s, arm_graph("Tip"))).xml).find(".//joint[@name='a/0']").attrib
    assert (j["solreflimit"], j["solimplimit"]) == ("0.02 1.0", "0.0 0.8 0.03")
    s["edge_types"]["torso_arm"]["joints"][0]["mujoco"] = {"solimplimit": [0.5, 0.9, 0.01]}
    j = ET.fromstring(mjcf.convert(make(s, arm_graph("Tip"))).xml).find(".//joint[@name='a/0']").attrib
    assert (j["solreflimit"], j["solimplimit"]) == ("0.02 1.0", "0.5 0.9 0.01")


def test_the_integrator_is_written_and_compiles(tmp_path):
    b = mjcf.convert(make(_space({"mujoco": {"integrator": "RK4"}}), arm_graph("Tip")))
    m = mujoco.MjModel.from_xml_path(str(mjcf.save(b, tmp_path / "r.xml")))
    assert m.opt.integrator == mujoco.mjtIntegrator.mjINT_RK4
    assert ET.fromstring(mjcf.convert(make(_space(), arm_graph("Tip"))).xml).find("option") is None


def test_an_unknown_mujoco_setting_is_refused():
    with pytest.raises(cdrf.ValidationError):
        cdrf.validate(make(_space(materials={"m": {"mujoco": {"cone": "elliptic"}}}), arm_graph("Tip")))


def test_settings_change_the_space_hash():
    plain = cdrf.space_hash(make(_space()).space)
    assert cdrf.space_hash(make(_space({"mujoco": {"integrator": "RK4"}})).space) != plain


def test_collision_bits_make_shapes_touch_exactly_when_the_groups_say():
    s = _space()
    s["collision"] = {"groups": {"a": {"collides_with": ["world"]}, "b": {"collides_with": ["a", "b"]},
                                 "c": {"collides_with": []}}}
    r = cdrf.resolve(make(s, arm_graph("Tip")))
    bits = mjcf._collision_bits(r, None)
    world = (1, 1)  # MuJoCo's default for a scene geom
    for x, y in itertools.product([*bits, "world"], repeat=2):
        (tx, ax), (ty, ay) = bits.get(x, world), bits.get(y, world)
        touch = bool(tx & ay or ty & ax)
        want = (x != "world" or y != "world") and (
            "default" in (x, y) or y in r.collision.groups.get(x, ()) or x in r.collision.groups.get(y, ()))
        assert touch == want or (x == y == "world"), (x, y)


def test_vsim_writes_the_largest_margin_per_link_and_reports_mujoco_settings():
    b = vsim.convert(make(_space(material="hopper"), arm_graph("Tip")))
    link = ET.fromstring(b.xml).find("link[@name='a']")
    assert link.find("miscellaneous").get("contactOffset") == "0.001"
    assert _reported(b, "mujoco.condim; VSim") and _reported(b, "vsim.roughness is set through VSim's API")


def test_urdf_reports_every_setting_dropped():
    s = _space({"mujoco": {"integrator": "RK4"}}, material="hopper")
    b = urdf.convert(make(s, arm_graph("Tip")))
    for k in ("margin", "mujoco.condim", "vsim.roughness", "mujoco.integrator"):
        assert _reported(b, f"{k}; URDF has no such setting"), k
