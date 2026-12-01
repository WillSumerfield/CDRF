---
title: Hyperedge types
tags: [node]
---
> **Lives in:** the [[Concepts/Space/index|space]]. A graph [[Hyperedges|hyperedge]] binds one to particular nodes
> and edges.

## Summary
Some mechanisms tie together more than two parts: a tendon running down a finger, gears making two joints turn
together. An edge joins two parts; a hyperedge spans as many as it needs, each playing a named **role**. The gripper
couples each finger's two joints so they curl together:

```json
"curl": {"kind": "coupling", "members": {"a": {"edge": "palm_proximal"}, "b": {"edge": "proximal_distal"}},
         "joints": [{"member": "a", "index": 0}, {"member": "b", "index": 0}], "ratio": 0.7, "offset": 0}
```

and the graph binds one per finger: `"c0": {"type": "curl", "members": {"a": "e0", "b": "e1"}}`.

## Details
- **Members.** Each role names a node pattern (`{"node": "Distal"}`) or an edge-type pattern
  (`{"edge": "palm_proximal"}`).
- **Referring inside.** Sites are `role.site`; joints are `{"member": role, "index": k}` (index default 0).
  Expressions read `<role>.<feature>`.
- **Kinds.** [[Couplings]], fixed and spatial [[Tendons]], and [[Slider cranks]].
- **Drives.** A tendon or slider-crank may carry its own `drive`, acting on its length or the slider. A coupling has
  none: its joints keep their own.

## Rules
- In a graph, every member must exist and match its role, and every site, joint index and drive named must exist.
- A joint follows at most one other, without loops: see [[Couplings]].
- Cords with stiffness need a rest length, and wraps need a site on each side: see [[Tendons]].

## In simulators
Every converter writes [[Couplings]]. MJCF also writes [[Tendons]]; VSim and URDF report them. None
writes slider-cranks yet, though MJCF can hold them. VSim holds tendons only through its API, which the [[Sidecar]]'s `applied` is meant to carry.

## Reference
- [[Reference/06 Hyperedge types|§8 Hyperedge types]]

## Contains
- [[Couplings]]: one joint following another
- [[Tendons]]: fixed and spatial cords
- [[Slider cranks]]: rods between two sites

## Relates To
- [[Concepts/Space/index|Space]]: parent
- [[Hyperedges]]: one in a graph
