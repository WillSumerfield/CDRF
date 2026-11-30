"""SPEC.md is generated from the wiki's Reference pages, and one page shows the walker in full; both must match."""
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_spec_matches_reference_pages():
    build = runpy.run_path(str(ROOT / "wiki" / "build_spec.py"))["build"]
    assert (ROOT / "SPEC.md").read_text() == build(), "SPEC.md is stale: run python3 wiki/build_spec.py"


def test_complete_example_is_the_walker():
    page = (ROOT / "wiki" / "content" / "Complete example.md").read_text()
    walker = (ROOT / "examples" / "walker.cdrf").read_text().strip()
    assert f"```json\n{walker}\n```" in page, "Complete example.md is stale: paste in examples/walker.cdrf"
