---
title: "§14 Chain profile"
tags: [leaf]
---
<!-- wiki -->
## Summary
Extra rules a space keeps so chain-searching tools, such as codesigner's File library, can use it.
Plain-words version: [[Chain profile]].
<!-- /wiki -->
## 14. The chain profile
<!-- wiki -->
What this is → [[Chain profile]]
<!-- /wiki -->

A **profile** is a set of extra rules a space may follow so that a particular kind of tool can use it. The chain
profile is for design search over limbs: every robot is a torso with one unbranched chain of parts per slot. A tool
that searches chains (such as codesigner's File library) refuses a space outside it, naming every reason; the space is
still valid CDRF and still converts.

| Rule | |
|---|---|
| Torso | at least one node type has `torso: true`; the one in use is the space's own (not imported) and has ports `s0 … sN`, its **slots**. Its free features may only be `anchor`; a tool may replace its anchor with its own mount |
| Modules | every node type some edge type takes as a child. Each has a port `in`; its other ports, in declared order, are its **out ports**. It has no `anchor` feature |
| Kinds | a **cap** has no out port and is entered on no driven joint; an **effector** is entered on joints its own drives turn (`driver` `child`); a **connector** is entered rigidly and has an out port. Every edge type entering one type drives the same number of joints |
| Edges | enter the child at `in`; no `where`; no free edge features; every joint's driver is the child (no `parent`, no `none`) |
| Chains | a body hangs at most one child on each module (no branching). A child's **orientation** `k` means it hangs on its parent's k-th out port; at a slot it is 0. Where several edge types join the same two types at the same port, the first declared is used |
| Slots | every slot takes the same modules |
| Values | a free feature of a module is a `real` with `min` and `max`, one search value per node (`shared`: per type). Free space parameters are only `codesigner:` ones |

Graph node ids are `torso` and `s<slot>d<depth>` (0-based), and the graph names `torso` as its torso. Optional
space parameters, read by codesigner:

| Parameter | Value | Default | Meaning |
|---|---|---|---|
| `codesigner:max_depth` | integer | `4` | parts per chain, cap included |
| `codesigner:default_limb` | group | the first effector a slot takes, then the first cap on it | the starting limb, proximal first |
| `codesigner:mount_<x>` | real | codesigner's | how a task's mount joints are built as the torso's anchor. `<x>`: `slide_gear`, `hinge_gear`, `effort`, `slide_velocity`, `hinge_velocity`, `stage_mass`, `stage_inertia`; `damping`, `stiffness`, `friction`, `armature` (any given writes all four on every mount joint) |

A joint's start position is its `initial` (§7.2).
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Chain profile]]: in plain words
- [[Codesigner]]: the File library that reads it
<!-- /wiki -->
