# cdrf

**CDRF** (Co-Design Robot Format) is a JSON format for co-designed robots. A **space** describes the parts a
robot may be built from and how they may join: node, edge and hyperedge types, their features, materials, drives,
sensors, collision rules and constraints. A **graph** is one robot drawn from a space. Converters write a graph as a
simulator file (VSim, MJCF, URDF).

**[Read the wiki](https://willsumerfield.github.io/CDRF/)**, or go straight to a
[complete example](https://willsumerfield.github.io/CDRF/complete-example).

```
pip install git+https://github.com/WillSumerfield/CDRF.git
```

- [wiki/](wiki/): the wiki's source: what each part is, guides, and the normative Reference pages (to build it, see
  [wiki/README.md](wiki/README.md))
- [SPEC.md](SPEC.md): the Reference pages as one file, generated from them
- [src/cdrf/schema/cdrf.schema.json](src/cdrf/schema/cdrf.schema.json): its structure, as JSON Schema 2020-12
- [examples/](examples/): a planar walker and a tendon-driven gripper

```python
import cdrf

doc = cdrf.read("examples/walker.cdrf")     # schema-checked; frozen dataclasses
cdrf.validate(doc)                           # [] or every problem, each with a JSON Pointer
cdrf.space_hash(doc.space)                   # "sha256:…" (SPEC §12)
r = cdrf.resolve(doc)                        # numbers only: nodes, edges, hyperedges, collision
r.nodes["l0"].body.mass, r.edges["e0"].joints[0].axis
r.layout().base, r.layout().pose["f0"]       # SPEC §11.2 tree layout for converters
```

**Status:** core (read, write, validate, hash, resolve, layout) implements CDRF 4.0, with converters to VSim
(`cdrf.convert.vsim`), MJCF (`cdrf.convert.mjcf`) and URDF (`cdrf.convert.urdf`): `convert(doc)` then
`save(body, path)`, which writes the file and its sidecar (SPEC §11); MJCF and URDF also copy
meshes beside it.

The `cdrf` command does the same without Python:

```
cdrf check examples/walker.cdrf
cdrf hash examples/walker.cdrf
cdrf inspect examples/walker.cdrf
cdrf convert examples/walker.cdrf --to mjcf -o out/walker.xml
```

Depends on `jsonschema` (structure checks), `rfc8785` (the hash), and `trimesh`, `scipy` and `numpy` (mesh mass
properties), plus `starlark-pyo3==2026.1.3` (expression execution).

```
uv run --group dev pytest
```

CDRF 4.0 uses Starlark throughout and rejects 3.0 documents. See
[`examples/budgets.cdrf`](examples/budgets.cdrf) and its pinned
[`formulas/budgets.star`](examples/formulas/budgets.star) for generic sums, branch budgets,
measurements and structured violations. No legacy evaluator or automatic conversion is included.
