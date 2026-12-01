---
title: URDF converter
tags: [leaf]
---
## Summary
Writes a graph as URDF, the ROS robot format, with the extras that ROS, Gazebo and MuJoCo's URDF loader read. It is
tested the same way and on the same bodies as the [[MJCF converter]], through MuJoCo's URDF loader. Gazebo and ROS
aren't part of the test.

```python
from cdrf.convert import urdf
urdf.save(urdf.convert(doc), "out/walker.urdf")
```

## Details
- **Links** are the same as the other converters', with stage links between joints in series (`urdf:stage_mass`,
  `urdf:stage_inertia`).
- **Base.** Floating: the root link, and the loader's fixed/floating flag decides. Anchored: hangs on a `world`
  link.
- **Capsules** become a cylinder and two spheres (URDF has no capsule); reported as an emulation.
- **Extras:** ROS `<transmission>`s (a motor's gear as `mechanicalReduction`); `<gazebo>` tags (joint spring
  stiffness and reference, per-link `mu1`/`mu2` and `kp`/`kd`, `selfCollide`, a contact sensor per `touch` site);
  and a `<mujoco><compiler>` block that keeps visuals, fixed links and mesh paths.
- **Limits.** `effort` and `velocity` go on the joint's `<limit>`; on a limited joint, unstated ones are 3.4e38, a
  reported default.
- **[[Couplings]]** are a `<mimic>` on the follower. Its drive is dropped and reported, since ros2_control takes no
  commands on a mimic joint; `effort` and `velocity` stay on its `<limit>`.
- **Reports** joint stiffness (as emulated: only Gazebo reads it), and as dropped: armature, action ranges,
  `time_constant`, control modes other than torque, sensors other than `touch`, sensor noise, restitution,
  textures, ellipsoids, collision groups, exclusions between non-adjacent links, torsional and rolling friction, a
  `dynamic` that differs from `static`, a collision mesh's `convex` (the loader decides) and deformables, plus what
  [[Pipeline/Converters/index|every converter]] reports. Friction or contact that differs between a link's shapes is
  reported as emulated: the link takes the first stated.
- **Refuses** what every converter does: see [[Pipeline/Converters/index|Converters]].
- **Meshes** are copied beside the file; ASCII STLs are rewritten as binary.

## Reference
- [[Reference/09 Converters#11.7 URDF|§11.7 URDF]]

## Relates To
- [[Pipeline/Converters/index|Converters]]: parent
- [[MJCF converter]]: the same gate
