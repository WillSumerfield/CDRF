---
title: Sensors
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]], on a [[Sites|site]].

## Summary
A sensor tells the controller something the joints don't. A foot that knows it's touching the ground has a `touch`
sensor; the walker's knee feels the load through it with `force`. Joint angles, joint speeds and motor forces are always
available and need no sensor.

```json
"tip": {"xyz": ["${length}", 0, 0], "sensor": {"kind": "force"}}
```

## Details
| `kind` | Reads |
|---|---|
| `force`, `torque` | the load the node passes through its edge toward the base, in the site frame |
| `imu` | accelerometer and gyro |
| `touch` | normal force on the node's shapes near the site |
| `camera` | an image along the site's +x (`fov`, `resolution`) |
| `rangefinder` | distance along +x (`max_range`) |
| `magnetometer` | the magnetic field |
| `velocimeter` | the site's linear velocity |
| `frame` | the site's pose |

`noise` is the standard deviation of Gaussian noise added to the reading; default 0. A camera must
give both `fov` and `resolution`; a rangefinder's `max_range` is optional.

## In simulators
| | VSim | MJCF | URDF |
|---|---|---|---|
| `touch` | contact sensor on the node's link | a sphere holding the whole link, or of radius `mujoco:touch_radius` | Gazebo contact sensor |
| `force`, `torque`, `imu`, `magnetometer`, `velocimeter`, `frame` | reported | written | reported |
| `camera`, `rangefinder` | reported | reported | reported |
| `noise`, on a sensor that is written | reported | reported | reported |

VSim reads contact per link, so in all three a node with a body and a sensor site keeps its own link instead of merging into its
parent.

## Reference
- [[Reference/04 Node types#6.2 Sites **E**|§6.2 Sites]]

## Relates To
- [[Concepts/Space/Node types/index|Node types]]: parent
- [[Sites]]: where sensors sit
- [[Layout]]: the base `force` and `torque` read toward
