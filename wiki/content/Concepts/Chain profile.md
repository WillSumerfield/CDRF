---
title: Chain profile
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]]: a set of extra rules a space can choose to keep.

## Summary
Any CDRF space can describe any robot, but a tool that searches designs needs a smaller world to search. The chain
profile is that world: a root with numbered slots, and on each slot at most one tree of parts. A space that keeps
these rules is a codesigner morphology library: it can be searched with no Python written.

A chain-profile robot reads like a tree per slot (an illustration; the walker isn't one, since its slots aren't
`s0`, `s1`):

```
root ─ s0: Hip → Knee → Knee → Foot
      └ s1: Hip → Knee → Foot
```

## Details
- **Root.** Node types with `root: true`, ports `s0 … sN` (the **slots**), in group `roots`. `codesigner:root` says
  which is in use. Its free numeric features are root parameters; a tool may swap in its own anchor for mounting.
- **Modules** are the types listed in `codesigner:modules`. Each is entered at one port and has no anchor; a plain
  module's physical ports with legal module-child joins, in declaration order, are its **out ports**.
- **Oriented modules** have an integer feature `entry`: each value is a way to attach it (a hand phalanx entered at
  one of many holes). Edge types say, in `where`, which entries of parent and child meet. Every entry identifies
  one physical incoming port. Child positions identify the same physical ports across orientations, with occupied
  or unavailable positions kept empty.
- **Kinds.** A **cap** holds nothing (an end piece). An **effector** has drives (a motor). A **connector** is the rest
  (a spacer).
- **Trees.** A module holds at most one child on each out port and may fill several. Where two edge types join the
  same physical pair the same way, the first declared wins. Child ports may stay empty; caps are optional. Each
  complete tree respects both its longest-path and total-module limits, and each effector owns exactly one joint.
- **Tips.** Automatic tip sensors attach only to non-cap leaves, excluding their entry port. Ambiguous placements
  require fixed `codesigner:tip_port` metadata, optionally overridden for an entry; automatic ids end in `_tip`.
- **Values.** A module or root's free `real` features are search values with `min` and `max`: one per node, or per type
  when `shared`. A fixed one is a constant.
- **Node ids** are `root`, and `s<slot>` plus `_<k>` per step down, `k` the out port: `s1_0_0` is the third part
  on slot 1 when each hangs on its parent's first out port.
- **Stock designs** are graphs: `limb.<kind>` is one limb, `body.<kind>` a whole body on its own root.
- **Parameters** for codesigner, all `codesigner:`: the module list, the root in use and named roots, how to build a
  general root, the tip sensor, the default limb, size limits, `parameter_only`, mesh assets and mount joints.

## Rules
A tool refuses a space outside the profile. The space is still valid CDRF and can still be converted. The common
reasons (the full list is in the reference):
- a `where` that reads anything but `parent.entry` and `child.entry`, or a free edge feature,
- a joint driven by `none`,
- a module with an anchor, or whose free feature isn't a bounded `real` (or `entry`),
- free space parameters other than `codesigner:` ones,
- slots that take different modules.

A *graph* that hangs two children on one out port is refused as a body; the space itself is fine.

## Reference
- [[Reference/11 Chain profile|§14 Chain profile]]

## Relates To
- [[Concepts/index|Concepts]]: parent
- [[Root]]: where every chain starts
- [[Codesigner]]: the morphology library that searches these spaces
