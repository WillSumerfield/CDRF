---
title: "§15 Importers"
tags: [leaf]
---
<!-- wiki -->
## Summary
How an importer turns a MuJoCo or URDF robot into a starting CDRF document. Plain-words version: [[Importers]].
<!-- /wiki -->
## 15. Importers

An importer reads a simulator's robot file once and writes a document whose graph is that robot and whose space
holds only what the file shows. A person then edits the space; nothing reads a simulator file at runtime.

1. Every body (MJCF) or link (URDF) is one node type and one node, named after it; the root body or link is the graph's root. Every other
   body is one edge type and one edge, from its parent to it, through a port on the parent named after the child
   (`c_<child>`, MJCF) or the joint (`j_<joint>`, URDF).
2. A node's frame is its body's or link's frame. Its `in` port sits where its joints act, with no rotation, so the
   child's pose and joint axes are the file's.
3. Joints keep their order. The root's joints are its `anchor` (its default value, `source`); a free root has
   none, so it floats.
4. Every number is the one the file means after its own defaults: the MJCF importer compiles the file with MuJoCo and
   reads the compiled model, plus each geom's density from the file.
5. The importer reports what CDRF doesn't hold, and refuses what it can't build. Written back out by the same
   simulator's converter (MJCF with `keep_bodies`), an imported robot **must** move as the original.

### 15.1 MJCF

1. A geom that collides or has mass is a collision shape with its density (a stated `mass` becomes one); others are
   visual. Spheres, capsules, cylinders, boxes and ellipsoids are read; any other geom is refused.
2. When a body's shape densities don't give its compiled mass (an `<inertial>`, or a compiler rule), it states the
   compiled inertial instead.
3. Contact numbers become materials, one per distinct set (`friction`, `margin`, `mujoco.condim`, `solimp`, `solref`,
   `priority`); the commonest is `settings.material`. Unless every geom has `contype` and `conaffinity` 1, each
   distinct pair becomes a collision group that lists the groups MuJoCo lets it touch, and `world` when bit 0 is in
   either.
4. Actuators on joints become drives on the child's node type, named after the joint: `motor` a `torque` drive
   (`gear`), `position` and `velocity` servos with their gains. `ctrlrange` is `action_range`; `forcerange`, else the
   joint's `actuatorfrcrange`, is `effort`.
5. Joint limit settings that aren't MuJoCo's defaults become the joint's `mujoco`; the integrator becomes
   `settings.mujoco.integrator`. Touch sensors become site sensors; other sites are kept as sites.
6. Reported: a joint's `ref`, other sensors, tendons, equality constraints, keyframes and scene settings (timestep,
   solver, gravity, fluid). Refused: several bodies on the world, a free joint below the root, joints of one body at
   different points.

### 15.2 URDF

1. Collision and visual geometries keep their kind; a mesh is listed in `assets` by its path relative to the file. A
   `package://` or URL mesh is refused.
2. A link's `<inertial>` is its body's inertial; a link with collision shapes and none is massless.
3. A joint with a `<transmission>` is driven: a `torque` drive with its `mechanicalReduction` as `gear` and its limit's
   `effort` and `velocity`. Without one it is passive, and those limits are reported.
4. A `<mimic>` is a coupling: the mimicked joint leads, `multiplier` is `ratio`, `offset` is `offset`.
5. Gazebo's per-link `mu1` becomes the link's friction, and `kp` and `kd` its contact.
6. A `world` root link's joint is the anchor. A floating or planar joint is refused.
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Importers]]: in plain words
- [[One-way conversion]]: why importing is a one-off
<!-- /wiki -->
