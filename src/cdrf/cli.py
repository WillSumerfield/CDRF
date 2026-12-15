"""`cdrf`: check, hash, convert and summarise `.cdrf` files.

    cdrf check F                                    every problem, one per line; exit 1 if any
    cdrf hash F                                     the space hash, and whether each graph names it
    cdrf convert F --to vsim|mjcf|urdf [-o OUT] [--graph G]  the simulator file, its meshes and its sidecar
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
from .model import CDRF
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
    bad = 0
    for name, g in (doc.graphs or {}).items():
        if g.space.hash == h:
            print(f"graph {name}: matches")
        else:
            print(f"graph {name}: names {g.space.hash}, which does not match")
            bad = 1
    return bad


def _convert(args) -> int:
    doc = read(args.file)
    if not doc.graphs:
        raise ValueError(f"{args.file} holds only a space; convert needs a graph")
    if args.graph is None and len(doc.graphs) > 1:
        raise ValueError(f"{args.file} holds {len(doc.graphs)} graphs; name one with --graph")
    target = import_module(f"cdrf.convert.{args.to}")
    out = args.output or args.file.with_suffix(EXTENSIONS[args.to])
    body = target.convert(resolve(doc, args.graph), strict=args.strict)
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
                         "node_type": lambda: "node_type " + t.value,
                         "graph": lambda: "graph " + t.value}.get(t.type, lambda: _feature(t))()
                print(f"  {name}: {shown}")
                continue
            print(f"  {name}")
            for f, d in (t.features or {}).items():
                if not d.fixed:
                    print(f"    {f}: {_feature(d)}")
    for name in doc.graphs or {}:
        _inspect_graph(name, resolve(doc, name))
    return 0


def _inspect_graph(name: str, r) -> None:
    """Print one resolved graph's summary.

    - `name`: the graph's name in the file.
    - `r`: the graph, resolved.
    """
    print(f"graph {name}: {len(r.nodes)} nodes, {len(r.edges)} edges, {len(r.hyperedges)} hyperedges"
          + (f", root {r.root}" if r.root else ""))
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


def _space(doc: CDRF):
    """`doc`'s space, or the one its first graph's `path` finds."""
    if doc.space is not None:
        return doc.space
    ref = next(iter(doc.graphs.values())).space
    found = find_space(ref, doc.base, ())
    if found is None or found.space is None:
        raise ValueError(f"space {ref.name!r} {ref.hash} not found")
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
                            ("hash", _hash, "print the space hash; exit 1 if a graph names another"),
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
            p.add_argument("--graph", help="the graph to convert; default the file's only graph")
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
