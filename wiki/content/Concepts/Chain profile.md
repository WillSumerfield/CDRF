---
title: Chain profile
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]]: a set of extra rules a space can choose to keep.

## Summary
Any CDRF space can describe any robot, but a tool that searches designs needs a smaller world to search. The chain
profile is that world: a root with numbered slots, and on each slot at most one tree of parts. A space that keeps
these rules can be dropped into codesigner's File library and searched with no Python written.

A chain-profile robot reads like a tree per slot (an illustration; the walker isn't one, since its slots aren't
`s0`, `s1` and its feet are driven by their parent):

```
root ─ s0: Hip → Knee → Knee → Foot
      └ s1: Hip → Knee → Foot
```

## Details
- **Root.** A node type of the space's own (not imported), with `root: true` and ports `s0 … sN`, its **slots**. Its only free feature may be
  `anchor`, since a tool may swap in its own mount.
- **Modules** are the node types edge types take as children. Each has an `in` port and no anchor; its other
  ports, in order, are its **out ports**.
- **Kinds.** A **cap** has no out port and isn't driven (an end piece). An **effector** is entered on joints its
  own drives turn (a motorised joint). A **connector** is entered rigidly and has an out port (a spacer).
- **Trees.** A module holds at most one child on each out port and may fill several. Where two edge types join the
  same pair at the same port, the first declared wins.
- **Values.** A module's free features are `real`s with `min` and `max`: one search value per node, or per type
  when `shared`.
- **Node ids** are `root`, and `s<slot>` plus `_<k>` per step down, `k` the out port: `s1_0_0` is the third part
  on slot 1 when each hangs on its parent's first out port.
- **Optional parameters** for codesigner: `codesigner:max_depth` (longest root-to-leaf path, default 4),
  `codesigner:max_modules` (most parts per slot, default `max_depth`),
  `codesigner:default_limb` (the starting limb) and `codesigner:mount_*` (how a task's mount joints are built).

## Rules
A tool refuses a space outside the profile and lists *every* reason. The space is still valid CDRF and can
still be converted. The common reasons (the full list is in the reference):
- a `where` on an edge type, or a free edge feature,
- a joint driven by `parent` or `none`: every joint must be turned by its child,
- a module entered anywhere but `in`, or with an anchor,
- a module whose free feature isn't a bounded `real`,
- free space parameters other than `codesigner:` ones,
- slots that take different modules.

A *graph* that hangs two children on one out port is refused as a body; the space itself is fine.

## Reference
- [[Reference/11 Chain profile|§14 Chain profile]]

## Relates To
- [[Concepts/index|Concepts]]: parent
- [[Root]]: where every chain starts
- [[Codesigner]]: the File library that searches these spaces
