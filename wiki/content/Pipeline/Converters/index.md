---
title: Converters
tags: [node]
---
## Summary
A converter is the program that writes one robot (a graph) as one simulator's robot file. There are three: VSim,
MJCF (MuJoCo) and URDF. Each writes what its simulator can hold, and a [[Sidecar]] reporting what it had to default,
emulate or drop.

```python
from cdrf.convert import vsim
body = vsim.convert(cdrf.read("examples/walker.cdrf"))
vsim.save(body, "walker.vsim")      # walker.vsim + walker.vsim.json (the sidecar)
```

## Details
- **Input.** A document with a graph, or an already [[Resolve|resolved]] graph. Converters never see expressions.
- **Tree.** All three lay the graph out as a tree from its base ([[Layout]]) and write links whose frames are parallel
  to the base node's.
- **Merging.** A node joined by a rigid edge merges into its parent's link, unless it has a body and a sensor. VSim
  reads contact per link, and all three share VSim's links.
- **Refused by all three today:** cycles, disconnected graphs, an anchored node other than the base, an edge with
  joints entered from its child, and spherical or universal joints.
- **Stages.** Joints in series get a stage link between them, sized by `<sim>:stage_mass` and
  `<sim>:stage_inertia` (`<sim>` is `vsim`, `mujoco` or `urdf`), else a reported default.
- **Names.** Every output name comes from the graph's ids by fixed rules: see [[Output names]].
- **Strict.** With `strict=True` (or `--strict` on the command line) anything that would be emulated or dropped is
  refused instead.
- **Couplings** are written by all three. A non-zero `offset` is reported as a default, with a start pose that
  matches when there is one: see [[Couplings]].
- **Tendons and slider-cranks** are written by MJCF, and reported by VSim and URDF: see [[Tendons]] and
  [[Slider cranks]].
- **Reported by all three:** compliance, a non-zero `initial`, adhesion and site-transmission drives,
  and collisions the output can't make (see [[Collision]]). Contact numbers left unstated on a shape are reported as
  defaults.
- **Simulator features.** `vsim:…`, `mujoco:…` and `urdf:…` features are for one converter only. The ones read today
  are `<sim>:stage_mass`, `<sim>:stage_inertia` and `mujoco:touch_radius`; any other is ignored.

### Known gaps
None known.

## Rules
In order of preference, a converter writes a thing natively; or to the sidecar, if a runtime helper applies it; or
emulates it and reports that; or drops it and reports that.

## Reference
- [[Reference/09 Converters|§11 Converters]]

## Contains
- [[VSim converter]]: `.vsim`
- [[MJCF converter]]: MuJoCo XML
- [[URDF converter]]: URDF with ROS, Gazebo and MuJoCo extras
- [[Output names]]: how ids become names
- [[Sidecar]]: what the target couldn't hold

## Relates To
- [[Pipeline/index|Pipeline]]: parent
- [[One-way conversion]]: why runs never read back
