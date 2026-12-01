---
title: Hyperedges
tags: [leaf]
---
> **Lives in:** the [[Concepts/Graph/index|graph]]. Its type lives in the space.

## Summary
A hyperedge is one coupling, tendon or linkage in a robot, bound to particular parts. The gripper has a curl
coupling on each finger and a flexor tendon on one:

```json
"t0": {"type": "flexor", "members": {"base": "palm", "mid": "p0", "tip": "d0"}},
"c0": {"type": "curl",   "members": {"a": "e0", "b": "e1"}}
```

## Details
- `members` maps each role of the [[Concepts/Space/Hyperedge types/index|hyperedge type]] to a node id or edge id.
- `features` sets the type's free features.

## Rules
- Every member must exist and match its role's pattern.
- [[Couplings]] and [[Tendons]] have rules of their own, such as one leader per joint.

## Reference
- [[Reference/08 Graph|§10 Graph]]

## Relates To
- [[Concepts/Graph/index|Graph]]: parent
- [[Concepts/Space/Hyperedge types/index|Hyperedge types]]: what it is one of
