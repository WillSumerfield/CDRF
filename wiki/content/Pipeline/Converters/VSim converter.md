---
title: VSim converter
tags: [leaf]
---
## Summary
Writes a graph as a `.vsim` robot file for the VSim simulator. It is the converter every codesigner library builds its bodies with
every body, so it is tested against codesigner's own body builder on a fixed set of bodies (Simple, Basic and hand).
The two XML files match to 1e-12 and VSim imports the same body from both, once names are mapped and each link's
quantities are moved into one common frame.

```python
from cdrf.convert import vsim
vsim.save(vsim.convert(doc), "walker.vsim")
```

## Details
- **Links.** A tree of links with frames parallel to the base node's. With `frames="joint"`, a link that hangs
  on an edge takes its parent port's frame instead, rotation included, so joint axes are written as the space
  states them; the body is the same, but VSim's per-link orientations differ. A node merges into its tree parent's link
  across a rigid edge, unless it has a body and a sensor site, because VSim reads contact per link.
- **Mass.** A link gets a density when all its collision shapes share one and none of its bodies has an `inertial`,
  else its resolved inertial.
- **Stages** and bodiless links take `vsim:stage_mass` and `vsim:stage_inertia` from the edge they hang on (for the
  base and its anchor's stages, the base node), else a reported default.
- **Writes** `touch` sensors, `torque` drives (gear, action range as limits), joint limits with effort and velocity,
  and joint dynamics. An unstated effort or velocity on a limited joint is 3.4e38, a reported default; on a joint with
  no limit, a stated one is reported as dropped.
- **[[Couplings]]** are a `<mimic>` on the follower, whose drive is written as on any joint.
- **Reports** other sensors and control modes, sensor noise, `time_constant`, `spring_ref`, friction, restitution and
  contact (VSim takes them through its API, not its file), colours, textures, ellipsoids, collision groups,
  exclusions between non-adjacent links and deformables, plus what
  [[Pipeline/Converters/index|every converter]] reports.
- **Names and order.** Elements take their [[Output names]] and are written in graph order, unless the caller
  passes `names(kind, name)` (kind `link`, `joint` or `sensor`) to rename them and `order(kind, name)` (also `motor`,
  and `node` for a link's members) to sort them. Within a link, every collision comes before any visual. The body's
  maps report the written names.
- **Meshes** are referenced by absolute path, not copied, and collide as their convex hull.
- **Cylinders** become capsules of the same radius and length, caps included in mass and contacts; reported as an
  emulation.
- **Refuses** what every converter does: see [[Pipeline/Converters/index|Converters]].
- `vsim.apply(sidecar, …)` is the runtime helper for what VSim takes only through its API; nothing uses it yet.

## Reference
- [[Reference/09 Converters#11.5 VSim|§11.5 VSim]]

## Relates To
- [[Pipeline/Converters/index|Converters]]: parent
- [[Cylinders become capsules in VSim]]: why cylinders are kept in CDRF
- [[Codesigner]]: the libraries that run it
