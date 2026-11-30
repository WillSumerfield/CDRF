---
title: Shapes
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]], in a [[Concepts/Space/Node types/Body/index|body]].

## Summary
Shapes are the geometry of a part: boxes, spheres, capsules, meshes. **Collision** shapes are what the simulator
bumps into things with; **visual** shapes are what it draws. The walker's flat foot is one small box:

```json
"collision": [{"frame": {"xyz": [0.01, 0, 0]}, "box": {"size": [0.02, 0.012, 0.004]},
               "material": "plastic", "friction": {"static": 1.5, "dynamic": 1.2}}]
```

## Details
| Geometry | Fields | Notes |
|---|---|---|
| `box` | `size` | full extents, centred |
| `sphere` | `radius` | |
| `cylinder` | `radius`, `length` | axis along z |
| `capsule` | `radius`, `length` | axis along z; `length` excludes the round caps |
| `ellipsoid` | `radii` | |
| `mesh` | `path`, `convex` | an [[Assets\|asset]], in metres. `convex`: `hull` (default), `decompose`, or `exact` |

- **Collision shape**: a `frame`, one geometry, and optionally a `material`, per-shape overrides of its contact
  fields and `density`, and a collision `group`.
- **Visual shape**: a `frame`, one geometry, and a `color` (rgba, 0–1) and/or `texture`.
- All frames are in the node frame; geometry is centred on its shape frame.

## Rules
- Exactly one geometry per shape.
- A non-uniform body `scale` on a mesh whose frame is rotated against the node axes is refused (it would shear).

## In simulators
| | VSim | MJCF | URDF |
|---|---|---|---|
| `cylinder` | built as a capsule (emulated, reported) | cylinder | cylinder |
| `capsule` | capsule | capsule | cylinder + two spheres (emulated) |
| `ellipsoid` | reported, not written | ellipsoid | reported, not written |
| `mesh` | convex hull; absolute path | convex hull; copied beside the file | up to the loader, reported; copied beside the file |
| `color` | reported | `rgba` | `<color>` |
| `texture` | reported | reported | reported |
| `group` | reported | reported | reported |

## Reference
- [[Reference/04 Node types#6.3 Body|§6.3 Body]]

## Relates To
- [[Concepts/Space/Node types/Body/index|Body]]: parent
- [[Materials]]: what a shape is made of
- [[Collision]]: groups and exclusions
- [[Cylinders become capsules in VSim]]: the VSim emulation
