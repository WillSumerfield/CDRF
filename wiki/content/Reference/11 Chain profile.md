---
title: "§14 Chain profile"
tags: [leaf]
---
<!-- wiki -->
## Summary
Extra rules a space keeps so chain-searching tools, such as codesigner's morphology library, can use it.
Plain-words version: [[Chain profile]].
<!-- /wiki -->
## 14. The chain profile
<!-- wiki -->
What this is → [[Chain profile]]
<!-- /wiki -->

A **profile** is a set of extra rules a space may follow so that a particular kind of tool can use it. The chain
profile is for design search over limbs: every robot is a root with one tree of parts per slot. A tool
that searches chains (such as codesigner's morphology library) refuses a space outside it; the space is still valid
CDRF and still converts.

| Rule | |
|---|---|
| Root | node types with `root: true` and ports `s0 … sN`, their **slots**, all in group `roots`. The one in use is `codesigner:root`, else the first declared. Its free `real` features are root parameters; a tool may replace its `anchor` with its own mount |
| Modules | the node types listed in `codesigner:modules`, in that order. Each is entered at one port and has no `anchor` feature |
| Oriented | a module with a free `integer` feature `entry` is **oriented**: each value in `entry`'s range is one orientation. It holds at most one child; the edge type joining it picks both ports |
| Out ports | a plain module's ports other than `in` that some edge type joins a module child at, in declared order |
| Kinds | a **cap** can hold no module child; an **effector** has drives (one action each); any other module is a **connector** |
| Edges | enter the child at one port. A `where` may read only `parent.entry` and `child.entry`; no free edge features. A joint's driver is the child or the parent, never `none` |
| Trees | a module holds at most one child on each out port, and may fill several. Where several edge types join the same two types at the same ports and entries, the first declared is used |
| Slots | every slot takes the same modules |
| Values | a `real` feature of a module or root is a search value: free with `min` and `max`, per node, or per type when `shared`. A fixed `real` is a constant. Free space parameters are only `codesigner:` ones |

A joint's limits are the span over every edge type that has the module drive it. A module's **length** is the
distance from its entry port to the farthest port a module-to-module edge joins at, or to its site `end`.

### Graphs
Graph node ids are `root`, and `s<slot>` followed by `_<k>` for each step down, where `k` is the 0-based out port the
child hangs on (`s0`, `s0_0`, `s0_0_1`; always `_0` below an oriented module); the graph names `root` as its root.
A space carries its stock designs as named graphs:

| Graph | Holds |
|---|---|
| `limb.<kind>` | one limb, on slot `s0` of the root in use |
| `body.<kind>` | a whole body, on its own root type |

A graph node whose type is not a module (the tip, or a module a tool's subset dropped) is spliced out of the chain
when it has one child.

### Parameters
Space parameters codesigner reads; all optional unless marked.

| Parameter | Value | Default | Meaning |
|---|---|---|---|
| `codesigner:modules` | group | required | the module types, in vocabulary order |
| `codesigner:root` | tree | the first root type | the root type in use |
| `codesigner:root_<kind>` | tree | | the root type a root kind names (such as `palm`) |
| `codesigner:root_radius`, `root_out`, `root_bend` | real, axis, axis | | the **general root** a tool writes for a kind with no named type: a sphere of that radius, slots facing `root_out`, bent toward `root_bend` (axes such as `+x`, `-y`) |
| `codesigner:root_density` or `root_mass` | real | | the general root's density, or its mass as a solid sphere |
| `codesigner:tip` | tree | | the node type ending a chain with no cap (its contact sensor), on its first legal join |
| `codesigner:tip_own_link` | bool | `false` | keep a chain's last part its own link, so the tip reads it alone |
| `codesigner:default_limb` | string | required for default limbs | the starting limb: a `<kind>` with a graph `limb.<kind>` |
| `codesigner:max_depth` | integer | `4` | the longest path from a slot's root to a leaf, cap included |
| `codesigner:max_modules` | integer | `codesigner:max_depth` | the most parts in one slot's tree |
| `codesigner:parameter_only` | bool | `false` | searches keep the starting topology and change only values |
| `codesigner:vsim_frames` | string | `base` | where VSim link frames sit: `base` or `joint` |
| `codesigner:assets` | string | | a codesigner asset set (such as `BLEAP`) that mesh paths are relative to; else they are relative to the file |
| `codesigner:mount_<x>` | real | codesigner's | how a task's mount joints are built as the root's anchor. `<x>`: `slide_gear`, `hinge_gear`, `effort`, `slide_velocity`, `hinge_velocity`, `stage_mass`, `stage_inertia`; `damping`, `stiffness`, `friction`, `armature` (any given writes all four on every mount joint) |

A joint's start position is its `initial` (§7.2).
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Chain profile]]: in plain words
- [[Codesigner]]: the morphology library that reads it
<!-- /wiki -->
