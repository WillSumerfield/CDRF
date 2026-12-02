---
title: Materials
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]]. Shapes name a material; a graph never does.

## Summary
A material says what a part is made of: how heavy it is for its size, how grippy, how bouncy, how soft on contact.
The walker uses one plastic for everything:

```json
"materials": {"plastic": {"density": 1000, "friction": {"static": 1.0, "dynamic": 1.0}, "restitution": 0}}
```

and its flat foot overrides the friction on that one shape:

```json
"Foot/Flat": {"body": {"collision": [{"box": {…}, "material": "plastic", "friction": {"static": 1.5, "dynamic": 1.2}}]}}
```

## Details
- **Density** (kg/m³) gives mass: a shape's mass is density × volume, unless the body states its own inertial. See
  [[Mass and inertia]].
- **Friction**: `static` and `dynamic` coefficients, plus `torsional` and `rolling` (in metres).
- **Restitution**: 0 (no bounce) to 1.
- **Contact**: a soft-contact spring `stiffness` (N/m) and `damping` (N·s/m).
- **Margin** (m): how far apart two shapes start to touch.
- **Simulator-only settings**: `mujoco` (`condim`, `solimp`, `solref`, `priority`) and `vsim` (`roughness`), for
  what only one simulator has. See [[Settings]].
- **Elastic**: Young's modulus, Poisson's ratio and damping, for [[Deformable bodies]].
- **Per-shape overrides.** A collision shape may override `friction`, `restitution`, `contact`, `margin`, `mujoco`,
  `vsim` or `density` for itself only. Each is replaced whole, except `mujoco` and `vsim`, field by field: overriding
  `friction` with just `dynamic` drops the material's `static` too.
- **A default material.** A shape that names none takes the space's `settings.material`, if set.
- **Expressions** in a material read only [[Parameters]].

## Rules
- A deformable body's material must have `elastic`, with both `youngs_modulus` and `poisson_ratio`.
- A missing contact field, or a shape with no material (its own or the settings'), takes the converter's default, and the converter reports
  it.
- A missing density isn't defaulted: the shape adds no mass. See [[Mass and inertia]].

## In simulators
| | VSim | MJCF | URDF |
|---|---|---|---|
| density | the link's density when all its shapes share one and none of its bodies has an `inertial`, else the resolved inertial | resolved inertial | resolved inertial |
| friction | reported: VSim sets it through its API, not its file | sliding (`dynamic`, else `static`), torsional, rolling (whether MuJoCo uses the last two depends on `mujoco.condim`); `static` reported when it differs | Gazebo `mu1`/`mu2` (`static`, else `dynamic`), one pair per link; torsional, rolling and a `dynamic` that differs reported |
| contact | reported | `solref`, which needs both fields: one alone is reported | Gazebo `kp`/`kd`, whichever are stated, one pair per link |
| restitution | reported | reported | reported |
| margin | the link's `contactOffset` (its shapes' largest) | `margin` | reported |
| `mujoco` | reported | written on the geom; `solref` replaces contact | reported |
| `vsim` | reported: set through its API | reported | reported |

How two touching materials combine is up to each simulator.

## Reference
- [[Reference/05 Materials and edge types#7.1 Materials **E**|§7.1 Materials]]

## Relates To
- [[Concepts/Space/index|Space]]: parent
- [[Shapes]]: what names a material
- [[Mass and inertia]]: how density becomes mass
- [[Sidecar]]: where reports go
- [[Settings]]: the space's default material and scene-wide settings
