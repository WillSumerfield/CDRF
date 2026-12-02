"""The URDF importer (SPEC §15): a URDF read in and written back out loads and moves as the original."""
import numpy as np
import pytest

import cdrf
from cdrf.convert import urdf
from cdrf.importers.urdf import read_urdf
from cdrf_testutil import ROOT

mujoco = pytest.importorskip("mujoco")


def _round_trip(example: str, tmp_path):
    first = urdf.save(urdf.convert(cdrf.read(ROOT / "examples" / example)), tmp_path / "a" / "r.urdf")
    doc, report = read_urdf(first)
    cdrf.validate(doc)
    second = urdf.save(urdf.convert(doc), tmp_path / "b" / "r.urdf")
    return first, second, doc, report


@pytest.mark.parametrize("example", ["walker.cdrf", "gripper.cdrf"])
def test_a_urdf_read_in_and_written_back_moves_as_the_original(example, tmp_path):
    first, second, _, _ = _round_trip(example, tmp_path)
    a, b = (mujoco.MjModel.from_xml_path(str(p)) for p in (first, second))
    assert (a.nbody, a.njnt, a.ngeom) == (b.nbody, b.njnt, b.ngeom)
    assert b.body_mass == pytest.approx(a.body_mass, rel=1e-9, abs=1e-12)
    da, db = mujoco.MjData(a), mujoco.MjData(b)
    da.qvel[:] = db.qvel[:] = np.random.default_rng(0).normal(0, 0.5, a.nv)
    for _ in range(50):
        mujoco.mj_step(a, da)
        mujoco.mj_step(b, db)
    assert db.qpos == pytest.approx(da.qpos, abs=1e-9)


def test_transmissions_drive_with_their_reduction_and_mimics_couple(tmp_path):
    _, _, walker, _ = _round_trip("walker.cdrf", tmp_path / "w")
    gears = sorted(d.gear for nt in walker.space.node_types.values() for d in (nt.drives or {}).values())
    assert gears and set(gears) == {0.93}
    _, _, gripper, _ = _round_trip("gripper.cdrf", tmp_path / "g")
    assert {h.kind for h in gripper.space.hyperedge_types.values()} == {"coupling"}  # one per mimic


def test_a_package_mesh_is_refused(tmp_path):
    (tmp_path / "r.urdf").write_text(
        '<robot name="r"><link name="a"><collision><geometry><mesh filename="package://x/m.stl"/></geometry>'
        '</collision></link></robot>')
    with pytest.raises(cdrf.ValidationError, match="package"):
        read_urdf(tmp_path / "r.urdf")


def test_the_cli_reads_a_urdf(tmp_path):
    from cdrf.cli import main
    path = urdf.save(urdf.convert(cdrf.read(ROOT / "examples" / "walker.cdrf")), tmp_path / "w.urdf")
    assert main(["import", str(path)]) == 0
    assert not cdrf.validate(cdrf.read(tmp_path / "w.cdrf"))
