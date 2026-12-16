---
title: Drives
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]], on a [[Concepts/Space/Node types/index|node type]]. An edge
> type's [[Joints|joint]] says which drive turns it.

## Summary
A drive is a motor, or something like one, carried by a part. The walker's knee carries a small torque motor,
`main`, and the joint above each knee is turned by it. Because the motor belongs to the knee, a knee brings its motor
wherever it goes.

```json
"drives": {"main": {"control": "torque", "gear": 0.93, "effort": 3.4, "velocity": 6.81,
                    "action_range": [-1, 1], "axis": [0, 1, 0], "limit": [-1.5, 1.5],
                    "dynamics": {"damping": 0.137, "armature": 0.0001}}}
```

## Details
- **Control modes.** `torque` (the action is a torque), `position` and `velocity` (the action is a target, with
  `gains` `kp kd ki`), `pneumatic` (a cylinder whose pressure follows the action), `muscle` (MuJoCo's muscle model)
  and `adhesion` (pulls the part's shapes onto whatever they touch).
- **Scaling.** `gear` turns an action `u` into `gear·u` N·m or N. `action_range` clips the action; `effort` and
  `velocity` cap force and speed; `time_constant` adds a first-order lag.
- **Joint defaults.** `axis`, `limit`, `zero_offset` and `dynamics` on a drive are defaults for every joint it turns. That's why the
  walker's edge types write no axis: the knee's drive supplies `[0, 1, 0]`. A drive's `axis` is in its node's frame.
- **Which drive.** A joint with `driver: "child"` uses the child's `main`; `child.<name>` picks another.
- **Transmission.** By default a drive acts on the joints (and tendons) that name it. With
  `{"site": …, "direction": …}` it instead pushes at a site, like a thruster.

## Rules
- `gains` only with `position` or `velocity`. The `pneumatic`, `muscle` and `adhesion` blocks only with their
  mode, where they are required.
- An `adhesion` or site-transmission drive acts on its own node, and no joint may name it.
- A drive a joint names must exist on its driver.
- `zero_offset` is for revolute and continuous joints only. It can read a normal node feature of any name;
  naming a feature `zero_offset` alone does nothing. An explicit joint value overrides the drive's, including 0.

For example, a node type can declare selectable physical zero poses and wire them to its drive:

```json
"features": {"zero_offset": {"type": "real", "values": [-0.3, 0, 0.3], "default": 0, "unit": "rad"}},
"drives": {"main": {"control": "torque", "axis": [0, 0, 1], "limit": [-1, 1],
                    "zero_offset": "${zero_offset}"}}
```

## In simulators
| | VSim | MJCF | URDF |
|---|---|---|---|
| `torque` | `<motor>` with `gear` | `<motor>` with `gear` | ROS `<transmission>`, gear as `mechanicalReduction` |
| `position` | reported | `<position>`: `kp`, and `kd` as `kv` | reported |
| `velocity` | reported | `<velocity>`: `kp` as `kv` | reported |
| `pneumatic`, `muscle` | reported | reported | reported |
| `action_range` | the motor's limits | `ctrlrange` | reported |
| `effort`, `velocity` | on the joint's `<limit>`; reported when the joint has no limit | `effort` as `actuatorfrcrange`; `velocity` reported | on the joint's `<limit>` |
| `time_constant` | reported | reported | reported |
| adhesion and site-transmission drives | reported | reported | reported |

The table is for drives on joints. In MJCF, [[Tendons]] can have `torque`, `position` and `velocity` drives too, with
`L` in place of `q`; a spatial tendon's only pulls. So can [[Slider cranks]], with the pin's travel in place of `q`.

In MJCF, with action `u`, joint position `q` and speed `q̇`:
- **Forces.** `position` applies `kp·(u − q) − kd·q̇`, and `velocity` applies `kp·(u − q̇)`. `effort` caps both. A
  drive without `kp` is dropped whole. `ki`, and `kd` on a `velocity` drive, are dropped. All of these are reported.
- **Gear.** `u` is the target itself, so any `gear` other than 1 is dropped and reported.
- **Stability.** Strong damping on a light part can go unstable: the joint jitters, misses its target or blows up.
  `effort` can hide it by capping the force, so MuJoCo may give no warning. It happens with MuJoCo's default
  integrator, Euler, roughly when `kd·timestep` (`kp·timestep` for a `velocity` drive) is over twice the joint's
  effective inertia, armature included. Lower the gain, shorten the timestep, or try
  `implicitfast` (the space's `settings.mujoco.integrator`, see [[Settings]]). The timestep is the task's.

## Reference
- [[Reference/04 Node types|§6.4 Drives]]

## Relates To
- [[Concepts/Space/Node types/index|Node types]]: parent
- [[Joints]]: what drives turn
- [[Anchors]]: anchor joints use `self` drives
- [[Tendons]]: a tendon can carry its own drive
- [[Slider cranks]]: a drive that pushes through a rod
