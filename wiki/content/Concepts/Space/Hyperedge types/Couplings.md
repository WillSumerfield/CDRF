---
title: Couplings
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]], a kind of
> [[Concepts/Space/Hyperedge types/index|hyperedge type]].

## Summary
A coupling makes one joint follow another at a fixed ratio, like gears or a mimic joint. The gripper's distal joint turns
0.7 times as far as its proximal one (so `offset` is 0 and left out here):

```json
"curl": {"kind": "coupling", "members": {"a": {"edge": "palm_proximal"}, "b": {"edge": "proximal_distal"}},
         "joints": [{"member": "a", "index": 0}, {"member": "b", "index": 0}], "ratio": 0.7}
```

## Details
- `q_b = ratio · q_a + offset`, held as closely as the simulator allows; `offset` defaults to 0.
- `joints` names exactly two: the first, `a`, is the **leader** and the second, `b`, the **follower**.
- **Chains.** A follower may lead other joints, and a joint may lead several.
- **Drives.** A coupling has none: the coupled joints keep their own. Avoid position or velocity drives on both, as
  they fight whenever their targets disagree.
- **Offsets.** Output files start every joint at 0, so a coupling with an `offset` starts out of place and snaps into
  it. With `ratio` 0.7 and `offset` 0.3, the follower should be at 0.3 when the leader is at 0. The [[Sidecar]] gives
  a start pose that fits the whole chain and, when one exists, every joint's limits. Set it in your task before the
  first step:

```json
{"element": "hyperedges/c0", "what": "starts 0.3 rad off; to match, start e0/0 at 0, e1/0 at 0.3",
 "action": "default"}
```

## Rules
- `ratio` can't be 0, and a joint can't be coupled to itself.
- A joint follows at most one other, and couplings can't form a loop, even where they agree.

## In simulators
| | VSim | MJCF | URDF |
|---|---|---|---|
| coupling | `<mimic>` on the follower | `<equality>` joint | `<mimic>` on the follower |
| the follower's drive | as on any joint | as on any joint | dropped, reported |

- **MJCF** couplings are stiffer than MuJoCo's default, which drifts under load. The numbers (`solref="0.004 1"
  solimp="0.999 0.999 0.001"`) are a reported default, and a task can change them after loading. MuJoCo softens
  `solref` when the timestep is over 2 ms.
- **URDF** can't say how stiff a coupling is, so the loader decides. MuJoCo reads `<mimic>` with its default
  stiffness; support in other loaders varies. ros2_control takes no commands on a mimic joint, so the follower's
  drive is dropped.

## Reference
- [[Reference/06 Hyperedge types|§8 Hyperedge types]]
- [[Reference/09 Converters#11.4 What the target cannot hold|§11.4 What the target cannot hold]]: offsets

## Relates To
- [[Concepts/Space/Hyperedge types/index|Hyperedge types]]: parent
- [[Joints]]: what is coupled
- [[Sidecar]]: where offsets are reported
