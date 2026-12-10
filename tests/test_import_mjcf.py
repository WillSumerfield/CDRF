"""The MJCF importer (SPEC §15): a MuJoCo robot read in and written back out moves exactly as the original."""
import numpy as np
import pytest

import cdrf
from cdrf.convert import mjcf

mujoco = pytest.importorskip("mujoco")
from cdrf.importers.mjcf import read_mjcf  # noqa: E402

# A planar hopper-like torso on slides, a dog-like two-joint hip with a velocity servo, a jointless foot split in two,
# an explicit inertial, an off-origin joint, visual-only geoms, contact bits, a touch sensor and RK4.
ROBOT = """
<mujoco model="probe">
  <compiler angle="degree"/>
  <option integrator="RK4" timestep="0.002"/>
  <default>
    <joint armature="0.1" damping="1" limited="true"/>
    <geom contype="1" conaffinity="0" condim="3" density="500" friction="0.9 0.01 0.001" margin="0.001"
          solimp="0.8 0.8 0.01" solref="0.02 1"/>
    <default class="visual"><geom contype="0" conaffinity="0" density="0" group="2"/></default>
  </default>
  <worldbody>
    <body name="torso" pos="0 0 0.61">
      <joint name="rootx" type="slide" axis="1 0 0" limited="false" damping="0" armature="0"/>
      <joint name="rootz" type="slide" axis="0 0 1" limited="false" damping="0" armature="0" ref="1"/>
      <joint name="rooty" type="hinge" axis="0 1 0" limited="false" damping="0" armature="0"/>
      <inertial pos="0 0 0.01" mass="3" diaginertia="0.02 0.03 0.04"/>
      <geom type="box" size="0.1 0.05 0.05" density="0"/>
      <geom class="visual" type="sphere" size="0.05" pos="0.1 0 0"/>
      <body name="hip" pos="0 0 -0.05" quat="0.9659 0 0.2588 0">
        <joint name="hip_ss" axis="1 0 0" range="-40 40"/>
        <joint name="hip" axis="0 1 0" range="-60 60" stiffness="5" springref="10"/>
        <geom type="capsule" fromto="0 0 0 0 0 -0.3" size="0.04"/>
        <body name="shin" pos="0.1 0 -0.4">
          <joint name="knee" axis="0 -1 0" pos="-0.1 0 0.1" range="-150 0" solreflimit="0.03 1"/>
          <geom type="cylinder" fromto="-0.1 0 0.1 -0.1 0 -0.2" size="0.03" contype="1" conaffinity="1"/>
          <site name="tip" pos="-0.1 0 -0.2"/>
          <body name="toe" pos="-0.1 0 -0.2"><geom type="capsule" fromto="0 0 0 0.1 0 0" size="0.03"/></body>
          <body name="heel" pos="-0.1 0 -0.2"><geom type="capsule" fromto="0 0 0 -0.05 0 0" size="0.03"/></body>
        </body>
      </body>
    </body>
  </worldbody>
  <actuator>
    <velocity joint="hip_ss" kv="30" ctrlrange="-3 3" forcerange="-20 20"/>
    <motor joint="knee" gear="40" ctrlrange="-1 1"/>
    <position joint="hip" kp="50" kv="2" ctrlrange="-1 1"/>
  </actuator>
  <sensor><touch site="tip"/></sensor>
</mujoco>
"""


def _with_floor(xml: str):
    spec = mujoco.MjSpec.from_string(xml)
    # every contact number stated: a geom added to a spec takes that file's defaults otherwise
    spec.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_PLANE, size=[5, 5, 0.1], contype=1, conaffinity=1, condim=3,
                            friction=[1, 0.005, 0.0001], solref=[0.02, 1], solimp=[0.9, 0.95, 0.001, 0.5, 2],
                            margin=0, priority=0)
    return spec.compile()


@pytest.fixture(scope="module")
def imported():
    doc, report = read_mjcf(mujoco.MjSpec.from_string(ROBOT))
    return doc, report


def test_the_graph_is_the_robot_and_the_space_holds_what_the_file_shows(imported):
    doc, report = imported
    cdrf.validate(doc)
    assert set(doc.graphs["robot"].nodes) == {"torso", "hip", "shin", "toe", "heel"}
    assert [j.type for j in doc.space.edge_types["hip"].joints] == ["revolute", "revolute"]
    assert doc.space.settings.mujoco.integrator == "RK4"
    assert doc.space.node_types["shin"].sites["tip"].sensor.kind == "touch"
    assert {d.control for nt in doc.space.node_types.values() for d in (nt.drives or {}).values()} == {
        "torque", "position", "velocity"}
    assert any("ref 1" in e["what"] for e in report)


def test_written_back_out_it_moves_as_the_original(imported):
    doc, _ = imported
    src = _with_floor(ROBOT)
    out = _with_floor(mjcf.convert(doc, keep_bodies=True).xml)
    out.opt.timestep = src.opt.timestep
    assert out.body_mass[1:] == pytest.approx(src.body_mass[1:], rel=1e-7)
    d0, d1 = mujoco.MjData(src), mujoco.MjData(out)
    rng = np.random.default_rng(0)
    d0.qvel[:] = d1.qvel[:] = rng.normal(0, 0.3, src.nv)
    d1.qpos[:] = d0.qpos - src.qpos0 + out.qpos0  # theirs counts rootz from its ref
    u = rng.uniform(-1, 1, src.nu)
    d0.ctrl[:] = u
    # actuators are written in tree order; joint ids agree
    by_joint = {int(src.actuator_trnid[a][0]): u[a] for a in range(src.nu)}
    d1.ctrl[:] = [by_joint[int(out.actuator_trnid[a][0])] for a in range(out.nu)]
    touched = 0
    for _ in range(50):
        mujoco.mj_step(src, d0)
        mujoco.mj_step(out, d1)
        touched = max(touched, d0.ncon)
    assert d1.qvel == pytest.approx(d0.qvel, abs=1e-6)
    assert touched  # contacts are part of what matched


def test_a_mesh_or_a_second_robot_is_refused():
    two = ROBOT.replace("</worldbody>", '<body name="other"><freejoint/><geom size="0.1"/></body></worldbody>')
    with pytest.raises(cdrf.ValidationError, match="2 bodies on the world"):
        read_mjcf(mujoco.MjSpec.from_string(two))
    mesh = ('<mujoco><asset><mesh name="m" vertex="0 0 0 1 0 0 0 1 0 0 0 1"/></asset><worldbody>'
            '<body><freejoint/><geom type="mesh" mesh="m"/></body></worldbody></mujoco>')
    with pytest.raises(cdrf.ValidationError, match="mesh geom"):
        read_mjcf(mujoco.MjSpec.from_string(mesh))


def test_the_cli_writes_a_valid_document(tmp_path):
    from cdrf.cli import main
    (tmp_path / "probe.xml").write_text(ROBOT)
    assert main(["import", str(tmp_path / "probe.xml"), "--name", "t/probe"]) == 0
    doc = cdrf.read(tmp_path / "probe.cdrf")
    assert doc.space.name == "t/probe" and not cdrf.validate(doc)
