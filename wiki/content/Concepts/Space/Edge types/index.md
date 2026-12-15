---
title: Edge types
tags: [node]
---
> **Lives in:** the [[Concepts/Space/index|space]]. An edge type is a *permission*; a graph [[Edges|edge]] is one use
> of it.

## Summary
An edge type is a rule of the form "this kind of part may plug into that kind of part, here, and this is how the
joint between them moves." If no edge type allows a connection, a robot can't have it. That's what keeps a design
search from building nonsense.

In the walker, three rules say everything about how it goes together:

- a knee may hang off any of the torso's slots, and it swings,
- a knee may hang off another knee,
- any foot may go on the end of a knee, on a hinge that knee's motor turns.

```json
"edge_types": {
  "torso_knee": {"child_port": "in", "parent": "Torso", "parent_port": "re:slot[0-9]+", "child": "Knee",
                 "joints": [{"type": "revolute", "driver": "child", "initial": 0.5}]},
  "knee_knee":  {"parent_port": "out", "child_port": "in", "parent": "Knee", "child": "Knee",  "joints": [{"type": "revolute", "driver": "child"}]},
  "knee_foot":  {"parent_port": "out", "child_port": "in", "parent": "Knee", "child": "@feet", "joints": [{"type": "revolute", "driver": "parent"}]}
}
```

Then each edge in the walker's graph names the rule it follows:

```json
"e0": {"type": "torso_knee", "parent": "torso", "parent_port": "slot0", "child": "l0", "child_port": "in"}
```

## Details
An edge type has up to five kinds of field:

- **who:** `parent` and `child` are [[Patterns]] over node types.
  - `"Knee"` matches one type.
  - `"@feet"` matches a group. In the walker, `feet` is `re:^Foot/.*`.
  - `"re:.*"` matches every type.
- **where on them:** `parent_port` and `child_port` are required selectors: a [[Ports|port]] name or a port pattern.
- **when:** `where`, a boolean [[Expressions|expression]] over both nodes' features, e.g. `child.mount == 'up'`.
  This lets one edge type depend on a node's settings. See [[Where]].
- **how they sit:** `mate` is the child port's frame in the parent port's frame with every joint at 0. The default
  is identity: the ports touch, with their axes aligned.
- **how they move:**
  - `joints`, a list. Empty means a rigid edge, one entry a single joint, two entries a joint in series with
    another. See [[Joints]].
  - `compliance`, a spring on the axes no joint frees. See [[Compliance]].
  - `collide` says whether parent and child may touch. The default is `false`.

Edge types also take their own [[Features]], set per edge in the graph or shared across the whole graph.

**Pose.** The child's frame in the parent's is

```
T = P_parent · J₁(q₁) · … · Jₙ(qₙ) · M · P_child⁻¹
```

Here `P` is each port's frame, `J` the joints in order from the parent side, and `M` the mate. Every joint sits at
the parent port.

**Who drives a joint.** `driver: "child"` means the child node's [[Drives|drive]] turns the joint, and the joint
takes its axis, limit and dynamics from that drive. A knee carries its own motor, so `knee_knee` needs no axis.
`driver: "parent"` means the parent's drive turns it. `driver: "none"` leaves the joint passive, and it then must
state its own `axis` (and `limit`, if revolute).
See [[Joints]].

**More than one match.** Two edge types may both match the same pair of ports. That's allowed: the graph edge's
`type` picks one.

## Rules
`cdrf check` refuses:

- a pattern that matches no type, e.g. a typo like `"Kneee"`,
- a graph edge whose nodes, ports or `where` don't fit its type,
- a port with two edges on it,
- a hinge or slide with no axis, or a revolute joint with no limit, its own or its drive's,
- a joint whose driver has no such drive.

Common mistakes:

- **Forgetting a port selector.** Both `parent_port` and `child_port` must be explicit. To allow every torso slot,
  use `re:slot[0-9]+`.
- **Expecting `initial` to be per robot.** The type's `initial` is the default for every edge of that type. A graph
  edge overrides it per joint: the walker's `e3` uses `"initial": [-0.5]`.

## In simulators
| | VSim | MJCF | URDF |
|---|---|---|---|
| rigid edge | merged into the parent's link, unless the child has a body and a sensor | same | same |
| one joint | joint | joint | joint |
| two joints | stage link between them (`vsim.stage_*`) | stage body (`mujoco.stage_*`) | stage link (`urdf.stage_*`) |
| `compliance` | reported | same | same |

How `collide` carries over is on [[Collision]]. What the target can't hold goes to the sidecar's `report`; see
[[Sidecar]].

**Cycles.** A graph may close a loop, but all three converters refuse one today, naming the edge. See [[Layout]].

## Reference
- [[Reference/05 Materials and edge types#7.2 Edge types|§7.2 Edge types]]: fields, joints, kinds
- [[Reference/02 Values#3.4 Patterns|§3.4 Patterns]] · [[Reference/08 Graph#10.1 Validity|§10.1 Validity]] ·
  [[Reference/09 Converters#11.4 What the target cannot hold|§11.4 What the target cannot hold]]

## Contains
- [[Joints]]: how an edge moves
- [[Compliance]]: springs on the locked axes
- [[Where]]: conditions on an edge type

## Relates To
- [[Concepts/Space/index|Space]]: parent
- [[Edges]]: one use of an edge type, in a graph
- [[Concepts/Space/Node types/index|Node types]]: what edge types join
- [[Edge types are permissions]]: why joins are listed, not inferred
