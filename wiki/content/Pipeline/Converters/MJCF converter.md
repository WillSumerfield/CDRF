---
title: MJCF converter
tags: [leaf]
---
## Summary
Writes a graph as MuJoCo XML: the robot alone, ready to include in your own scene with a floor and lights. It is
tested against the VSim converter on a fixed set of codesigner bodies (Simple, Basic and hand): compiled by MuJoCo,
they match what VSim imports in link masses, centres and inertias (in one common frame), joints and motors.
Cylinders are swapped for capsules first.

```python
from cdrf.convert import mjcf
mjcf.save(mjcf.convert(doc), "out/walker.xml")   # + meshes beside it + walker.xml.json
```

## Details
- **Bodies** are the VSim converter's links, frames parallel to the base node's; joints in series get stage bodies
  (`mujoco:stage_mass`, `mujoco:stage_inertia`), with a contact exclusion between the two links they join unless
  the edge says `collide: true`.
- **Base.** Floating: a `<freejoint/>`. Anchored: hangs on the world through its anchor's joints.
- **Inertia** is always the resolved one written out (`inertiafromgeom="false"`).
- **Shapes** keep their kind (a cylinder is a cylinder); MuJoCo collides a mesh's convex hull.
- **Contact.** If any friction is stated, sliding (`dynamic`, else `static`), torsional and rolling are all written,
  with MuJoCo's defaults for the unstated ones. MuJoCo uses torsional friction only from `condim` 4 and
  rolling only at 6 (the default is 3). Soft contact (`solref`) needs both stiffness and damping; one alone is
  reported as dropped. `margin` and the [[Settings|`mujoco` settings]] are written on the geom (limit settings on the
  joint); `mujoco.solref` replaces stiffness and damping.
- **Collision groups** become `contype`/`conaffinity` bits; see [[Collision]].
- **Keeping the source's bodies.** `convert(..., keep_bodies=True)` writes every node with a body as its own
  MuJoCo body, and an edge's joints all on its child body, with no stage bodies: an imported robot comes out with its
  bodies as they were.
- **Integrator.** `settings.mujoco.integrator` is written as `<option integrator>`; nothing else in `<option>`.
- **Drives.** On joints, `torque` drives are `<motor>`s with `gear`, and `position` and `velocity` drives are
  `<position>` and `<velocity>` actuators with their gains (see [[Drives]] for the forces and how to keep them
  stable). `action_range` is `ctrlrange`; `effort` is the joint's `actuatorfrcrange`. Joint dynamics map to `stiffness springref damping frictionloss armature`.
- **[[Couplings]]** are `<equality>` joints named after the hyperedge. They are stiffer than MuJoCo's default
  (`settings.mujoco.coupling`, else `solref="0.004 1" solimp="0.999 0.999 0.001"`, a reported default).
- **[[Tendons]]** are `<fixed>` or `<spatial>`, with their drives as actuators of the same name. A cord's spring and
  drive only pull. The sites it runs through are written, and its wraps are geoms that don't collide.
- **[[Slider cranks]]** are actuators of the same name. Nothing holds the rod in place, and the two sites are
  written.
- **Equal ends.** MuJoCo ignores a range whose ends are equal, such as an `effort` of 0, so the lower end is moved
  down very slightly (1e-9).
- **Sensors.** `touch`, `force`, `torque`, `imu`, `magnetometer`, `velocimeter` and `frame` are written.
- **Exclusions** are written as `<exclude>`, except between a body and its parent where MuJoCo already skips them.
  It doesn't when the parent is welded to the world, so a fixed base gets one for each child it shouldn't hit.
- **Reports** velocity limits, `time_constant`, other control modes, drive settings MuJoCo has no match
  for (see [[Drives]]), a wrap cylinder's length, sensor noise, restitution, `vsim` settings, textures,
  other sensors and deformables, plus what [[Pipeline/Converters/index|every converter]] reports.
- **Refuses** what every converter does: see [[Pipeline/Converters/index|Converters]]. Closing cycles with equality
  constraints isn't built yet.
- **Meshes** are copied beside the file; ASCII STLs are rewritten as binary, the only STL MuJoCo reads.
- Scene settings (timestep, solver, gravity, fluid) aren't written: they are the task's. The `mujoco:` features read are `stage_mass`,
  `stage_inertia` and `touch_radius`.

## Reference
- [[Reference/09 Converters#11.6 MJCF|§11.6 MJCF]]

## Relates To
- [[Pipeline/Converters/index|Converters]]: parent
- [[VSim converter]]: the shared link tree
- [[Drives]]: drive forces and stability
