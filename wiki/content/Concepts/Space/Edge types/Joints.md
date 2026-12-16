---
title: Joints
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]], on an [[Concepts/Space/Edge types/index|edge type]] (or an
> [[Anchors|anchor]]). A graph edge may override a joint's start position.

## Summary
A joint is how a join moves: a hinge, a slide, a ball. Each knee in the walker swings on one hinge, turned by the
knee's own motor. This is the one on the torso:

```json
"joints": [{"type": "revolute", "driver": "child", "initial": 0.5}]
```

No axis or limit is written: the joint takes them from the knee's `main` drive (axis y, ±1.5 rad).

## Details
- **Types.** `revolute` (a hinge with limits), `continuous` (a hinge without), `prismatic` (a slide), `spherical`
  (a ball), `universal` (two hinges at one point).
- **Driver.** Whose motor turns it: `child` or `parent` (their `main` drive), `child.<drive>` / `parent.<drive>`
  (a named one), or `none` (passive, unactuated).
- **Inherited from the drive.** A driven joint takes `axis`, `limit` and `dynamics` from its drive wherever it
  states none, field by field. The drive's axis is in its node's frame and is turned into the joint's reference
  frame before zero offsets are applied.
- **Zero offset.** A revolute or continuous hinge may set `zero_offset` in radians, or inherit it from its drive
  (otherwise zero). At reported angle 0, its attached geometry is already rotated by that amount about the
  positive hinge axis. Its limits and control targets remain relative to the new zero. This differs from
  `initial`, which sets a starting angle, and `spring_ref`, which sets a spring's rest angle.
- **Own fields.** `axis` (in the parent port frame) or `axes` for universal; `limit` `[lo, hi]` (a cone half-angle
  for spherical); `dynamics` (damping, stiffness, spring rest position, dry friction, armature); `initial`, the start
  position.
- **In series.** Two (or more) joints on one edge sit one after the other at the parent port, parent side first; the second's
  axis is in the frame after the first. A common pair is one parent-driven and one child-driven.

| Kind | Written as |
|---|---|
| rigid | no joints |
| child-driven | one joint, `driver: "child"` |
| parent-driven | one joint, `driver: "parent"` |
| double | two joints |
| passive | `driver: "none"`, with its own axis and limit |

## Rules
- A hinge or slide needs an `axis`, and a revolute joint a `limit`: its own or its drive's. A `none` joint has no
  drive, so it must state its own.
- A drive has no `axes`, so a universal joint always states its own. A spherical joint needs none.
- A drive a joint names must exist on its driver.
- `continuous` has no `limit`, and ignores its drive's. A prismatic joint with no limit, its own or its drive's, slides without limit.

## In simulators
Each joint is named `<edge>/<k>` and its actuator takes the same name. Joints in series get a **stage** link between
them (`<edge>/0.stage`), with mass from `<sim>:stage_mass` and `<sim>:stage_inertia`.

| | VSim | MJCF | URDF |
|---|---|---|---|
| revolute, continuous, prismatic | written | written | written |
| spherical, universal | refused | refused | refused |
| damping, friction | written | written | written |
| stiffness | written | written | Gazebo only (emulated) |
| `zero_offset` | baked into zero-pose geometry and axes | same | same |
| `spring_ref` | reported | written | Gazebo only |
| armature | written | written | reported |
| `initial` | reported unless 0 | same | same |

Every file starts its joints at 0. `initial` is in the [[Resolve|resolved]] joint for the application that sets the robot up.

## Reference
- [[Reference/05 Materials and edge types#Joints **E**|§7.2 Joints]]

## Relates To
- [[Concepts/Space/Edge types/index|Edge types]]: parent
- [[Drives]]: where axes and limits come from
- [[Edges]]: per-edge `initial`
- [[Couplings]]: joints moving together
