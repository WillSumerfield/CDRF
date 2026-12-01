---
title: Output names
tags: [leaf]
---
## Summary
Every name in a converter's output comes from the graph's ids by fixed rules, so you can find a part in the
simulator by its name in the graph. The walker's first knee is link `l0`, and the hinge above it is joint `e0/0`.

## Details
| Graph element | Name in the output |
|---|---|
| node `n` | link/body `n` |
| joint `k` of edge `e` | `e/k` |
| anchor joint `k` of node `n` | `n.anchor/k` |
| site `s` of node `n`, and its sensor | `n.s` (MJCF: an imu's sensors are `n.s.acc` and `n.s.gyro`, a frame's `n.s.pos` and `n.s.quat`) |
| wrap at site `s` of node `n` (MJCF) | the geom `n.s.wrap` |
| hyperedge `h` | `h` (a coupling in VSim and URDF has no name: it is part of its follower joint) |
| actuator of a joint or hyperedge | the joint's or hyperedge's name |
| fixed joint of a rigid edge, kept as its own body | `e` |
| stage link after joint `j` | `j.stage` |
| what pins an anchored base `n` to the world | VSim: the link `n.anchor`, when the anchor has joints. URDF: the link `world`, with a fixed joint `n.anchor` when it has none |

A node merged into another's link has no link of its own. `link_of` on the converter's result says which link each
node is in, e.g. `body.link_of["l0"]`.

Action and observation order are not part of CDRF: a controller maps names to indices itself.

## Reference
- [[Reference/09 Converters#11.1 Names|§11.1 Names]]

## Relates To
- [[Pipeline/Converters/index|Converters]]: parent
- [[Nodes]] · [[Edges]]: where ids come from
