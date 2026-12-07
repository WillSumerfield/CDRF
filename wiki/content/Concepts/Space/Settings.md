---
title: Settings
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]]: `settings` for the whole space, and `margin`, `mujoco` and `vsim`
> on [[Materials]], shapes and [[Joints]].

## Summary
Settings are the simulator numbers a robot needs beyond its parts: how soft its contacts are, how its joint limits
give, which integrator MuJoCo steps it with. Neither example sets any; this one is MuJoCo's Hopper, imported:

```json
"materials": {"hopper": {"density": 1000, "friction": {"dynamic": 0.9}, "margin": 0.001,
                         "mujoco": {"condim": 1, "solimp": [0.8, 0.8, 0.01], "solref": [0.02, 1]}}},
"settings": {"material": "hopper", "mujoco": {"integrator": "RK4",
             "joint": {"solreflimit": [0.02, 1], "solimplimit": [0, 0.8, 0.03]}}}
```

## Details
- **Rigid merging.** `settings.merge_rigid_default` defaults to `true`. Set it to `false` to keep separate named
  output bodies/links across rigid edges. A graph node's `merge_rigid` overrides that default for its own boundary.
  This works in VSim, MJCF and URDF; sensor requirements can still keep a body separate when merging is allowed.
- **Shared settings** are what MuJoCo and VSim both have, so every converter translates them: friction, contact
  stiffness and damping, and `margin` (how far apart contact starts), on [[Materials]]; self-collision, in
  [[Collision]] groups.
- **Simulator-only settings** are under `mujoco` or `vsim`, and only that simulator's converter writes them. They are
  listed in the spec and checked: an unknown one is invalid. A user's own settings go in [[Features]].
  - On a material or shape: `mujoco.condim`, `solimp`, `solref`, `priority`; `vsim.roughness`.
  - On a joint: `mujoco.solreflimit`, `solimplimit`.
- **Space-wide** `settings`: `material`, the material of every shape that names none; `mujoco.integrator`;
  `mujoco.joint`, every joint's limit settings; `mujoco.coupling`, how stiffly [[Couplings]] hold.
- **What isn't here.** Timestep, solver, gravity, fluid and the floor are the scene's: whatever loads the robot sets
  them.

## Rules
- The nearest wins: a shape's own over its material's over `settings.material`'s; a joint's own over `mujoco.joint`.
  `mujoco` and `vsim` merge field by field.
- `mujoco.solref` replaces contact stiffness and damping in MuJoCo.
- Nothing overrides `mujoco.integrator`; an imported space's `settings` are ignored.
- Settings are part of the [[Space hash]].

## In simulators
| | VSim | MJCF | URDF |
|---|---|---|---|
| `margin` | the link's `contactOffset`, its shapes' largest | `margin` | reported |
| `mujoco` | reported | written as given | reported |
| `vsim` | reported: VSim sets it through its API | reported | reported |
| `integrator` | reported | `<option integrator>` | reported |

## Reference
- [[Reference/05 Materials and edge types#7.3 Settings|§7.3 Settings]]
- [[Reference/05 Materials and edge types#7.1 Materials **E**|§7.1 Materials]]

## Relates To
- [[Concepts/Space/index|Space]]: parent
- [[Materials]]: where contact settings live
- [[Collision]]: self-collision
- [[Joints]]: limit settings
- [[Couplings]]: coupling stiffness
- [[Features]]: a user's own settings
- [[Space hash]]: settings are hashed
