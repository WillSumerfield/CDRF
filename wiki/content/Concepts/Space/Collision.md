---
title: Collision
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]].

## Summary
Collision rules say which parts may bump into which. By default everything collides with everything except two
parts joined by an edge. The gripper keeps its palm from hitting its own fingers, and lets fingers hit each other:

```json
"collision": {"groups": {"palm":   {"collides_with": ["world"]},
                         "finger": {"collides_with": ["world", "finger"]}},
              "exclude": [["Palm", "@phalanx"]]}
```

## Details
- **Groups.** Every collision shape is in one group: the one it names (`"group": "finger"`), else `default`, which
  collides with everything. `world` means everything outside this robot (the floor, objects).
- **Symmetric.** Two shapes collide when *either* group lists the other. The palm lists only `world` and no finger
  lists `palm`, so the groups alone already keep them apart; the `exclude` says so by node type.
- **Exclusions.** `exclude` lists pairs of node-type [[Patterns]] whose nodes never collide, wherever they are in
  the robot.
- **Joined parts.** The two nodes of an edge never collide, unless its edge type says `collide: true`.

## Rules
- Groups and patterns named must exist.

## In simulators
| | VSim | MJCF | URDF |
|---|---|---|---|
| joined by one joint | never collide: VSim skips them | never collide: MuJoCo skips them, or an `<exclude>` when the base is welded to the world | up to the loader |
| other exclusions | reported | `<exclude>` | reported |
| groups | reported | `contype`/`conaffinity` bits | reported |
| `collide: true` across one joint | reported | works from a base welded to the world, else reported | reported |
| `collide: true` across joints in series | works | works | up to the loader |

Skipping is per link, so it also covers parts merged into the two links. A foot merged into a shin can't hit the
thigh, though no edge joins them; that is reported. In MJCF an `<exclude>` reaches merged parts in the same way.
Parts that can't move relative to each other are reported only when their edge says `collide: true`.

## Reference
- [[Reference/07 Collision and constraints#9.1 Collision|§9.1 Collision]]

## Relates To
- [[Concepts/Space/index|Space]]: parent
- [[Shapes]]: what collides
- [[Concepts/Space/Edge types/index|Edge types]]: `collide` on a join
