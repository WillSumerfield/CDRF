---
title: Body
tags: [node]
---
> **Lives in:** the [[Concepts/Space/index|space]], on a [[Concepts/Space/Node types/index|node type]].

## Summary
A body is what a part is physically made of: the shapes it collides with, the shapes it's drawn with, and its mass.
The walker's knee is a capsule of plastic, as long as the knee's `length`:

```json
"body": {"collision": [{"frame": {"xyz": ["${length/2}", 0, 0], "rpy": [0, "${pi/2}", 0]},
                        "capsule": {"radius": "${radius}", "length": "${length}"}, "material": "plastic"}],
         "visual":    [{"frame": {…}, "capsule": {…}, "color": [0.8, 0.3, 0.2, 1]}]}
```

A part with no body is massless: a pure connector.

## Details
- **Rigid** bodies have `collision` shapes, `visual` shapes (the collision shapes are drawn when there are none),
  an optional explicit `inertial`, and an optional `scale` for meshes. See [[Shapes]] and [[Mass and inertia]].
- **Deformable** bodies are a tetrahedral volume, a shell or a cable, made of an elastic material. See
  [[Deformable bodies]].

## Rules
- A body with collision shapes but no mass anywhere (no density, no inertial) is refused.

## Reference
- [[Reference/04 Node types#6.3 Body|§6.3 Body]]

## Contains
- [[Shapes]]: collision and visual geometry
- [[Mass and inertia]]: density, explicit inertials, scaling
- [[Deformable bodies]]: volumes, shells, cables

## Relates To
- [[Concepts/Space/Node types/index|Node types]]: parent
- [[Materials]]: what shapes are made of
