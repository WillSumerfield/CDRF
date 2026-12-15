---
title: Python API
tags: [leaf]
---
## Summary
Everything CDRF does is a call in the `cdrf` package: read a file, check it, hash its space, resolve it to numbers
and convert it.

```python
import cdrf
from cdrf.convert import vsim, mjcf, urdf

doc = cdrf.read("examples/walker.cdrf")     # schema-checked; frozen dataclasses
cdrf.validate(doc)                           # [] or every problem, each with a JSON Pointer
cdrf.space_hash(doc.space)                   # "sha256:…"
r = cdrf.resolve(doc)                        # numbers only
r.nodes["l0"].body.mass, r.edges["e0"].joints[0].axis
r.layout().base, r.layout().pose["f0"]       # the tree layout
mjcf.save(mjcf.convert(r), "out/walker.xml") # file + meshes + sidecar
```

## Details
| Call | Does |
|---|---|
| `cdrf.read(path \| text \| dict, schema=True, search=())` | parse and schema-check, raising `ValidationError` on a broken schema (`schema=False` skips the check, for JSON a program built itself); returns a `CDRF` (`space`, `graphs` by name, `meta`, `base`) |
| `cdrf.derive(source, name, overrides=(), **fields)` | a new document containing the effective derived Space and no inherited graphs; field edits merge, lists replace, and ordered overrides select owned declarations |
| `cdrf.write(doc)` / `cdrf.save(doc, path)` | to JSON text / to a file, copying its assets beside it |
| `cdrf.validate(doc, search=(), names=None, full=True)` | every problem, as `Problem` strings with a `pointer`; the graphs (`names`, default all) are checked only once the space is valid. `full=False` checks only graph structure (types, ports, patterns, `where`, one edge per port, members, root, node counts and tree depth) and trusts the space: about 10× faster, for a search checking many candidates |
| `cdrf.check(doc)` | raise `ValidationError` unless valid |
| `doc.with_node_type(name, t)`, `with_edge_type`, `with_hyperedge_type` | a new document with the type set, or removed when `t` is `None` |
| `doc.with_feature(type, feature, f=None, kind="node", **fields)` | a new document with the feature replaced by `f`, or its fields (`default`, `min`, `max`, `value`…) changed |
| `doc.with_parameter(name, p=None, remove=False, **fields)` / `doc.with_setting("mujoco.integrator", v)` | a new document with a space parameter or setting changed |
| `doc.with_graph(name, g)` | a new document with graph `name` set (pointed at its space) or dropped (`None`) |
| `doc.hash` | the [[Space hash]] |
| `cdrf.GraphBuilder(doc)` | `.node(id, type, features, root=False)`, `.edge(parent, child, parent_port, child_port, type=None)` (`None`: the first declared edge type that takes the join), `.hyperedge(...)`, then `.build()` → a `Graph` |
| `cdrf.space_hash(space)` | the [[Space hash]] |
| `cdrf.resolve(doc, name=None, search=(), check_space=True)` | graph `name` (default: the only one) as a `Resolved`: see [[Resolve]] |
| `cdrf.resolve_many(doc, names=None, search=(), check_space=True)` | a `ResolvedBatch` of `doc`'s graphs `names` (default: all); `batch[i]` is graph `names[i]` as a `Resolved`: see [[Resolve]] |
| `Resolved.layout()` | the tree: see [[Layout]] |
| `cdrf.convert.<vsim\|mjcf\|urdf>.convert(doc_or_resolved, strict=False)` (a doc must hold one graph) | a body object with the file text and its sidecar; VSim also takes `frames="base"\|"joint"`, and `names=` / `order=` callables that rename and sort its elements |
| `cdrf.convert.<…>.save(body, path)` | write the file and `<path>.json`; MJCF and URDF also copy meshes beside it |

Import a converter before using it: `from cdrf.convert import vsim`.

Every edit returns a new document and leaves the old one as it was: a space edit makes a new space, re-hashed, and re-points every graph the document holds.

`search` is a list of directories where spaces (a graph's, or imports) are found by name and hash.

## Rules
From the folder holding the package's `pyproject.toml`:
- Install: `uv pip install .` (brings `jsonschema`, `rfc8785`, `trimesh` and `numpy`).
- Tests: `pytest tests`, with the `dev` dependency group installed (`pytest`, `mujoco`).

## Relates To
- [[Guides/index|Guides]]: parent
- [[Pipeline/index|Pipeline]]: what each call does
- [[Command line]]: the same steps as commands
