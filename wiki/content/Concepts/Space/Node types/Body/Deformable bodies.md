---
title: Deformable bodies
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]], in a [[Concepts/Space/Node types/Body/index|body]].

## Summary
A deformable body bends and squashes instead of staying rigid: a silicone fingertip pad, a cloth, a cable. The
gripper's soft pad is a short silicone cable:

```json
"body": {"deformable": {"kind": "cable", "material": "silicone", "length": 0.01, "radius": 0.004, "segments": 4}}
```

## Details
| `kind` | Needs |
|---|---|
| `volume` | a tetrahedral `mesh` (Gmsh `.msh` or `.vtk`) |
| `shell` | a triangle surface `mesh` and a `thickness` |
| `cable` | `length`, `radius`, `segments`; laid along the node's +x |

- Its material must have `elastic` (Young's modulus, Poisson's ratio, damping). See [[Materials]].
- Mass is density × volume. [[Resolve]] works it out for cables only so far.
- Ports attach to the mesh vertices within 1 mm of the port origin, or the nearest vertex.

## Rules
- The material must have `elastic`.

## In simulators
No converter writes deformables yet: all three report them. CDRF holds them so a space can describe the part now
and a converter can build it later. VSim builds deformables only through its API, which the [[Sidecar]] is meant to
carry.

## Reference
- [[Reference/04 Node types#6.3 Body|§6.3 Body]] (deformable)

## Relates To
- [[Concepts/Space/Node types/Body/index|Body]]: parent
- [[Materials]]: `elastic`
