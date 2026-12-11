---
title: "§14 Chain profile"
tags: [leaf]
---
<!-- wiki -->
## Summary
Extra rules a space keeps so tree-searching tools, such as codesigner's morphology library, can use it.
Plain-words version: [[Chain profile]].
<!-- /wiki -->
## 14. The chain profile
<!-- wiki -->
What this is → [[Chain profile]]
<!-- /wiki -->

A **profile** is a set of extra rules a space may follow so that a particular kind of tool can use it. The chain
profile is for design search over limbs: every robot is a root with one tree of parts per slot. A tool
that searches these trees (such as codesigner's morphology library) refuses a space outside it; the space is still valid
CDRF and still converts.

| Rule | |
|---|---|
| Root | node types with `root: true` and ports `s0 … sN`, their **slots**, all in group `roots`. The one in use is `codesigner:root`, else the first declared. Its free `real` features are root parameters; a tool may replace its `anchor` with its own mount |
| Modules | the node types listed in `codesigner:modules`, in that order. Each is entered at one port and has no `anchor` feature |
| Oriented | a module with a free `integer` feature `entry` is **oriented**: each value in `entry`'s range is one orientation. All legal incoming joins at one entry value must name one physical child port; ambiguous entries are refused. An entry with no incoming join is unavailable |
| Out ports | the union of physical ports that can legally hold a module child across orientations, in declared port order. Exclude joins on the occupied entry port; unavailable positions remain empty without renumbering |
| Kinds | a **cap** can hold no module child in any orientation; an **effector** has drives and owns exactly one joint across its incoming and populated outgoing edges at their actual ports; any other module is a **connector** |
| Edges | enter the child at one port. A `where` may read only `parent.entry` and `child.entry`; no free edge features. A joint's driver is the child or the parent, never `none` |
| Trees | a module holds at most one child on each out port, and may fill several. Where several edge types join the same two types at the same ports and entries, the first declared is used |
| Slots | every slot takes the same modules |
| Values | a `real` feature of a module or root is a search value: free with `min` and `max`, per node, or per type when `shared`. A fixed `real` is a constant. Free space parameters are only `codesigner:` ones |

A plain module is entered at `in`. Each physical port holds at most one child. Child ports may stay empty;
explicit caps are optional and count toward the module budget. Complete trees must satisfy joint ownership and
both size limits. A standalone orientation edit preserves every child subtree and its values on the same physical
port; refuse an edit that would invalidate a retained join or ownership.

A joint's limits are the span over every edge type that has the module drive it. A module's **length** is the
distance from its entry port to the farthest port a module-to-module edge joins at, or to its site `end`.

### Graphs
Graph node ids are `root`, and `s<slot>` followed by `_<k>` for each step down, where `k` is the 0-based out port the
child hangs on (`s0`, `s0_0`, `s0_0_1`); the graph names `root` as its root.
A space carries its stock designs as named graphs:

| Graph | Holds |
|---|---|
| `limb.<kind>` | one limb, on slot `s0` of the root in use |
| `body.<kind>` | a whole body, on its own root type |

An automatically added tip has id `<leaf-id>_tip`, outside the module-path namespace, including when its type is
also in the module vocabulary. It consumes no module budget or search position. An explicit cap keeps an ordinary
module id. A non-module node may be spliced out when it has one child only if the resulting module join has one
unambiguous legal physical-port interpretation; refuse ambiguous or branching splices.

### Parameters
Space parameters codesigner reads; all optional unless marked.

| Parameter | Value | Default | Meaning |
|---|---|---|---|
| `codesigner:modules` | group | required | the module types, in vocabulary order |
| `codesigner:root` | tree | the first root type | the root type in use |
| `codesigner:root_<kind>` | tree | | the root type a root kind names (such as `palm`) |
| `codesigner:root_radius`, `root_out`, `root_bend` | real, axis, axis | | the **general root** a tool writes for a kind with no named type: a sphere of that radius, slots facing `root_out`, bent toward `root_bend` (axes such as `+x`, `-y`) |
| `codesigner:root_density` or `root_mass` | real | | the general root's default density, or its mass as a solid sphere; a parametric root derives default density from mass and default volume, then searched values may change mass |
| `codesigner:parametric_root` | bool | `false` | the general-root generator declares `root_radius`, `root_density` and shared `slot_tilt` features; radius scales slot offsets, tilt rotates each slot about its local bend axis |
| `codesigner:feature_overrides` | string (JSON object) | | wildcard `type.feature` overrides retained for generated roots; search permissions do not collapse feature ranges |
| `codesigner:tip` | tree | | the automatic contact-sensor type for non-cap leaves; absent legal joins add no tip. See Tip selection below |
| `codesigner:tip_own_link` | bool | `false` | keep each applicable leaf its own link, so the tip reads it alone |
| `codesigner:default_limb` | string | required for default limbs | the starting limb: a `<kind>` with a graph `limb.<kind>` |
| `codesigner:max_depth` | integer | `4` | positive integer: most modules on a root-to-leaf path, root excluded, caps included |
| `codesigner:max_modules` | integer | `codesigner:max_depth` | positive integer: most modules in one slot tree, including caps |
| `codesigner:parameter_only` | bool | `false` | values-only shorthand when `search_mode` is absent |
| `codesigner:search_mode` | string | derived from `parameter_only` | `combined`, `values_only` or `topology_only`; respectively search modules and values, hold the starting skeleton, or disable numerical search while retaining/copying values and giving fresh modules defaults |
| `codesigner:vsim_frames` | string | `base` | where VSim link frames sit: `base` or `joint` |
| `codesigner:assets` | string | | a codesigner asset set (such as `BLEAP`) that mesh paths are relative to; else they are relative to the file |
| `codesigner:mount_<x>` | real | codesigner's | how a task's mount joints are built as the root's anchor. `<x>`: `slide_gear`, `hinge_gear`, `effort`, `slide_velocity`, `hinge_velocity`, `stage_mass`, `stage_inertia`; `damping`, `stiffness`, `friction`, `armature` (any given writes all four on every mount joint) |

### Tip selection

Automatic tips attach only to non-cap leaves, never to unused ports on a module with a child. Exclude the occupied
entry port. No legal join means no automatic tip; more than one distinct physical parent/child port pair requires
the library to disambiguate. Equivalent edges at the same pair use the first declared edge.

A module type may declare these fixed literal string features (not search values):

| Field | Value | Default | Meaning |
|---|---|---|---|
| `codesigner:tip_port` | string | unique legal pair, else refuse ambiguity | physical parent port for the automatic tip |
| `codesigner:tip_port_<entry>` | string | unsuffixed selector | override for an oriented module's integer entry, decimal spelling |

A selector must name an existing port with a legal tip join in each applicable reachable leaf orientation. It must
leave one physical attachment pair; otherwise refuse it. Plain modules use only the unsuffixed feature. Free,
expression-valued and per-node selector overrides are outside this profile. The tip uses one unambiguous plain
entry port. Explicit cap sensors and module-declared sensors retain their meaning.

A joint's start position is its `initial` (§7.2).
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Chain profile]]: in plain words
- [[Codesigner]]: the morphology library that reads it
<!-- /wiki -->
