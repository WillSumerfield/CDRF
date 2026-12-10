import json

import pytest

import cdrf
from cdrf_testutil import FIXTURES, ROOT, walker  # noqa: F401 (fixtures)

FILES = [ROOT / "examples" / "walker.cdrf", ROOT / "examples" / "gripper.cdrf",
         *sorted(FIXTURES.rglob("*.cdrf"))]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_round_trip(path):
    d = cdrf.read(path)
    assert json.loads(cdrf.write(d)) == json.loads(path.read_text())
    assert cdrf.read(cdrf.write(d)) == d
    assert cdrf.write(cdrf.read(cdrf.write(d))) == cdrf.write(d)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_every_file_is_valid(path):
    assert cdrf.validate(cdrf.read(path)) == []


def test_typed_model(walker):
    d = cdrf.read(walker)
    knee = d.space.node_types["Knee"]
    assert knee.features["length"].default == 0.05 and not knee.features["length"].fixed
    assert knee.drives["main"].dynamics.damping == 0.137
    assert d.space.node_types["Torso"].features["anchor"].values["free"] is None
    assert d.graphs["walker"].edges["e3"].initial == [-0.5] and d.graphs["walker"].edges["e0"].ports == ("slot0", "in")


def test_schema_failure_names_its_pointer(walker):
    walker["space"]["node_types"]["Knee"]["drivez"] = {}
    with pytest.raises(cdrf.ValidationError) as e:
        cdrf.read(walker)
    assert any(p.pointer == "/space/node_types/Knee" and "drivez" in p.message for p in e.value.problems)


def test_reading_without_the_schema_decodes_the_same_document(walker):
    assert cdrf.read(walker, schema=False) == cdrf.read(walker)


def test_writer_keeps_scalar_arrays_on_one_line(walker):
    text = cdrf.write(cdrf.read(walker))
    assert '"size": [0.02, 0.012, 0.004]' in text
