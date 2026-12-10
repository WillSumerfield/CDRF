---
title: Writing a space
tags: [leaf]
---
## Summary
A walk through writing a small space by hand, ending with a robot you can convert. We'll build a two-part arm: a
fixed base and a link that swings on it.

## Details
**1. Name it and set the version.**

```json
{"cdrf": "2.0", "space": {"name": "me/arm", "node_types": {}, "edge_types": {}}}
```

**2. Add a material** so shapes have mass. See [[Materials]].

```json
"materials": {"pla": {"density": 1250, "friction": {"static": 0.6, "dynamic": 0.5}}}
```

**3. Add the parts.** The base is a box welded to the world (an [[Anchors|anchor]] with no joints) with one port on
top. The link is a capsule whose length is a free [[Features|feature]], with a motor.

```json
"node_types": {
  "Base": {"torso": true,
           "features": {"anchor": {"type": "anchor", "default": "fixed", "values": {"fixed": {"joints": []}}}},
           "ports": {"top": {"xyz": [0, 0, 0.02]}},
           "body": {"collision": [{"box": {"size": [0.06, 0.06, 0.04]}, "material": "pla"}]}},
  "Link": {"features": {"length": {"type": "real", "min": 0.05, "max": 0.2, "default": 0.1}},
           "ports": {"in": {}},
           "body": {"collision": [{"frame": {"xyz": [0, 0, "${length/2}"]},
                                   "capsule": {"radius": 0.01, "length": "${length}"}, "material": "pla"}]},
           "drives": {"main": {"control": "torque", "effort": 2, "axis": [0, 1, 0], "limit": [-1.5, 1.5]}}}}
```

**4. Allow the join.** One [[Concepts/Space/Edge types/index|edge type]]: a link on the base's top, swung by the
link's own motor.

```json
"edge_types": {"base_link": {"parent": "Base", "parent_port": "top", "child": "Link",
                             "joints": [{"type": "revolute", "driver": "child"}]}}
```

**5. Check the space.** Put steps 1–4 together in `arm.cdrf`, with the sections above inside `space`, and run
`cdrf check arm.cdrf` (or `cdrf.validate`). Fix what it reports; a valid file prints nothing.

**6. Add a graph.** Name the space by its hash (`cdrf hash arm.cdrf`), then the parts and the join. `graphs` sits beside `space`, not inside it, and holds each robot by name:

```json
"graphs": {"arm": {"space": {"name": "me/arm", "hash": "sha256:…"}, "torso": "base",
                   "nodes": {"base": {"type": "Base"}, "arm": {"type": "Link", "features": {"length": 0.15}}},
                   "edges": {"e0": {"type": "base_link", "parent": "base", "parent_port": "top", "child": "arm"}}}}
```

**7. Convert.** `cdrf convert arm.cdrf --to mjcf` writes `arm.xml`. Read its sidecar, `arm.xml.json`, for what was
defaulted, emulated or dropped.

## Rules
- Every frame inside a node type is in its node frame; check port positions against where the shapes are.
- Write the hash last: any change to the space changes it.
- To make a space searchable by codesigner, follow the [[Chain profile]].

## Relates To
- [[Guides/index|Guides]]: parent
- [[Concepts/Space/index|Space]]: every part used here
- [[Command line]]: check, hash, convert
