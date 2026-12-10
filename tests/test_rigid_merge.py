"""Rigid merging is permitted by the space default and overridden per graph node."""
import xml.etree.ElementTree as ET

import pytest

import cdrf
from cdrf.convert import mjcf, urdf, vsim
from cdrf.model import encode
from cdrf_testutil import arm_graph, arm_space, make


def robot(default=None, override=None, sensed=False, bodied=True):
    space, graph = arm_space(), arm_graph("Pad" if bodied else "Tip")
    if not sensed:
        space["node_types"]["Pad" if bodied else "Tip"].pop("sites")
    if default is not None:
        space["settings"] = {"merge_rigid_default": default}
    if override is not None:
        graph["nodes"]["e"]["merge_rigid"] = override
    return make(space, graph)


@pytest.mark.parametrize("converter", [mjcf, urdf, vsim])
@pytest.mark.parametrize("default,override,merged", [
    (None, None, True), (True, None, True), (False, None, False),
    (None, False, False), (None, True, True),
    (True, False, False), (False, True, True), (False, False, False),
])
def test_default_and_node_override(converter, default, override, merged):
    doc = robot(default, override)
    resolved = cdrf.resolve(doc)
    assert resolved.nodes["e"].merge_rigid is merged
    assert encode(cdrf.read(encode(doc))) == encode(doc)
    result = converter.convert(resolved)
    assert ("e" not in result.links) is merged
    assert result.links["a"] == (["a", "e"] if merged else ["a"])
    root = ET.fromstring(result.xml)
    if not merged:
        tag = "body" if converter is mjcf else "link"
        assert root.find(f".//{tag}[@name='e']") is not None
    assert not result.sensors  # preserving a tip needs no invented sensor


@pytest.mark.parametrize("converter", [mjcf, urdf, vsim])
def test_allowing_merging_still_preserves_sensor_bodies(converter):
    result = converter.convert(robot(True, True, sensed=True))
    assert result.links["e"] == ["e"]


@pytest.mark.parametrize("converter", [mjcf, urdf, vsim])
def test_explicitly_preserve_a_bodiless_node(converter):
    result = converter.convert(robot(override=False, bodied=False))
    assert result.links["e"] == ["e"]


def test_keep_bodies_still_prevents_merging_when_allowed():
    result = mjcf.convert(robot(True, True), keep_bodies=True)
    assert result.links["e"] == ["e"]


def test_preserved_tip_compiles_at_its_node_position_without_changing_mass():
    mujoco = pytest.importorskip("mujoco")
    merged = mujoco.MjModel.from_xml_string(mjcf.convert(robot()).xml)
    resolved = cdrf.resolve(robot(override=False))
    kept = mujoco.MjModel.from_xml_string(mjcf.convert(resolved).xml)
    data = mujoco.MjData(kept)
    mujoco.mj_forward(kept, data)
    assert data.xpos[kept.body("e").id] == pytest.approx(resolved.layout().pose["e"].p)
    assert kept.body_mass.sum() == pytest.approx(merged.body_mass.sum())
    assert (kept.nq, kept.nv, kept.nu, kept.nsensor) == (merged.nq, merged.nv, merged.nu, 0)


@pytest.mark.parametrize("value", [0, 1, "false", None])
@pytest.mark.parametrize("location", ["default", "node"])
def test_merge_controls_require_booleans(location, value):
    data = encode(robot())
    if location == "default":
        data["space"]["settings"] = {"merge_rigid_default": value}
    else:
        data["graphs"]["g"]["nodes"]["e"]["merge_rigid"] = value
    with pytest.raises(cdrf.ValidationError, match="merge_rigid"):
        cdrf.read(data)
