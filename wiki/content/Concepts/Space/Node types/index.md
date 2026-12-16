---
title: Node types
tags: [node]
---
> **Lives in:** the [[Concepts/Space/index|space]]. A graph [[Nodes|node]] is one part of a type.

## Summary
A node type is a kind of part: a knee, a foot, a torso. It says what the part looks like, what it weighs, where
other parts plug into it, what it can sense and what motors it carries. Every knee in a robot is a node of the one
`Knee` type, each with its own feature values.

The walker's knee, cut down:

```json
"Knee": {
  "features": {"length": {…}, "radius": {…}},
  "ports":  {"in": {}, "out": {"xyz": ["${length}", 0, 0]}},
  "sites":  {"tip": {"xyz": ["${length}", 0, 0], "sensor": {"kind": "force"}}},
  "body":   {"collision": [{"capsule": {"radius": "${radius}", "length": "${length}"}, "material": "plastic", …}]},
  "drives": {"main": {"control": "torque", "gear": 0.93, "effort": 3.4, "axis": [0, 1, 0], "limit": [-1.5, 1.5]}}}
```

## Details
Every field is optional, and every frame inside a node type is in its **node frame**.

- **`features`**: its knobs. See [[Features]].
- **`tags`**: author-defined classifications, such as `motor` and `sensor`, selected with `#motor`. See [[Patterns]].
- **`ports`**: where edges attach. See [[Ports]].
- **`sites`**: frames for sensors, tendon routes and thrust. See [[Sites]] and [[Sensors]].
- **`body`**: what it's made of, rigid or deformable. With none, the part is massless. See
  [[Concepts/Space/Node types/Body/index|Body]].
- **`drives`**: its actuators; joints say which drive turns them. See [[Drives]].
- **`root: true`**: this type may be the part a robot is built out from. See [[Root]].
- **An `anchor` feature**: how its nodes may be held to the world. See [[Anchors]].

Names may contain `/` to group a family (`Foot/Flat`, `Foot/Ball`) for [[Patterns]] to match.

## Rules
- Port and site ids are unique within the type; drive names are identifiers.
- A body with collision shapes but no mass anywhere is refused.
- Expressions read the type's own features and [[Parameters]] only.

## In simulators
A node becomes a link (VSim, URDF) or body (MJCF) named by its node id, unless a rigid edge merges it into its
parent's link. See [[Output names]].

## Reference
- [[Reference/04 Node types|§6 Node types]]

## Contains
- [[Ports]]: attachment frames
- [[Sites]]: frames for sensors, tendons, thrust
- [[Sensors]]: what a site can measure
- [[Concepts/Space/Node types/Body/index|Body]]: shapes, mass, deformables
- [[Drives]]: actuators
- [[Anchors]]: holding a node to the world
- [[Root]]: the part a robot is built out from

## Relates To
- [[Concepts/Space/index|Space]]: parent
- [[Nodes]]: one part of a type, in a graph
- [[Concepts/Space/Edge types/index|Edge types]]: how node types join
