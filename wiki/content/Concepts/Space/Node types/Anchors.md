---
title: Anchors
tags: [leaf]
---
> **Lives in:** both. The [[Concepts/Space/index|space]] lists a node type's anchor options; a graph
> [[Nodes|node]] picks one.

## Summary
An anchor says how a part is held to the world: bolted down, sliding on rails, or free. The walker's torso can
either float free or be held in a plane, sliding in x and z and turning about y, which is how a 2D walker is tested:

```json
"anchor": {"type": "anchor", "default": "planar",
           "values": {"free": null,
                      "planar": {"joints": [{"type": "prismatic",  "axis": [1, 0, 0], "driver": "none", "limit": [-100, 100]},
                                            {"type": "prismatic",  "axis": [0, 0, 1], "driver": "none", "limit": [-100, 100]},
                                            {"type": "continuous", "axis": [0, 1, 0], "driver": "none"}]}}}
```

and the graph picks `"torso": {"type": "Torso", "features": {"anchor": "planar"}}`.

## Details
- An anchor is a [[Features|feature]] named `anchor`, of type `anchor`. Its `values` map option names to `null`
  (floats) or an anchor.
- An anchor is a `frame` and a list of `joints` running from the **world frame** to that frame, in order. `joints`
  must be given; an empty list welds the node to the world.
- Anchor joints are written as on an edge (see [[Joints]]), but their `driver` is `self`, `self.<drive>` or `none`:
  a motorised rail is driven by the anchored node's own drive.
- An axis written on an anchor joint is in the world frame; one taken from a drive is in the node's frame.
- There is no root in CDRF: any number of nodes may be anchored, and the [[Torso]] or first anchored node is just
  where tree converters start.

## Rules
- A node type without an `anchor` feature always floats.
- Where the world frame itself sits (the spawn pose) is not part of CDRF.

## In simulators
Anchor joints become joints between the world and the base; a floating base becomes a free body
(`<freejoint/>` in MJCF; URDF leaves it to the loader). Joints in series get stage links between them, sized by
`<sim>:stage_mass` and `<sim>:stage_inertia` on the anchored node (`<sim>` is `vsim`, `mujoco` or `urdf`). Names are
`<node>.anchor/<k>`. Today's converters refuse an anchored node that isn't the base.

## Reference
- [[Reference/04 Node types#6.5 Anchors|§6.5 Anchors]]
- [[Reference/09 Converters#11.3 Anchors|§11.3 Anchors]] (converters)

## Relates To
- [[Concepts/Space/Node types/index|Node types]]: parent
- [[Torso]]: usually the anchored part
- [[No root]]: why anchors are features
- [[Layout]]: how converters pick a base
