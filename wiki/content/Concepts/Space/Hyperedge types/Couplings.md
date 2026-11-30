---
title: Couplings
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]], a kind of
> [[Concepts/Space/Hyperedge types/index|hyperedge type]].

## Summary
A coupling makes one joint follow another exactly, like gears or a mimic joint. The gripper's distal joint turns
0.7 times as far as its proximal one (so `offset` is 0 and left out here):

```json
"curl": {"kind": "coupling", "members": {"a": {"edge": "palm_proximal"}, "b": {"edge": "proximal_distal"}},
         "joints": [{"member": "a", "index": 0}, {"member": "b", "index": 0}], "ratio": 0.7}
```

## Details
- `q_b = ratio · q_a + offset`, held exactly; `offset` defaults to 0.
- `joints` names exactly two: the first is `a`, the second `b`.
- A coupling has no drive: the coupled joints keep their own.

## In simulators
Reported by every converter today.

## Reference
- [[Reference/06 Hyperedge types|§8 Hyperedge types]]

## Relates To
- [[Concepts/Space/Hyperedge types/index|Hyperedge types]]: parent
- [[Joints]]: what is coupled
