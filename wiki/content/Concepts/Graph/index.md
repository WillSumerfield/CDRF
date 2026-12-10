---
title: Graph
tags: [node]
---
> **Lives in:** the graph. It *is* the graph.

## Summary
A graph is one robot: these parts, joined like this, with these settings. Where the [[Concepts/Space/index|space]]
says what's allowed, the graph says what is. A design search produces graphs; a converter turns one into a simulator
file.

The walker's graph is a torso with two legs, a two-knee leg ending in a flat foot and a one-knee leg ending in a
spotted ball foot:

```json
"graphs": {"walker": {"space": {"name": "examples/walker", "hash": "sha256:c125…"},
                      "parameters": {"scale": 1.0},
                      "shared": {"Knee": {"radius": 0.006}},
                      "nodes": {"torso": {"type": "Torso", "features": {"anchor": "planar"}},
                                "l0": {"type": "Knee", "features": {"length": 0.05}}, "l1": {"type": "Knee", …},
                                "f0": {"type": "Foot/Flat"}, "r0": {"type": "Knee"}, "f1": {"type": "Foot/Ball", …}},
                      "edges": {"e0": {"type": "torso_knee", "parent": "torso", "parent_port": "slot0", "child": "l0"},
                                "e1": {"type": "knee_knee", "parent": "l0", "child": "l1"}, …}}}
```

## Details
- **Named.** A file holds its graphs by name under `graphs`, any number of them, all of one space.
- **Its space.** A graph always names its space by name and [[Space hash]]; `path` may say where to find it. If the
  same file holds a space, that's the one, and the two must agree.
- **Contents:** [[Nodes]] (parts), [[Edges]] (joins), [[Hyperedges]] (couplings and tendons), plus values for free
  [[Parameters]] and shared features. How each value is found is on [[Feature values]].
- **Torso.** `torso` names the node the robot is built out from. See [[Torso]].
- **No root, no tree.** Edges have a parent and child end, but a graph may branch, loop or be in pieces. Tree
  converters pick a base and lay it out; see [[Layout]].

## Rules
A graph is valid when all of these hold. `cdrf check` reports every failure, not just the first (but a broken file
or an invalid space stops it before the graph):
1. its space is found and its hash matches;
2. every type it names exists;
3. every value is in range, no fixed feature is set, no shared feature is set per node, and every
   [[Constraints|constraint]] holds;
4. every edge's nodes and ports exist and fit its edge type, `where` included, and `initial` has one entry per joint;
5. no port has two edges;
6. every hyperedge's members fit their roles, the sites, joints and drives it names exist, and
   [[Couplings|couplings]] and [[Tendons|tendons]] follow their rules;
7. every expression gives the kind of value its field needs;
8. every drive a joint names exists on its driver;
9. its `torso`, if given, has a type with `torso: true`.

Branches, cycles and disconnected graphs are all valid; a converter may still refuse what its simulator can't build.

## Reference
- [[Reference/08 Graph|§10 Graph]]

## Contains
- [[Nodes]]: parts
- [[Edges]]: joins
- [[Hyperedges]]: couplings, tendons, linkages
- [[Feature values]]: how each value is found

## Relates To
- [[Concepts/index|Concepts]]: parent
- [[Concepts/Space/index|Space]]: what the graph draws from
- [[Pipeline/index|Pipeline]]: what happens to a graph
