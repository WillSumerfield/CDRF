---
title: Importers
tags: [leaf]
---
## Summary
An importer reads an existing robot, a MuJoCo `.xml` or a `.urdf`, once, and writes a starting `.cdrf`: a graph that
is that robot, and a space holding only what the file shows. You then edit the space, adding ranges and allowed
joins, and commit it.

```
cdrf import hopper.xml -o hopper.cdrf     # every body a node type, every joint where it was
```

## Details
- **One part per body.** Every MuJoCo body or URDF link becomes a node type and a node; every joint between two of
  them, an edge type and an edge. So the space can only rebuild the robot as it was, until you widen it.
- **The file's meaning, not its text.** The MJCF importer compiles the file with MuJoCo first, so default classes,
  degrees and `fromto` are already worked out.
- **Contacts.** MuJoCo's contact numbers become [[Materials]] and its contact bits [[Collision]] groups; what only
  MuJoCo has goes in [[Settings|`mujoco` settings]].
- **Drives.** MuJoCo actuators, or URDF transmissions, become [[Drives]]; URDF mimics become [[Couplings]].
- **What's left out** is reported: scene settings such as the timestep, tendons, keyframes, other sensors.
- **Checked by a round trip.** Written back out by the matching converter (MJCF with `keep_bodies`), an imported robot
  moves as the original.

## Rules
- Importing is a one-off; runs never read a simulator file. See [[One-way conversion]].
- Meshes must be plain files beside the robot (no `package://`). Only primitive geoms are read from MJCF.

## Reference
- [[Reference/12 Importers|§15 Importers]]

## Relates To
- [[Pipeline/index|Pipeline]]: parent
- [[One-way conversion]]: why it runs once
- [[Pipeline/Converters/MJCF converter|MJCF converter]]: `keep_bodies` writes an import back out
- [[Command line]]: `cdrf import`
