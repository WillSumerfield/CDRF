---
title: "§6 Node types"
tags: [leaf]
---
<!-- wiki -->
## Summary
Node types: their ports, sites and sensors, bodies (rigid or deformable), drives and anchors.
Plain-words version: [[Concepts/Space/Node types/index|Node types]].
<!-- /wiki -->
## 6. Node types
<!-- wiki -->
What this is → [[Concepts/Space/Node types/index|Node types]]
<!-- /wiki -->

```json
"node_types": {"Effector/Knee": {"features": {…}, "ports": {…}, "sites": {…}, "body": {…}, "drives": {…}}}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `features` | name → feature (§3.3) | `{}` | the type's own features |
| `tags` | list of tag names (§3.5) | `[]` | author-defined type classifications, inherited by every node |
| `root` | bool | `false` | its nodes may be a graph's **root** |
| `ports` **E** | id → frame (§6.1) | `{}` | where edges attach |
| `sites` **E** | id → site (§6.2) | `{}` | sensors, tendon routes, wraps, thrust |
| `body` **E** | rigid or deformable body (§6.3) | none: massless | what it is made of |
| `drives` **E** | name → drive (§6.4) | `{}` | its actuators |
| `description` | text | — | documentation |

1. Each node has its own frame (the **node frame**); every frame below is given in it.
2. `root: true` marks a type whose nodes may be a graph's **root** (§10): the part a robot is built out from,
   which tree converters make the base. A root type **may** still appear as an ordinary node elsewhere.

### 6.1 Ports **E**
<!-- wiki -->
What this is → [[Ports]]
<!-- /wiki -->

`ports` maps a port id to a frame. Each port carries at most one edge in a graph.

### 6.2 Sites **E**
<!-- wiki -->
What this is → [[Sites]], [[Sensors]]
<!-- /wiki -->

`sites` maps a site id to a frame (inline `xyz`/`rpy`/`quat`) plus, optionally:

| Field | Value | Default | Meaning |
|---|---|---|---|
| `sensor.kind` **req** | below | — | what the sensor reads |
| `sensor.noise` | ≥ 0 | `0` | standard deviation of additive Gaussian noise |
| `sensor.fov` | rad | — | field of view; `camera` only, where it is required |
| `sensor.resolution` | `[w, h]` | — | pixels; `camera` only, where it is required |
| `sensor.max_range` | ≥ 0, m | — | furthest reading; `rangefinder` only |
| `wrap` | `{"sphere": {radius}}` or `{"cylinder": {radius, length}}` | — | a surface a spatial tendon wraps around (§8); cylinder axis along the site's z |

| `kind` | Reads |
|---|---|
| `force`, `torque` | the load the site's node transmits through its edge toward the converter's base (§11.2), in the site frame |
| `imu` | accelerometer + gyro |
| `touch` | normal force on the node's shapes near the site |
| `camera` | an image looking along the site's +x |
| `rangefinder` | distance along +x |
| `magnetometer` | the magnetic field |
| `velocimeter` | the site's linear velocity |
| `frame` | the site's pose |

Joint position and velocity, and actuator force, are always observable and need no sensor.

### 6.3 Body
<!-- wiki -->
What this is → [[Concepts/Space/Node types/Body/index|Body]]
<!-- /wiki -->

A node is massless with no `body`. Otherwise its body is **rigid** or **deformable**.

**Rigid:**

| Field **E** | Value | Default | Meaning |
|---|---|---|---|
| `collision` | list of collision shapes | `[]` | shapes the simulator collides |
| `visual` | list of visual shapes | the collision shapes | shapes the simulator draws |
| `inertial.mass` **req** | ≥ 0, kg | — | explicit mass |
| `inertial.com` | 3 numbers, node frame | `[0, 0, 0]` | centre of mass |
| `inertial.inertia` | `ixx iyy izz` (**req**), `ixy ixz iyz` (default `0`) | zero: a point mass | about the COM, in node axes |
| `scale` | `[sx, sy, sz]` | `[1, 1, 1]` | applied to every mesh in the body, about the node origin, in node axes |
| `scaling` | `none`, `uniform-density`, `fixed-mass` | `none` | how an explicit `inertial` follows `scale` (§6.3.1) |

A non-uniform `scale` on a mesh whose frame is rotated against the node axes would shear it, and is refused.

**Collision shape:**

| Field | Value | Default | Meaning |
|---|---|---|---|
| `frame` | frame | identity | the shape's frame in the node frame |
| one geometry **req** | below | — | its size and kind |
| `material` | material name (§7.1) | `settings.material` (§7.3), else none | what it is made of |
| `friction`, `restitution`, `contact` | as in a material | the material's | override for this shape. The whole field is replaced: a `friction` with only `dynamic` drops the material's other coefficients |
| `density` | ≥ 0, kg/m³ | the material's | override for this shape |
| `margin`, `mujoco`, `vsim` | as in a material | the material's | override for this shape; `mujoco` and `vsim` field by field |
| `group` | collision group (§9.1) | `default` | which shapes it collides with |

**Visual shape:** a `frame`, exactly one geometry, `color` (rgba in [0, 1]) and/or `texture` (an asset path).

**Geometries** (in the shape's frame):

| Geometry | Fields | Meaning |
|---|---|---|
| `box` | `size` | full extents x y z, centred |
| `sphere` | `radius` | centred |
| `cylinder` | `radius`, `length` | axis along z, centred |
| `capsule` | `radius`, `length` | axis along z, centred; `length` excludes the caps |
| `ellipsoid` | `radii` | semi-axes x y z |
| `mesh` | `path`, `convex` | an asset; units m. `convex`: `hull` (default, its convex hull), `decompose` (a convex decomposition), `exact` (as given, for simulators that support it; otherwise the converter reports it) |

**Mass.**

1. With `inertial`, the body has exactly that mass and inertia.
2. Without it, each collision shape contributes `density × volume` (its own `density`, else its material's) with
   the inertia of a uniform solid, and the body's mass is the sum; a shape with neither contributes nothing.
3. A body with collision shapes but no mass anywhere is refused.

**Deformable:**
<!-- wiki -->
What this is → [[Deformable bodies]]
<!-- /wiki -->

```json
"body": {"deformable": {"kind": "volume", "mesh": "meshes/pad.msh", "material": "silicone"}, "visual": […]}
```

| `kind` | Needs |
|---|---|
| `volume` | `mesh`: a tetrahedral mesh (Gmsh `.msh` or `.vtk`) |
| `shell` | `mesh`: a triangle surface mesh, `thickness` |
| `cable` | `length`, `radius`, `segments`; along the node's +x from its origin |

1. Its `material` **must** have `elastic` (§7).
2. Mass is density × volume.
3. Each port attaches to the mesh vertices within 1 mm of the port origin (at least the nearest one).

#### 6.3.1 Inertia scaling
<!-- wiki -->
What this is → [[Mass and inertia]]
<!-- /wiki -->

With `inertial` and `scale` both present, `inertial` describes the body at scale 1 and the rule applies. Let
`D = diag(sx, sy, sz)`, `m` the mass, `c` the COM, `I` the inertia about `c` in node axes, and `S = ½·tr(I)·𝟙 − I` its
second moment:

| `scaling` | mass | COM | second moment |
|---|---|---|---|
| `none` | `m` | `c` | `S` (write expressions instead) |
| `uniform-density` | `det(D)·m` | `D·c` | `det(D)·D·S·D` |
| `fixed-mass` | `m` | `D·c` | `D·S·D` |

and the scaled inertia is `I′ = tr(S′)·𝟙 − S′`. For uniform `s`: `uniform-density` gives mass ×s³ and inertia ×s⁵;
`fixed-mass` inertia ×s².

### 6.4 Drives **E**
<!-- wiki -->
What this is → [[Drives]]
<!-- /wiki -->

`drives` maps a drive name to an actuator; `main` is the one a joint uses unless it names another (§7.2).

| Field | Value | Default | Meaning |
|---|---|---|---|
| `control` **req** | `torque`, `position`, `velocity`, `pneumatic`, `muscle`, `adhesion` | — | control mode |
| `gear` | number | `1` | action → actuation: an action `u` gives `gear·u` N·m (revolute) or N (prismatic, tendon, site) |
| `effort` | ≥ 0 | unlimited | max \|force or torque\| |
| `velocity` | ≥ 0 | unlimited | max \|joint speed\| |
| `action_range` | `[lo, hi]` | unlimited | the action is clipped to it |
| `time_constant` | s | `0` | first-order lag τ from action to actuation |
| `gains` | `kp`, `kd`, `ki`, each ≥ 0 and optional | — | for `position` (target = action) and `velocity` (target = action) |
| `pneumatic` | `area` (**req**) m², `bias` [b0, b1, b2] | — | a cylinder whose pressure follows the action with lag τ; force = area·pressure |
| `muscle` | `range`, `force`, `scale`, `lmin`, `lmax`, `vmax`, `fpmax`, `fvmax` | — | MuJoCo's muscle model |
| `adhesion` | `force` (**req**), N | — | pulls the node's own collision shapes toward whatever they touch, scaled by the action |
| `transmission` | `"joint"` or `{"site", "direction"}`; `direction` defaults to the site's +z | `"joint"` | `joint`: acts on the joints and tendons that name this drive. `site`: a force (or thrust) at a site, along `direction` in the site frame |
| `axis`, `limit`, `dynamics` | as on a joint (§7.2); `axis` in the node frame | — | defaults for every joint this drive turns; missing `dynamics` fields are `0` |
| `zero_offset` **E** | number, radians | `0` | default physical zero-pose rotation for revolute/continuous joints this drive turns (§7.2); a joint may override it |

1. `gains` is allowed only with `position` and `velocity`.
2. The `pneumatic`, `muscle` and `adhesion` blocks are allowed only with their control mode, where they are required.
3. An `adhesion` or site-transmission drive acts on its own node and is named by no joint.

### 6.5 Anchors
<!-- wiki -->
What this is → [[Anchors]]
<!-- /wiki -->

A node type **may** declare a feature named `anchor` of type `anchor`. Its `values` map option names to `null` (the
node floats) or an anchor:

```json
{"frame": {"xyz": [0, 0, 0.1]},
 "joints": [{"type": "prismatic", "axis": [1, 0, 0], "driver": "self.slide", "limit": [-0.5, 0.5]}]}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `frame` | frame | identity | the node's anchor frame |
| `joints` **req** | list of joints (§7.2), `driver` `self`, `self.<drive>` or `none`; may be empty | — | from the **world frame** to `frame`, in order |

1. An empty `joints` list welds the node to the world. A node type without an `anchor` feature always floats.
2. An axis written on an anchor joint is in the world frame; one inherited from a drive is mapped from the node
   frame in the reference pose before offsets. Anchor hinges use the same `zero_offset` rules as edge hinges;
   their offsets compose in joint order about the same pivots as reported motion. The final anchor joint pivots
   at `frame.xyz`; preceding anchor joints pivot at the world origin. For a single hinge, the offset changes
   the node's orientation at the anchor position, without rotating that position about the world origin.
3. Any number of nodes **may** be anchored.
4. Where the world frame sits (the spawn pose) is not part of CDRF.
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Concepts/Space/Node types/index|Node types]]: in plain words
- [[Ports]] · [[Sites]] · [[Sensors]] · [[Concepts/Space/Node types/Body/index|Body]] · [[Drives]] · [[Anchors]] · [[Root]]
<!-- /wiki -->
