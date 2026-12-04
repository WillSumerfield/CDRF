"""`cdrf`: check, hash, convert and summarise `.cdrf` files.

    cdrf check F                                    every problem, one per line; exit 1 if any
    cdrf hash F                                     the space hash, and whether a graph names it
    cdrf convert F --to vsim|mjcf|urdf [-o OUT]     the simulator file, its meshes and its sidecar
    cdrf inspect F                                  a plain-text summary
    cdrf import F [-o OUT] [--name NAME]            a MuJoCo (.xml) or URDF (.urdf) robot as a starting .cdrf
"""
from __future__ import annotations

import argparse
import sys
import json
from collections import Counter
from importlib import import_module
from pathlib import Path

from .files import Problem, ValidationError, read
from .hashing import space_hash
from .model import Document
from .resolve import resolve
from .space import find_space
from .validate import validate

EXTENSIONS = {"vsim": ".vsim", "mjcf": ".xml", "urdf": ".urdf"}
_DOFS = {"spherical": 3, "universal": 2}


def _import(args) -> int:
    from .files import save
    if args.file.suffix == ".urdf":
        from .importers.urdf import read_urdf as reader
    else:
        from .importers.mjcf import read_mjcf as reader
    doc, report = reader(args.file, name=args.name)
    out = args.output or args.file.with_suffix(".cdrf")
    save(doc, out)
    for e in report:
        print(f"{e['where']}: {e['what']} ({e['how']})")
    print(f"wrote {out}")
    return 0


def _check(args) -> int:
    try:
        problems = validate(read(args.file))
    except ValidationError as e:
        problems = e.problems
    except ValueError as e:  # not JSON, or not UTF-8
        problems = [Problem("", str(e))]
    for p in problems:
        print(p)
    return int(bool(problems))


def _hash(args) -> int:
    doc = read(args.file)
    space = _space(doc)
    h = space_hash(space)
    print(h)
    if doc.graph is None:
        return 0
    ref = doc.graph.space
    if ref.hash == h:
        print("graph: matches")
        return 0
    print(f"graph: names {ref.hash}, which does not match")
    return 1


def _convert(args) -> int:
    doc = read(args.file)
    if doc.graph is None:
        raise ValueError(f"{args.file} holds only a space; convert needs a graph")
    target = import_module(f"cdrf.convert.{args.to}")
    out = args.output or args.file.with_suffix(EXTENSIONS[args.to])
    body = target.convert(doc, strict=args.strict)
    out.parent.mkdir(parents=True, exist_ok=True)
    target.save(body, out)
    counts = Counter(e["action"] for e in body.sidecar["report"])
    print(f"{out} ({out}.json reports {', '.join(f'{n} {a}' for a, n in sorted(counts.items())) or 'nothing'})")
    return 0


def _inspect(args) -> int:
    doc = read(args.file)
    space = _space(doc)
    print(f"space {space.name} {space_hash(space)}")
    for label, types in (("parameters", space.parameters), ("node types", space.node_types),
                         ("edge types", space.edge_types), ("hyperedge types", space.hyperedge_types)):
        if not types:
            continue
        print(f"{label}:")
        for name, t in types.items():
            if label == "parameters":
                shown = {"group": lambda: "group " + " ".join(t.value),
                         "tree": lambda: "tree " + json.dumps(t.value)}.get(t.type, lambda: _feature(t))()
                print(f"  {name}: {shown}")
                continue
            print(f"  {name}")
            for f, d in (t.features or {}).items():
                if not d.fixed:
                    print(f"    {f}: {_feature(d)}")
    if doc.graph is None:
        return 0
    r = resolve(doc)
    print(f"graph: {len(r.nodes)} nodes, {len(r.edges)} edges, {len(r.hyperedges)} hyperedges"
          + (f", torso {r.torso}" if r.torso else ""))
    for n in r.nodes.values():
        print(f"  {n.id}: {n.type}" + (f", anchor {n.anchor.option}" if n.anchor else ""))
    for e in r.edges.values():
        print(f"  {e.id}: {e.type}, {e.parent}.{e.parent_port} -> {e.child}.{e.child_port}")
    for h in r.hyperedges.values():
        print(f"  {h.id}: {h.type}, " + ", ".join(f"{role}={m}" for role, m in h.members.items()))
    joints = [j for e in r.edges.values() for j in e.joints]
    mounts = [j for n in r.nodes.values() if n.anchor for j in n.anchor.joints]
    mass = sum(n.body.mass.mass for n in r.nodes.values() if n.body is not None and n.body.mass is not None)
    print(f"mass: {mass:.6g} kg")
    print(f"DoFs: {_dofs(joints)} in edges, {_dofs(mounts)} in anchors")
    return 0


def _space(doc: Document):
    """`doc`'s space, or the one its graph's `path` finds."""
    if doc.space is not None:
        return doc.space
    found = find_space(doc.graph.space, doc.base, ())
    if found is None or found.space is None:
        raise ValueError(f"space {doc.graph.space.name!r} {doc.graph.space.hash} not found")
    return found.space


def _feature(f) -> str:
    """A feature in one phrase: type, range or values, and its value or default."""
    parts = [f.type]
    if f.min is not None or f.max is not None:
        parts.append(f"[{'-inf' if f.min is None else f.min}, {'inf' if f.max is None else f.max}]")
    if f.values:
        parts.append("{" + ", ".join(f.values) + "}")
    parts.append(f"= {f.value} (fixed)" if f.fixed else f"default {f.default}")
    return " ".join(parts + ["shared"] * bool(f.shared))


def _dofs(joints) -> int:
    return sum(_DOFS.get(j.type, 1) for j in joints)


def main(argv=None) -> int:
    """Run one command and return its exit code: 1 for a problem, 2 for bad usage.

    - `argv`: arguments without the program name; `None` reads `sys.argv`.
    """
    parser = argparse.ArgumentParser(prog="cdrf", description="Check, hash, convert and summarise CDRF files.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, run, text in (("check", _check, "list every problem; exit 1 if any"),
                            ("hash", _hash, "print the space hash; exit 1 if the graph names another"),
                            ("convert", _convert, "write a simulator file, its meshes and its sidecar"),
                            ("inspect", _inspect, "print a summary"),
                            ("import", _import, "read a MuJoCo or URDF robot into a starting .cdrf")):
        p = sub.add_parser(name, help=text, description=text)
        p.add_argument("file", type=Path, help="a .urdf file, else MJCF" if name == "import" else "a .cdrf file")
        p.set_defaults(run=run)
        if name == "convert":
            p.add_argument("--to", required=True, choices=list(EXTENSIONS))
            p.add_argument("-o", "--output", type=Path, help="default: the input with the target's extension")
            p.add_argument("--strict", action="store_true", help="refuse to emulate or drop anything")
        if name == "import":
            p.add_argument("-o", "--output", type=Path, help="default: the input with .cdrf")
            p.add_argument("--name", help="the space's name; default import/<model name>")
    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (ValueError, OSError) as e:
        print(f"cdrf: error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
