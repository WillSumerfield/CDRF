---
title: "§7 Materials and edge types"
tags: [leaf]
---
<!-- wiki -->
## Summary
Materials (density, friction, contact, elasticity), simulator settings, and edge types: which node types may join, where, and through
which joints. Plain-words versions: [[Materials]], [[Concepts/Space/Edge types/index|Edge types]], [[Joints]].
<!-- /wiki -->
## 7. Materials and edge types

### 7.1 Materials **E**
<!-- wiki -->
What this is → [[Materials]]
<!-- /wiki -->

```json
"materials": {"pla": {"density": 1250, "friction": {"static": 0.6, "dynamic": 0.5, "torsional": 0.005,
                      "rolling": 0.0001}, "restitution": 0.1, "contact": {"stiffness": 1e5, "damping": 50},
                      "margin": 0.001, "mujoco": {"condim": 3, "solimp": [0.9, 0.95, 0.001]},
                      "vsim": {"roughness": 0.2}}}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `density` | ≥ 0, kg/m³ | none: shapes using it add no mass (§6.3) | mass per volume of shapes using it |
| `friction.static` | ≥ 0 | converter's † | static coefficient |
| `friction.dynamic` | ≥ 0 | converter's | sliding coefficient |
| `friction.torsional` | ≥ 0, m | converter's | resistance to spinning |
| `friction.rolling` | ≥ 0, m | converter's | resistance to rolling |
| `restitution` | 0 … 1 | converter's | bounce |
| `contact.stiffness` | ≥ 0, N/m | converter's | soft-contact spring |
| `contact.damping` | ≥ 0, N·s/m | converter's | soft-contact damper |
| `margin` | ≥ 0, m | converter's | distance at which contact starts |
| `mujoco.condim` | `1`, `3`, `4`, `6` | MuJoCo's | MuJoCo only: contact dimensions (`1` no friction, `3` sliding, `4` + torsional, `6` + rolling) |
| `mujoco.solimp` | 3 to 5 numbers | MuJoCo's | MuJoCo only: contact impedance |
| `mujoco.solref` | 2 numbers | MuJoCo's | MuJoCo only: contact reference, either form |
| `mujoco.priority` | integer | MuJoCo's | MuJoCo only: which shape's numbers a contact takes |
| `vsim.roughness` | ≥ 0 | VSim's | VSim only: material roughness |
| `elastic.youngs_modulus` * | ≥ 0, Pa | — | stiffness of a deformable body |
| `elastic.poisson_ratio` * | (−1, 0.5) | — | lateral strain ratio |
| `elastic.damping` | ≥ 0 | — | internal damping |

\* required when `elastic` is given; `elastic` is required by deformable bodies (§6.3).

† a **converter** is the program that writes a graph as one simulator's robot file (§11). "Converter's" means that
simulator's own default, or the value its converter picks, which the converter **must** report (§11.4).

1. When two shapes touch, the converter's simulator combines their materials by its own rule.
2. A contact field (`friction`, `restitution`, `contact`, `margin`, `mujoco`, `vsim`) missing from a material, or
   on a shape with no material and no `settings.material` (§7.3), takes the converter's default.
3. Expressions in a material read only parameters (§3.2); `mujoco` fields are literals.
4. A shape's `mujoco` and `vsim` fields replace its material's field by field.
5. In MuJoCo, `mujoco.solref` replaces `contact.stiffness` and `contact.damping`, which are reported dropped.
6. A field under `mujoco` or `vsim` that this spec doesn't list is invalid. A user's own settings go in `user`
   features (§3.3).

### 7.3 Settings
<!-- wiki -->
What this is → [[Settings]]
<!-- /wiki -->

```json
"settings": {"material": "pla",
             "mujoco": {"integrator": "implicitfast", "joint": {"solreflimit": [0.02, 1]},
                        "coupling": {"solref": [0.004, 1], "solimp": [0.999, 0.999, 0.001]}}}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `material` | material name (§7.1) | none | the material of collision shapes that name none |
| `merge_rigid_default` | boolean | `true` | allow nodes to merge into their layout parent's output body across rigid edges; a node's `merge_rigid` overrides this (§10, §11.2) |
| `mujoco.integrator` | `Euler`, `RK4`, `implicit`, `implicitfast` | MuJoCo's | MuJoCo only: the integrator |
| `mujoco.joint` | as a joint's `mujoco` (§7.2) | none | MuJoCo only: every joint's limit settings, under its own |
| `mujoco.coupling.solref` | 2 numbers | `[0.004, 1]` | MuJoCo only: how stiffly a coupling holds its ratio |
| `mujoco.coupling.solimp` | 3 to 5 numbers | `[0.999, 0.999, 0.001]` | MuJoCo only: a coupling's impedance |

1. Only the space being converted counts: an imported space's `settings` are ignored.
2. Nothing overrides `mujoco.integrator`; a joint's own `mujoco` fields replace `mujoco.joint`'s field by field.
3. Settings are part of the space and its hash (§12). Scene settings (timestep, solver, gravity, fluid, the floor's
   contacts) are not: they belong to whatever loads the robot.

### 7.2 Edge types
<!-- wiki -->
What this is → [[Concepts/Space/Edge types/index|Edge types]]
<!-- /wiki -->

```json
"edge_types": {"knee_any": {"parent": "Effector/Knee", "child": "re:.*", "parent_port": "out", "child_port": "in",
               "where": "child.mount == 'up'", "mate": {…}, "joints": […], "compliance": {…}, "collide": false,
               "features": {…}}}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `parent` **req** | pattern (§3.4) | — | node types allowed as parent |
| `child` **req** | pattern | — | node types allowed as child |
| `parent_port` **req** | port id or `re:` pattern | — | parent ports allowed |
| `child_port` **req** | port id or `re:` pattern | — | child ports allowed |
| `where` | boolean expression | — | the type applies only where it is true; absent, it always applies |
| `mate` **E** | frame | identity | the child port's frame in the parent port's frame, with every joint's geometric motion at 0 (reported hinge coordinate `q = -zero_offset`) |
| `joints` | list of joints (below) | `[]`: rigid | in series, parent side first |
| `compliance.stiffness` **req** **E** | 6-vector, x y z rx ry rz | — | a spring at the mate, in the parent port frame, on the axes no joint frees |
| `compliance.damping` **E** | 6-vector | zeros | its damper, same axes |
| `collide` | bool | `false` | whether the parent and child nodes collide with each other |
| `features` | name → feature (§3.3) | `{}` | the edge type's own features |
| `tags` | list of tag names (§3.5) | `[]` | author-defined type classifications, inherited by every edge |
| `description` | text | — | documentation |

1. **An edge type is the permission**: a graph edge is valid only against its type (§10.1).
2. Two edge types **may** match the same pair of ports; a graph edge names which one it uses.
3. Expressions read own features, `parent.<f>`, `child.<f>` and parameters (§3.2).

**Pose.** With joints `J₁ … Jₙ` at positions `q`, the child's node frame in the parent's node frame is

```
T = P_parent · J₁(q₁ + o₁) · … · Jₙ(qₙ + oₙ) · M · P_child⁻¹
```

where `P_parent` and `P_child` are the ports and `M` the mate. For a revolute or continuous joint, `o` is its resolved
`zero_offset`; for all other joint types, `o = 0`. Joints sit at the parent port, in series, parent side first;
joint *k*'s declared axis is expressed in the frame after the preceding joints' motions. Offsets compose with
the existing mate, including its translation; they do not replace it.

#### Joints **E**
<!-- wiki -->
What this is → [[Joints]]
<!-- /wiki -->

| Field | Value | Default | Meaning |
|---|---|---|---|
| `type` **req** | `revolute`, `continuous`, `prismatic`, `spherical`, `universal` | — | kind of motion |
| `driver` **req** | `parent`, `child`, `parent.<drive>`, `child.<drive>`, `none` | — | whose drive turns it; a bare `parent`/`child` means its `main` drive |
| `axis` | unit 3-vector, parent port frame | the drive's | revolute, continuous and prismatic |
| `axes` | two unit 3-vectors, parent port frame | — | universal only, where it is required |
| `limit` | `[lo, hi]` rad or m; spherical: the cone half-angle | the drive's | a continuous joint has none and ignores its drive's |
| `zero_offset` **E** | number, radians; revolute and continuous only | the drive's, else `0` | positive-axis rotation of the physical pose at reported coordinate `q = 0` |
| `dynamics.damping` | ≥ 0 | the drive's, else `0` | viscous damping |
| `dynamics.stiffness` | ≥ 0 | the drive's, else `0` | spring toward `spring_ref` |
| `dynamics.spring_ref` | number | the drive's, else `0` | the stiffness's rest position |
| `dynamics.friction` | ≥ 0 | the drive's, else `0` | dry friction |
| `dynamics.armature` | ≥ 0 | the drive's, else `0` | rotor inertia |
| `initial` | a number; spherical: an axis-angle 3-vector; universal: two numbers | — | start position; a graph edge **may** override it (§10) |
| `mujoco.solreflimit` | 2 numbers | `settings.mujoco.joint`'s, else MuJoCo's | MuJoCo only: limit reference |
| `mujoco.solimplimit` | 3 to 5 numbers | `settings.mujoco.joint`'s, else MuJoCo's | MuJoCo only: limit impedance |

1. A driven joint takes `axis`, `limit`, `zero_offset` and `dynamics` from its driver's drive, field by field, wherever it states
   none.
2. A drive's `axis` is in its own node's frame and is mapped into the joint's reference frame before offsets: for a `child`
   driver by the rotation of `M · P_child⁻¹`, for a `parent` driver by the inverse rotation of `P_parent`.
3. A revolute, continuous or prismatic joint **must** have an `axis`, and a revolute joint a `limit`: its own or its
   drive's. A `none` joint has no drive, so it states its own; it is unactuated. A drive has no `axes`, so a
   universal joint always states its own. A spherical joint needs none.
4. A prismatic joint with no `limit` (its own or its drive's) slides without limit.
5. The drive's actuation turns the joint.
6. `zero_offset` changes the morphology's physical zero pose. Limits, `initial`, `spring_ref`, position targets
   and coupling coordinates remain in reported joint coordinates, relative to that zero. It is not a sensor
   calibration that preserves the old physical stops. An explicit joint value, including `0`, overrides its
   drive's default. A passive hinge may set it directly. Declaring or inheriting it on another joint type is invalid.
7. A node feature named `zero_offset` has no automatic meaning. A drive may read an ordinary feature as
   `"zero_offset": "${zero_offset}"`; an edge joint may read `"${child.zero_offset}"` or
   `"${parent.zero_offset}"`. Those features use the ordinary fixed/free, range/list and shared rules (§3.3).

| Kind | Written as |
|---|---|
| rigid | no joints |
| child-driven | one joint, `driver: "child"` |
| parent-driven | one joint, `driver: "parent"` |
| double | two joints (e.g. one parent-driven, one child-driven) |
| passive | `driver: "none"` with its own axis and limit |
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Materials]] · [[Concepts/Space/Edge types/index|Edge types]] · [[Joints]] · [[Compliance]] · [[Where]]: in plain words
<!-- /wiki -->
