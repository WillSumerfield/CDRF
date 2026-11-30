---
title: Mass and inertia
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]], in a [[Concepts/Space/Node types/Body/index|body]].

## Summary
A part's mass comes one of two ways. Usually from its shapes: each collision shape weighs its volume times its
material's density, as if solid. The walker's plastic knee gets heavier as it gets longer, with nothing extra
written. Or the body states its mass and inertia outright, which is what you do when you've weighed the real part. An
illustration:

```json
"inertial": {"mass": 0.012, "com": [0.02, 0, 0], "inertia": {"ixx": 1e-6, "iyy": 4e-6, "izz": 4e-6, "ixy": 0, "ixz": 0, "iyz": 0}}
```

## Details
- **From shapes.** Each collision shape contributes `density × volume` (its own `density`, else its material's) with
  the inertia of a uniform solid. The body's mass is the sum. A shape with neither contributes nothing.
- **Explicit.** With `inertial`, the body has exactly that `mass`, `com` (node frame) and `inertia` (about the COM,
  in node axes), whatever its shapes. Only `mass` is required: `com` defaults to the node's origin, and with no
  `inertia` it is a point mass.
- **Scaling.** When a body has both `inertial` and a mesh `scale`, the inertial describes the part at scale 1, and
  `scaling` says how it follows:

| `scaling` | mass | inertia, for uniform scale s |
|---|---|---|
| `none` (default) | unchanged | unchanged: write expressions instead |
| `uniform-density` | × s³ | × s⁵ |
| `fixed-mass` | unchanged | × s² |

  The general (non-uniform) rule is in the reference.

## Rules
- A body with collision shapes but no mass anywhere is refused.

## In simulators
CDRF works out mass and inertia itself (see [[Resolve]]). VSim gets a density when all a link's shapes share one
and none of its bodies has an `inertial`, else the resolved inertial; MJCF and URDF always get the resolved inertial written out.

## Reference
- [[Reference/04 Node types#6.3 Body|§6.3 Body]] (mass)
- [[Reference/04 Node types#6.3.1 Inertia scaling|§6.3.1 Inertia scaling]]

## Relates To
- [[Concepts/Space/Node types/Body/index|Body]]: parent
- [[Materials]]: density
- [[Shapes]]: what has volume
