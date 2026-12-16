---
title: "§8 Hyperedge types"
tags: [leaf]
---
<!-- wiki -->
## Summary
Elements that span several nodes or edges: couplings, fixed and spatial tendons, slider-cranks.
Plain-words version: [[Concepts/Space/Hyperedge types/index|Hyperedge types]].
<!-- /wiki -->
## 8. Hyperedge types
<!-- wiki -->
What this is → [[Concepts/Space/Hyperedge types/index|Hyperedge types]]
<!-- /wiki -->

A hyperedge spans several nodes or edges, each bound to a **role**:

```json
"members": {"a": {"edge": "proximal_middle"}, "tip": {"node": "Distal"}}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `kind` **req** | `coupling`, `fixed_tendon`, `spatial_tendon`, `slider_crank` | — | below |
| `members` **req** | role → `{"node": pattern}` or `{"edge": pattern}` | — | `node` patterns select node types; `edge` patterns select edge type names |
| `features` | name → feature (§3.3) | `{}` | the hyperedge type's own features |
| `tags` | list of tag names (§3.5) | `[]` | author-defined type classifications, inherited by every hyperedge |
| `description` | text | — | documentation |

1. Fields are **E** and read `<role>.<f>` (§3.2).
2. Sites are named `role.site`; joints `{"member": role, "index": k}`, `index` default `0`.

| `kind` | Fields (**bold** required) | Means |
|---|---|---|
| `coupling` | **`joints`** (two), **`ratio`**, `offset` (default `0`) | `q_b = ratio·q_a + offset`, `a` the first joint (the leader) and `b` the second (the follower), held as closely as the simulator allows. A gear train or mimic joint |
| `fixed_tendon` | **`joints`**, each with **`coef`**; `rest_length`, `stiffness`, `damping`, `limit`; `drive` | a length `L = Σ coefₖ·qₖ` with a spring about `rest_length`, limits on `L`, and optionally an actuator on `L` |
| `spatial_tendon` | **`route`** (two or more steps); `rest_length`, `stiffness`, `damping`, `limit`; `drive` | a cord through `{"site": …}` points in order, wrapping around `{"wrap": …}` sites (§6.2); `L` its length |
| `slider_crank` | **`crank`**, **`slider`** (sites), **`rod_length`**, **`drive`** | a rod of fixed length from the crank site to a pin on the slider site's z axis; the drive acts on the pin's travel `x` |

1. A hyperedge's `drive` is a drive (§6.4) acting on `L` (tendons) or `x` (slider-cranks).
2. A coupling has no drive: the joints it couples keep their own.
3. A coupling's `ratio` is not 0, and its two joints differ. In a graph, a joint follows at most one other, and
   couplings form no loop, even where they agree. Chains are fine: a follower may lead other joints.
4. Positive force on a tendon lengthens it. A spatial tendon is a cord, so its spring and drive only pull: the spring
   acts only while `L` is over `rest_length`, and the drive's force is never positive. Pulling with a `torque` drive
   takes a negative `gear·u`. A fixed tendon's spring and drive act both ways.
5. A spatial tendon whose `stiffness` isn't 0 needs a `rest_length`. A fixed tendon's `rest_length` is 0 when unset.
6. In a `route`, each wrap has a site just before it and one just after.
7. A slider-crank's pin is a point, not a body. Of the two points on the slider site's z axis that are `rod_length`
   from the crank site, it is the one with the lower z. `x` is its z in the slider site's frame, and positive force
   pushes it along +z. The rod only passes on the drive's force: it doesn't constrain the bodies. Where the rod can't
   reach the axis, the pin's position is up to the simulator.
8. A slider-crank's `rod_length` is more than 0.
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Concepts/Space/Hyperedge types/index|Hyperedge types]] · [[Couplings]] · [[Tendons]] · [[Slider cranks]]: in plain words
<!-- /wiki -->
