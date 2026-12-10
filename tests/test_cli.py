"""The `cdrf` command, as a subprocess: exit codes, output and the files it writes."""
import json
import subprocess
import sys

import pytest

from cdrf_testutil import ROOT

WALKER = ROOT / "examples" / "walker.cdrf"


def run(*args, cwd=None):
    return subprocess.run([sys.executable, "-m", "cdrf.cli", *map(str, args)], capture_output=True, text=True,
                          cwd=cwd)


def edited(tmp_path, edit, name="edited.cdrf"):
    """The walker with `edit` applied to its JSON, written to `tmp_path`."""
    data = json.loads(WALKER.read_text())
    edit(data)
    path = tmp_path / name
    path.write_text(json.dumps(data))
    return path


@pytest.mark.parametrize("name", ["walker", "gripper"])
def test_check_passes_the_examples(name):
    r = run("check", ROOT / "examples" / f"{name}.cdrf")
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")


def test_check_lists_every_graph_problem_with_its_pointer(tmp_path):
    def edit(d):
        d["graphs"]["walker"]["edges"]["e1"]["parent_port"] = "tip"
        d["graphs"]["walker"]["nodes"]["l0"]["features"]["length"] = 5
    r = run("check", edited(tmp_path, edit))
    pointers = [line.split(": ")[0] for line in r.stdout.splitlines()]
    assert r.returncode == 1
    assert {"/graphs/walker/edges/e1/parent_port", "/graphs/walker/nodes/l0/features/length"} <= set(pointers)


def test_check_reports_a_broken_schema_and_broken_json(tmp_path):
    r = run("check", edited(tmp_path, lambda d: d["space"].update(nope=1)))
    assert r.returncode == 1 and r.stdout.startswith("/space: ")
    bad = tmp_path / "bad.cdrf"
    bad.write_text("{")
    r = run("check", bad)
    assert r.returncode == 1 and r.stdout.startswith("/: ") and "Traceback" not in r.stderr


def test_a_missing_file_is_an_error_not_a_traceback(tmp_path):
    r = run("check", tmp_path / "none.cdrf")
    assert r.returncode == 1 and r.stderr.startswith("cdrf: error:")


def test_hash_says_whether_the_graph_matches(tmp_path):
    h = json.loads(WALKER.read_text())["graphs"]["walker"]["space"]["hash"]
    r = run("hash", WALKER)
    assert (r.returncode, r.stdout.split("\n")[0]) == (0, h) and "matches" in r.stdout
    r = run("hash", edited(tmp_path, lambda d: d["space"]["parameters"]["scale"].update(max=3.0)))
    assert r.returncode == 1 and "does not match" in r.stdout and not r.stdout.startswith(h)
    r = run("hash", edited(tmp_path, lambda d: d.pop("graphs")))
    assert (r.returncode, r.stdout) == (0, h + "\n")


def test_hash_and_inspect_find_a_graph_only_files_space(tmp_path):
    edited(tmp_path, lambda d: d.pop("graphs"), "space.cdrf")

    def edit(d):
        del d["space"]
        d["graphs"]["walker"]["space"]["path"] = "space.cdrf"
    graph = edited(tmp_path, edit)
    assert run("hash", graph).returncode == 0
    assert "space examples/walker" in run("inspect", graph).stdout


@pytest.mark.parametrize("target, ext", [("vsim", ".vsim"), ("mjcf", ".xml"), ("urdf", ".urdf")])
def test_convert_writes_the_file_and_sidecar(tmp_path, target, ext):
    out = tmp_path / "new" / f"w{ext}"
    r = run("convert", WALKER, "--to", target, "-o", out)
    assert r.returncode == 0, r.stderr
    assert out.is_file()
    assert json.loads((out.parent / (out.name + ".json")).read_text())["target"] == target


def test_convert_defaults_to_the_inputs_name(tmp_path):
    path = edited(tmp_path, lambda d: None, "w.cdrf")
    assert run("convert", path, "--to", "mjcf", cwd=ROOT).returncode == 0
    assert (tmp_path / "w.xml").is_file() and (tmp_path / "w.xml.json").is_file()


def test_convert_refuses_a_space_and_strict_losses_without_writing(tmp_path):
    out = tmp_path / "out.vsim"
    r = run("convert", edited(tmp_path, lambda d: d.pop("graphs")), "--to", "vsim", "-o", out)
    assert r.returncode == 1 and "only a space" in r.stderr
    r = run("convert", WALKER, "--to", "vsim", "--strict", "-o", out)
    assert r.returncode == 1 and "(dropped)" in r.stderr
    assert not out.exists()


def test_inspect_summarises_space_and_graph():
    r = run("inspect", WALKER)
    assert r.returncode == 0, r.stderr
    assert "length: real [0.01, 0.08] default 0.05" in r.stdout
    assert "e0: torso_knee, torso.slot0 -> l0.in" in r.stdout
    assert "graph walker: 6 nodes, 5 edges, 0 hyperedges" in r.stdout
    assert "DoFs: 5 in edges, 3 in anchors" in r.stdout
