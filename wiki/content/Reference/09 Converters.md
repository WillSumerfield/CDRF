---
title: "§11 Converters"
tags: [leaf]
---
<!-- wiki -->
## Summary
What every converter must do: names in the output, trees and cycles, anchors, what to do with what the target can't
hold, and the rules for VSim, MJCF and URDF. Plain-words version: [[Pipeline/Converters/index|Converters]].
<!-- /wiki -->
## 11. Converters
<!-- wiki -->
What this is → [[Pipeline/Converters/index|Converters]]
<!-- /wiki -->

A converter writes one graph as one simulator file (`vsim`, `mjcf`, `urdf`, …) plus, when needed, a sidecar.

### 11.1 Names
<!-- wiki -->
What this is → [[Output names]]
<!-- /wiki -->

| Graph element | Name in the output |
|---|---|
| node `n` | link/body `n` |
| joint `k` of edge `e` | `e/k` |
| anchor joint `k` of node `n` | `n.anchor/k` |
| site `s` of node `n`, and its sensor | `n.s` (MJCF: an imu's sensors are `n.s.acc` and `n.s.gyro`, a frame's `n.s.pos` and `n.s.quat`) |
| wrap at site `s` of node `n` (MJCF) | the geom `n.s.wrap` |
| hyperedge `h` | `h` (a coupling in VSim and URDF has no name: it is part of its follower joint) |
| actuator of a joint or hyperedge | the joint's or hyperedge's name |
| fixed joint of a rigid edge, where a converter keeps its child as its own body | `e` |
| link between joints in series (a stage), after joint `j` | `j.stage` |
| what pins an anchored base `n` to the world | VSim: the link `n.anchor`, when the anchor has joints. URDF: the link `world`, with a fixed joint `n.anchor` when it has none |

Action and observation order are not part of CDRF; consumers map names to indices.

### 11.2 Trees and cycles
<!-- wiki -->
What this is → [[Layout]]
<!-- /wiki -->

1. A simulator that needs a tree picks a **base**: the graph's `root`, else the first anchored node in `nodes`
   order, else the first node.
2. It lays a spanning tree out from the base by breadth-first search, taking edges in `edges` order and in either
   direction (an edge entered from its child is inverted). Physics does not depend on the choice.
3. An edge left over closes a cycle. A converter closes it natively if its simulator can (e.g. an MJCF equality
   constraint), else refuses, naming the edge.
4. A disconnected graph becomes several bodies, or is refused.
5. The VSim, MJCF and URDF converters today refuse: a cycle; a disconnected graph; an anchored node other than the
   base; a jointed edge entered from its child; a spherical or universal joint.

**Rigid merging.** A node's `merge_rigid` overrides the root space's `settings.merge_rigid_default`, which defaults
to `true`. `false` **must** keep that node as a separate output body/link named after it, even when it has no body
or sensor. The parent is the spanning-tree parent selected by layout, not necessarily an edge's declared parent.
This protects that node's boundary only: descendants may still merge into it. `true` permits merging across a
rigid edge; it never removes a joint, overrides sensor requirements, or overrides MJCF's `keep_bodies` option.
All three tree converters honour this policy; it does not change the multi-joint stage layout.

**Hinge zero offsets.** Revolute and continuous `zero_offset` values are included in the physical zero pose and
joint axes before conversion, including anchors and hinges in series. VSim, MJCF and URDF write that geometry;
reported joint coordinates still start at 0, with unchanged limits, spring references and position targets.
Converters do not apply an additional coordinate shift or report the offset as dropped.

### 11.3 Anchors
<!-- wiki -->
What this is → [[Anchors]]
<!-- /wiki -->

Anchor joints become joints between the world and the base (or between the world and each other anchored node, where
the simulator allows several). A floating base becomes a free body.

### 11.4 What the target cannot hold
<!-- wiki -->
What this is → [[Sidecar]]
<!-- /wiki -->

In order of preference, a converter:

1. writes it natively;
2. writes it to the **sidecar** `<output>.json`, if the converter has a runtime helper that applies it through the
   simulator's API;
3. emulates it (e.g. a capsule as a cylinder and two spheres) and reports the emulation;
4. drops it and reports it.

Every converter writes couplings. The file still starts every joint at 0, where a coupling with a non-zero `offset`
doesn't hold, so each of those is reported as a default: how far off it starts, and start positions for every joint
in its chain that match. They are the ones closest to the chain's first leader at 0 that keep every joint within its
limits; if there are none, the report says so. The task sets them.

MJCF also writes tendons and slider-cranks; VSim and URDF drop and report them. Every converter today drops and
reports: compliance, on rigid edges too; a non-zero `initial` (the file
starts every joint at 0); adhesion and site-transmission drives; and collisions §9.1 asks for that the output can't
make, because the two nodes share a link or their links never collide. Nodes that can't move relative to each other
count only across an edge with `collide: true`. On each collision shape it writes, it reports as a default every
contact number left unstated (one of `static` and `dynamic` stands in for the other).

In strict mode (`strict=True`, `--strict`) it refuses instead of 3 or 4. No converter uses 2 yet:
`cdrf.convert.vsim.apply` is the hook for VSim's API-only friction, tendons and deformables, and `applied` is empty.

The sidecar is JSON:

| Field | Meaning |
|---|---|
| `cdrf` | the format version |
| `target` | the converter's target |
| `space` | name + hash |
| `applied` | what the runtime helper sets up |
| `user_features` | every user feature, by element id |
| `tags` | optional: `nodes`, `edges`, `hyperedges`, each mapping original graph-element id → sorted qualified tag names; omitted when no element has tags |
| `report` | every emulation, drop and default used: a list of `{element, what, action}`, `action` `emulated`, `dropped` or `default` |

Tags remain on original graph elements even if nodes merge into one simulator link. Equal ids in different
element kinds remain separate. Names are qualified from the root Space, without the selector's `#` prefix.
Tags are retained metadata, not a dropped physical capability, and do not cause strict conversion to fail.

### 11.5 VSim
<!-- wiki -->
What this is → [[VSim converter]]
<!-- /wiki -->

1. The VSim converter writes a tree of links whose frames are parallel to the base node's.
2. A node joins its tree parent's link across a rigid edge when rigid merging is allowed (§11.2), unless it has
   a body and a sensor site (a contact reading is per link); a separate child hangs on a fixed joint.
3. A link's mass is a density when all its collision shapes share one and no body in it has an `inertial`, else its
   resolved inertial.
4. Stages and bodiless links take `vsim.stage_mass` (kg) and `vsim.stage_inertia` (kg·m², isotropic) from the edge
   they hang on (for the base and its anchor's stages, the base node), else a reported default.
5. It writes `touch` sensors and `torque` drives. A joint's `effort` and `velocity` go on its `<limit>`, so only when
   it has a limit; unstated ones are 3.4e38, reported as a default. On a joint with no limit, stated ones are
   dropped and reported. VSim never collides a joint's two links.
6. Other sensors and controls, sensor noise, `time_constant`, `spring_ref`, friction, restitution, contact,
   `vsim` settings (all set through VSim's API), `mujoco` settings, colours, textures, ellipsoids, collision groups,
   exclusions between non-adjacent links and deformables are dropped and reported. A mesh collides as its convex hull (reported when `convex` asks for more),
   and is referenced by absolute path, not copied.
7. VSim has no true cylinder: it builds one as a capsule of the same radius and length (caps included in its mass
   and contacts), reported as an emulation.
8. A coupling is a `<mimic>` (`joint`, `multiplier`, `offset`) on its follower, whose drive is written as on any joint.
9. A link's `<miscellaneous contactOffset>` is the largest `margin` of its shapes, reported as emulated when they
   differ.

### 11.6 MJCF
<!-- wiki -->
What this is → [[MJCF converter]]
<!-- /wiki -->

1. The MJCF converter writes the robot alone (no floor or light, and an `<option>` only for
   `settings.mujoco.integrator`), with the VSim converter's links as bodies and their frames parallel to the base
   node's.
2. Joints in series get stage bodies, as in VSim (`mujoco.stage_mass`, `mujoco.stage_inertia`). The two
   links they join get a contact exclusion, unless the edge says `collide: true`.
3. A floating base has a `<freejoint/>`; an anchored one hangs on the world through its anchor's joints.
4. Every body's inertial is the resolved one written out (`inertiafromgeom="false"`).
5. Shapes keep their kind (a cylinder is a cylinder); MuJoCo collides a mesh's convex hull.
6. When any friction is stated, all three of MuJoCo's coefficients are written: sliding (`dynamic`, or `static` when
   there is no `dynamic`), `torsional` and `rolling`, MuJoCo's default for each unstated one. A `static` that
   differs from `dynamic` is reported. Soft contact is `solref` (stiffness and damping), which needs both: one alone
   is dropped and reported. `margin` and the `mujoco` settings are written as given on the geom (on the joint for
   `solreflimit`, `solimplimit`); `mujoco.solref` replaces the stiffness and damping, which are reported.
7. Drives on joints: `torque` is a `<motor>` with `gear`, `position` a `<position>` with `kp` and `kv` (`kd`, else
   0), and `velocity` a `<velocity>` whose `kv` is `kp`. A `position` or `velocity` drive's action is its target, so
   MuJoCo's gear stays 1. `action_range` is `ctrlrange` and `effort` the joint's `actuatorfrcrange`. Joint `dynamics`
   map to `stiffness springref damping frictionloss armature`.
8. Sensors `touch` (a site sphere holding the node's link, or `mujoco.touch_radius`), `force`, `torque`, `imu`
   (`.acc`, `.gyro`), `magnetometer`, `velocimeter` and `frame` (`.pos`, `.quat`) are written.
9. Collision exclusions are written as `<exclude>`, except between a body and its parent where MuJoCo already skips
   them. It doesn't skip a base welded to the world and that base's jointed children.
10. `velocity` limits, `time_constant`, other controls, a `position` or `velocity` drive without `kp`, `ki`, `kd` on
    a `velocity` drive, a `gear` other than 1 on a `position` or `velocity` drive, sensor noise, restitution, `vsim`
    settings, textures, other sensors and deformables are dropped and reported.
11. A coupling is an `<equality>` `<joint>`: `joint1` the follower, `joint2` the leader,
    `polycoef="offset ratio 0 0 0"`. The follower's drive is written as on any joint. The coupling's stiffness is
    `settings.mujoco.coupling`; unset fields are `solref="0.004 1" solimp="0.999 0.999 0.001"`, stiffer than
    MuJoCo's default, reported as a default.
12. A tendon is a `<fixed>` or `<spatial>`: `damping`, `limit` as `range`, and, when `stiffness` isn't 0,
    `stiffness` with `springlength` `"0 rest_length"` (spatial, so it only pulls) or `"rest_length"` (fixed). MuJoCo
    applies the damping even while a cord is slack. A fixed tendon adds up the `coef`s of a joint listed more than
    once.
13. The sites a route names are written, whether or not they have a sensor. A wrap is a `<geom>` that doesn't collide
    and adds no mass. MuJoCo ignores a wrap cylinder's length, which is dropped and reported.
14. A tendon's drive is written as in 7, acting on the tendon, except that its force limits are the actuator's
    `forcerange`: from `-effort` (-3.4e38 when unset) to 0 for a spatial tendon, so it only pulls, and ±`effort`, when
    set, for a fixed one. MuJoCo applies `forcerange` before `gear`, so a `torque` drive's limits are divided by its
    `gear`. A site-transmission drive is dropped and reported.
15. MuJoCo ignores a range whose ends are equal (a limit, an `action_range`, or an `effort` of 0). The lower end is
    moved down by 1e-9 (times its size, if over 1) so that it applies.
16. A slider-crank is only an actuator, with `cranksite`, `slidersite` and `cranklength`. Its two sites are always
    written. Its drive is written as in 14, with force limits of ±`effort` when set. Where the rod can't reach,
    MuJoCo puts the pin level with the crank.
17. When the space has collision groups, every collision geom gets `contype` and `conaffinity`: bit 0 is `world`
    (MuJoCo's default scene geom, 1 and 1, collides as `world`), `default` has bit 1 and every bit in its affinity,
    and each group has a bit of its own and the bits of the groups it lists in its affinity. More than 30 groups are
    refused.
18. With `keep_bodies`, every node with a body is its own MuJoCo body, also across a rigid edge, and an edge's
    joints all sit on its child body in order, with no stage bodies. This keeps an imported robot's bodies as they
    were.

### 11.7 URDF
<!-- wiki -->
What this is → [[URDF converter]]
<!-- /wiki -->

1. The URDF converter writes the same links, with stage links between joints in series (`urdf.stage_mass`,
   `urdf.stage_inertia`).
2. A floating base is the root link (the loader's fixed/floating flag decides); an anchored one hangs on a `world`
   link.
3. URDF has no capsule: it is a cylinder and two spheres (emulated).
4. `effort` and `velocity` go on the joint's `<limit>`; on a limited joint, unstated ones are 3.4e38, reported as a
   default. A prismatic joint with no limit gets ±3.4e38.
5. Beyond plain URDF it writes ROS `<transmission>`s (a motor's gear as `mechanicalReduction`), `<gazebo>` tags
   (joint `springStiffness` and `springReference`, `selfCollide`, a contact sensor per `touch` site, and per link
   `mu1`/`mu2` (`static`, else `dynamic`) and `kp`/`kd` (whichever are stated), from its first shape that states
   friction or contact; if its shapes differ, that is reported as emulated) and a `<mujoco><compiler>` that keeps
   visuals, fixed links and mesh paths.
6. Joint stiffness is reported as emulated, since only Gazebo reads it. Armature, action ranges, `time_constant`,
   other controls, sensors other than `touch`, sensor noise, restitution, `margin`, `mujoco` and `vsim` settings,
   textures, ellipsoids, collision groups,
   exclusions between non-adjacent links, torsional and rolling friction, a `dynamic` that differs from `static`, a
   collision mesh's `convex` (the loader decides) and deformables are dropped and reported.
7. Loaders are taken to skip collisions between a joint's two links, as MuJoCo and VSim do.
8. A coupling is a `<mimic>` (`joint`, `multiplier`, `offset`) on its follower. The follower's drive is dropped and
   reported, since ros2_control takes no commands on a mimic joint; its `effort` and `velocity` stay on `<limit>`.

MJCF and URDF reference meshes by their path relative to the document's base; saving copies them beside the file,
an ASCII STL written as binary (the only STL MuJoCo reads).
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Pipeline/Converters/index|Converters]] · [[Output names]] · [[Layout]] · [[Sidecar]]: in plain words
- [[VSim converter]] · [[MJCF converter]] · [[URDF converter]]
<!-- /wiki -->
