# CDRF 2.0 — Co-Design Robot Format

<!-- Generated from wiki/content/Reference by wiki/build_spec.py: edit those pages, not this file. -->

CDRF describes co-designed robots: a **space** of parts and the ways they may join, and **graphs**, robots drawn
from a space. It is simulator-neutral; converters turn a graph into a simulator's own robot file.

The structure of a file is defined by `src/cdrf/schema/cdrf.schema.json` (JSON Schema 2020-12). This specification
defines what the structure means and the rules the schema cannot express. Where they disagree, this specification is
wrong and should be fixed. The key words **must**, **must not** and **may** are normative.

Examples: `examples/walker.cdrf` (a planar walker), `examples/gripper.cdrf` (rails, tendons, couplings, a soft pad).

---

## 1. Terms

| Term | Meaning |
|---|---|
| **Space** | node, edge and hyperedge types, their features, materials, settings, collision rules, constraints, assets |
| **Graph** | one robot from a space: nodes, edges, hyperedges, and values for free features; it may name a root |
| **Node type** / **node** | a kind of rigid or deformable part / one part in a graph |
| **Edge type** / **edge** | a permitted join between two node types / one join in a graph, from a parent port to a child port |
| **Hyperedge type** / **hyperedge** | an element spanning several nodes or edges: coupling, tendon or linkage |
| **Feature** | a named, typed variable; fixed in the space or free (set by the graph) |
| **Tag** | an author-defined classification on a type, inherited unchanged by graph elements (§3.5) |
| **Port** | a named frame on a node type where an edge attaches |
| **Site** | a named frame on a node type for sensors, tendon routes, wraps and thrust |
| **Drive** | an actuator belonging to a node type |
| **Driver** | the drive that turns a joint: the parent's, the child's, or none (passive) |
| **Anchor** | how a node is held to the world; a feature of type `anchor` |
| **Converter** | a program that writes a graph as a simulator file |

---

## 2. Files

A `.cdrf` file is UTF-8 JSON (RFC 8259) whose top level has:

| Field | Value | Default | Meaning |
|---|---|---|---|
| `cdrf` **req** | `"4.0"` | — | format version |
| `meta` | `description`, `authors`, `license`, `url` | — | about the file; not part of the space hash |
| `space` | a space (§4–§9) | — | the parts and how they join |
| `graphs` | name → graph (§10) | `{}` | robots, each by a name unique in the file |

1. At least one of `space` and `graphs` **must** be present.
2. Every graph in a file names the same space, and a graph name is an identifier (below).
3. Unknown keys are refused everywhere except inside `config` (§4); user data goes in features (§3.3).
4. **Assets** (meshes, textures) are files referenced by path relative to the `.cdrf` that lists them, using `/`,
   never absolute and never containing a `..` segment. A space and its assets are shared as one directory.
5. **Units** are SI: m, kg, s, rad, N, N·m, Pa. Angles are radians.

**Frames** are objects:

| Field | Value | Default | Meaning |
|---|---|---|---|
| `xyz` | 3 numbers, m | `[0, 0, 0]` | origin |
| `rpy` | 3 numbers, rad | identity | fixed-axis X then Y then Z (URDF): `R = Rz(yaw)·Ry(pitch)·Rx(roll)` |
| `quat` | `[x, y, z, w]`, unit norm within 1e-6 | identity | rotation; instead of `rpy` |

A frame given *in* frame F maps coordinates in the new frame to coordinates in F.

**Identifiers:**

| What | Form |
|---|---|
| node, edge, hyperedge ids; port and site ids | `[A-Za-z0-9_-]+` per segment, unique by full path within their kind |
| type and material names | `[A-Za-z0-9_\-/]+` per segment, unique by full path within their kind; referenced from imports as `alias.Name` |
| features, parameters, drives, roles, groups, import aliases | `[A-Za-z_][A-Za-z0-9_]*`; full paths join segments with dots |
| type tags | `[A-Za-z_][A-Za-z0-9_]*`, case-sensitive; selectors qualify imports as `#alias.tag` |

### 2.1 Namespaces

Every named declaration collection supports namespaces: parameters, types, materials, imports, graphs,
features, ports, sites, drives, roles, collision groups, and graph nodes, edges and hyperedges.
A namespace is an array containing exactly one map of named entries:

```json
"parameters": {
  "dimensions": [{
    "length": {"type": "real", "value": 0.2},
    "width": {"type": "real", "value": 0.1}
  }]
}
```

1. The array must contain exactly one nonempty map. Entries may themselves be namespaces; each namespace
   must ultimately contain a declaration. Empty collections (`{}`) remain valid where their field permits them,
   as do empty declaration objects permitted by their declaration schema.
2. Every reference uses the full dot path, such as `dimensions.length`. There is no implicit relative lookup.
   Duplicate short names in different namespaces are allowed.
3. Dots are path separators, never literal characters in a segment. A dotted map key is a full-path shorthand;
   writers may normalize it to nested namespace arrays. There is no escaping for literal dots.
4. A namespace and a declaration cannot occupy the same path. Duplicate full paths are invalid. An import
   namespace cannot collide with a local declaration or local namespace.
5. Namespaces organize named collections only. Fixed fields such as `xyz`, `body` and `joints` retain their
   structure, and ordinary arrays retain their existing meaning. Asset paths retain their file-path syntax.
6. Type-selection `group` parameters (§5) select types by patterns; they are distinct from namespaces.

---

## 3. Values

### 3.1 Expressions

A field marked **E** holds either a literal or an expression string. A string containing `${…}` is an
expression:

- exactly one `${…}` and nothing else yields the expression's value (number, bool or string);
- `${…}` inside a longer string is replaced by the value's text, yielding a string (e.g. a mesh path). A number
  is written as ECMAScript writes it (`3`, not `3.0`); a bool as `true` or `false`.

CDRF 4.0 uses Starlark for every expression, including bare `where` and constraint expressions.
The executable profile is `cdrf-starlark-1/starlark-pyo3-2026.1.3`: standard Starlark with
floating-point numbers and the `struct` extension, plus the CDRF library below. There is no legacy evaluator.
A 3.0 document must be migrated manually and is rejected by a 4.0 reader.

Use `True`/`False`, `and`/`or`/`not`, and `a if condition else b`. Exponentiation is `pow(a, b)`;
`**`, `&&`, `||`, `!` and `?:` are not supported. Strings, lists, dictionaries, indexing,
comprehensions, and ordinary Starlark truthiness follow the runtime profile. Undefined names fail
compilation even in an untaken branch; runtime operations in untaken branches are skipped.
Integers remain integers and `/` performs floating-point division. Physical numeric fields reject
bools. Division by zero, math domain errors, nonfinite numeric results, and type errors are failures.

Inline fields contain one expression. Reusable functions and statement bodies live in separate
hash-pinned `.star` modules (§4.4). Modules may define functions, construct local lists/dictionaries,
and load declared modules. Implementations must never execute source as Python or other host code.

The expression scope includes `pi`, standard Starlark built-ins (`len`, `all`, `any`, `min`, `max`,
`sorted`, and others), and numerical helpers `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `atan2`,
`sqrt`, `floor`, `ceil`, `exp`, `log`, `pow`, `clamp`, `sum`. `distinct`, `average`, `result` and
`violation` are provided by the CDRF library. Modules may use `load("cdrf", "sum", "violation", ...)`.
`clamp(x, lo, hi)` requires `lo <= hi`. `sum([])` is zero; `all([])` is true and `any([])` false.
`min` and `max` require nonempty inputs; supply a fallback with an explicit condition. `average`
accepts `default=...` for an empty input. Missing feature/field reads require an explicit fallback.

Only explicit host capabilities are available: no Python/native imports, arbitrary filesystem/network
access, clocks, or randomness. Authors are trusted. Application-controlled cancellation, wall-time,
checkpoint, stack, source-size and module-count limits guard accidental runaways. Cooperative
cancellation cannot guarantee a hard memory bound or interrupt every native allocation.
Function recursion is allowed within those limits. Module-import cycles and lazy graph-data
dependency cycles are rejected independently.

### 3.2 Scope

A bare `name` resolves, in order, to the element's own feature, then a space parameter (§5). A feature with the same
name as a parameter is refused, so the order never matters. Dotted names read another element's features:

| Where | Reads |
|---|---|
| node type (ports, sites, body, drives) | own features; parameters |
| edge type (`mate`, joints, `compliance`, `where`) | own features; `parent.<f>`, `child.<f>`; parameters |
| hyperedge type | own features; `<role>.<f>` for each member role; parameters |
| material | parameters |
| constraint | parameters; with `node_type`, as inside that node type |
| imported parameters | `alias.name` |

1. An expression in an edge type whose `parent` or `child` is a pattern **must** read only features that **every**
   matched type defines; otherwise the space is invalid (checked when the space is loaded, not when a graph is
   built). The same holds for hyperedge roles.
2. Every graph-evaluated expression may read `graph`, local module aliases and `measurements` (§9.2).
   Geometry may depend on graph selection without resolving unrelated geometry. Explicit scalar declaration
   reads are lazy and cached per graph; dependency cycles fail with their chain. Graph-dependent formulas
   are deferred from default-value Space checks to candidate evaluation.
3. `graph`, `measurements`, module aliases, `__cdrf_context__`, and implementation names beginning `_cdrf_` are reserved.
   Imported declarations keep the graph query and module scope of their declaring Space.

### 3.3 Features

A feature is declared in an element's `features` object (in `parameters` for the space):

| Field | Value | Default | Meaning |
|---|---|---|---|
| `type` **req** | `real`, `integer`, `bool`, `enum`, `string`, `anchor` (and `group`, `node_type`, `graph`, parameters only, §5) | — | the feature's type |
| `value` | in the domain | — | **fixed**: the value everywhere; a graph **must not** set it |
| `default` | in the domain | — | **free**: the value when the graph sets none |
| `min`, `max` | numbers; `real` and `integer` only | unbounded | inclusive bounds |
| `values` | `real`/`integer`: allowed numbers; `enum`: allowed strings; `anchor`: name → anchor (§6.5) | — | explicit domain; required for `enum` and `anchor`, optional for numeric types, forbidden otherwise |
| `shared` | bool; free only | `false` | one value per type for the whole graph (in `graph.shared`) instead of one per node |
| `unit`, `description` | text | — | documentation |

1. Exactly one of `value` and `default` **must** be present, and it **must** lie in the domain.
2. Feature values are literals, never expressions.
3. A feature that no expression and no spec field reads is a **user feature**: CDRF gives it no meaning, validates
   its domain, and converters pass it through (§11.4).
4. A feature named `sim.name` (simulator namespace, e.g. `mujoco.solref`, `vsim.rest_offset`) is meant for that
   simulator's converter; other converters ignore it.
5. **Spec features.** One feature name has meaning to CDRF itself: `anchor` (§6.5), which **must** have type `anchor`.
6. A `real` or `integer` feature may declare `values` instead of bounds. `values` **must not** coexist with either
   `min` or `max`. The list **must** be nonempty, contain unique numbers of the declared type, and include the
   fixed `value` or free `default`. A single choice is allowed. Membership and uniqueness use exact numeric
   equality: `1` and `1.0` are equal; no rounding tolerance applies. A graph value outside the list is invalid.

```json
"length": {"type": "real", "values": [0.02, 0.05, 0.08], "default": 0.05, "unit": "m"},
"count": {"type": "integer", "values": [2, 4, 8], "default": 4}
```

Namespaced expression names use full dot paths, including `parent.dimensions.length` for a parent feature.
A Space is invalid if a parameter, local feature or role-qualified feature would give the same expression name
two meanings. Namespace names are otherwise unrestricted.

### 3.4 Patterns

Wherever a field selects types (edge type ends, hyperedge members, groups, collision exclusions):

| Form | Matches |
|---|---|
| `"Name"`, `"alias.Name"` | that type |
| `"@group"`, `"@alias.group"` | every pattern in that group, recursively; a group cycle is refused |
| `"#tag"`, `"#alias.tag"` | types carrying a tag in this Space, or the named imported Space (§3.5) |
| `"re:<regex>"` | every type whose whole name matches `<regex>` |
| `[p, …]` | the union |

1. `<regex>` uses only syntax shared by Python `re` and ECMAScript: literals, `.`, classes `[…]`, `\d \w \s`,
   anchors, `* + ? {m,n}`, alternation and non-capturing groups.
2. Regexes match names in the current space; an imported type is matched as `alias.Name`.
3. A pattern that matches nothing is refused.
4. Port fields take a port id or `re:<regex>` over port ids.

### 3.5 Type tags

Node, edge and hyperedge types may declare `tags`, a list of author-defined, case-sensitive names matching
`[A-Za-z_][A-Za-z0-9_]*`. Names have no reserved meaning and need no central declaration. A type may carry
several tags; duplicates are invalid. Tags belong to types only: graph elements inherit them and cannot add,
remove or override them.

```json
"node_types": {"Motor": {"tags": ["motor", "sensor"]}, "Tip": {"tags": ["fingertip"]}},
"parameters": {"actuators": {"type": "group", "value": ["#motor", "#vendor.motor"]}}
```

1. `#motor` matches local types with that tag, including types in local namespaces, but not imported types.
   `#vendor.motor` matches types declared by the `vendor` import; nested imports use their full alias path.
   A group in an imported Space resolves its tag selectors in that Space's scope.
2. Matching is restricted to the type kind expected at the use site. `#motor` as a node selector never selects
   an edge or hyperedge. It does not select ports, materials, parameters, drives or graph-element ids.
3. `@motor` remains a group reference, independent of `#motor`. Groups can combine tags from several Spaces.
   Selector lists retain union semantics: matching several selectors does not count an element several times.
   A selector matching no declared type is invalid, even if a node-count bound is zero. A valid selector may
   match no instances in a particular graph. No intersection, negation or tag-regex syntax is introduced.
4. Tags are unordered membership. Omitting `tags` and writing `[]` are equivalent. Membership changes the
   Space hash; ordering does not (§12). Tags neither create physical capabilities nor imply a counting weight.
5. Derived Space edits follow §4.3: `set.tags` replaces the complete list, `tags: null` removes it, and later
   overrides select the current effective tags. Imported declarations retain their existing ownership rules.
6. Resolved graph elements expose immutable tag sets qualified from the consuming root Space, for example
   `motor` or `vendor.motor`, without `#`. Converter sidecars preserve these tags by original element kind/id
   (§11.4), including nodes merged into a simulator link. Tags do not alter simulator physics.

---

## 4. Space

```json
"space": {"name": "…", "config": {…}, "imports": {…}, "parameters": {…}, "materials": {…},
          "settings": {…}, "node_types": {…}, "edge_types": {…}, "hyperedge_types": {…}, "collision": {…},
          "constraints": […], "assets": {…}}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `name` **req** | string without spaces | — | label for this space (below) |
| `default_root` | node type reference | none | default eligible root type; selects a unique existing node when `graph.root` is omitted (§10) |
| `config` | any JSON object | — | setup metadata; does not replace the stored space |
| `extends` | Space reference (§4.3) | none | pinned source Space to derive from |
| `overrides` | ordered override list (§4.3) | `[]` | edits to inherited declarations; requires `extends` |
| `imports` | alias → import (§4.1) | `{}` | other spaces used here |
| `parameters` | name → feature (§5) | `{}` | space-wide features |
| `materials` | name → material (§7.1) | `{}` | what shapes are made of |
| `settings` | settings (§7.3) | none | space-wide simulator settings |
| `node_types` | name → node type (§6) | `{}` | the kinds of part |
| `edge_types` | name → edge type (§7.2) | `{}` | the permitted joins |
| `hyperedge_types` | name → hyperedge type (§8) | `{}` | couplings, tendons, linkages |
| `collision` | groups and exclusions (§9.1) | — | which parts collide |
| `constraints` | list (§9.2) | `[]` | rules every graph keeps |
| `assets` | path → hash (§4.2) | `{}` | mesh and other non-module assets |
| `modules` | alias → `{path, hash}` (§4.4) | `{}` | pinned Starlark modules |
| `measurements` | name → `module.function` (§4.4) | `{}` | reusable graph functions |

1. Every space is identified by its name together with its hash (§12). Names have no reserved application meaning.
2. `config` records setup metadata and does not replace the stored space.

### 4.1 Imports

```json
"imports": {"acme": {"name": "acme/fingers", "hash": "sha256:…", "path": "../fingers.cdrf"}}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `name` **req** | string | — | the imported space's name |
| `hash` **req** | `sha256:…` | — | the imported space's hash (§12) |
| `path` | relative path | — | where to find it, relative to this file |

1. Each import makes another space's node types, edge types, hyperedge types, materials, groups and parameters
   available as `acme.Name`, `@acme.group`, `acme.param`.
2. The imported space **must** hash to `hash`. A reader **may** also find it by name and hash.
3. Imported types keep their own scope: their expressions read their own space's parameters.
4. Imported constraints apply. A graph sets an imported parameter as `"acme.param"`.
5. Import cycles are refused.

### 4.2 Assets

```json
"assets": {"meshes/knee.obj": "sha256:3b7e…"}
```

Every file the space references **must** be listed, with the lower-case hex SHA-256 of its bytes. A missing file or a
wrong hash is refused.

### 4.3 Derived Spaces

A Space may inherit another Space by name and hash, with an optional source path:

```json
"space": {
  "name": "example/restricted",
  "extends": {"name": "example/catalogue", "hash": "sha256:…", "path": "catalogue.cdrf"},
  "overrides": [
    {"target": "node_types", "select": "@parts", "set": {"features": {"radius": {"max": 0.1}}}},
    {"target": "node_types", "select": "Arm", "set": {"features": {"radius": {"max": 0.2}}}},
    {"target": "edge_types", "select": "wheel_mount", "remove": true},
    {"target": "node_types", "select": "Wheel", "remove": true}
  ]
}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `target` **req** | `space`, `parameters`, `node_types`, `edge_types`, `hyperedge_types`, `materials`, `imports` | — | collection edited, or Space-wide fields |
| `select` | pattern (§3.4) | — | required except for `space`; names existing declarations |
| `set` | field → replacement or nested field edits | — | field edits; mutually exclusive with `remove` |
| `remove` | `true` | — | remove selected declarations; forbidden for `space` |

1. The source must match both name and hash. Source and derivation cycles are invalid.
2. Inherit the source Space only. Named graphs are not inherited; graph-reference parameters must target graphs
   explicitly supplied in the new document.
3. Local Space declarations follow their ordinary schemas and merge into inherited fields; use `set` for partial field edits.
   Overrides then apply in list order. Later edits win.
   Unspecified object fields remain inherited. Every list-valued edit replaces the complete list.
4. In a `set` object, `null` removes the named field. All final required fields and domains must still be valid.
   Declarations may be added or removed, and domains narrowed or widened; derivation need not produce a subset.
5. Type selections use CDRF patterns and type-selection groups. Other collections accept exact names, regexes or
   lists of those selectors. Empty selections are errors.
6. Overrides edit declarations owned by the Space. To change an imported declaration, derive its owning Space
   and replace the import reference. Aliases do not grant modification rights over imported declarations.
7. A removed declaration does not exist. Dangling explicit references and patterns matching nothing remain errors;
   readers must not prune dependents. Update or remove dependent declarations explicitly.
8. Overrides apply to existing declarations during derivation, not to components an application might generate later.
9. Readers materialize the effective Space before hashing, validation and graph resolution. Writers emit the
   materialized Space; its identity is the same as a directly declared Space with the same effective content.
   Source import paths and assets retain their source-relative meaning; saving copies inherited assets beside the output.

---

### 4.4 Starlark modules and measurements

```json
"modules": {"rules": {"path": "formulas/rules.star", "hash": "sha256:…"}},
"measurements": {"total_cost": "rules.total_cost"}
```

Both `path` and `hash` are required. Paths are relative asset paths with no parent traversal;
source files use `.star`. Hashes are SHA-256 of the exact UTF-8 bytes, including whitespace and
line endings. A missing module, invalid UTF-8, hash mismatch, syntax error, undeclared load or
import cycle fails loading. Source changes require a new pin. Module aliases and measurement
names are simple Starlark identifiers; `cdrf` is reserved for the bundled standard library.

`load("rules", "function")` uses a logical declared alias, never a filesystem or Python import.
Every transitive dependency must be declared in the same owning Space's `modules` map. Modules
initialize independently of graphs. Their public top-level function and assignment declarations
are available through `rules.function` in expressions. Loaded imports can be re-exported by an
explicit assignment. Module names belong to their declaring Space, including imported Spaces.

Measurements name exported functions, with `graph` as the explicit first argument and any
additional arguments afterward. Functions compose by ordinary Starlark calls and declared loads.
For example, `measurements.total_cost(graph) <= budget` calls the same function exposed through
the Python measurement query API. Measurement output must cross the JSON-compatible value boundary.
The Python query caches identical named queries within an evaluation; graph declaration reads are
cached independently. Module assets are copied on save and retain source ownership through derivation,
like mesh assets. They need no duplicate entry in `assets`.

## 5. Parameters

Space-wide features (§3.3). A free parameter takes one value per graph, set in `graph.parameters`. A parameter of type
`group` is always fixed and its `value` is a list of patterns, referenced as `@name`:

```json
"parameters": {"scale": {"type": "real", "min": 0.5, "max": 2, "default": 1},
               "limb": {"type": "group", "value": ["Knee", "re:^Cap/.*"]}}
```

A `node_type` parameter is a fixed node-type reference. Its `value` is the full name of an existing node type,
including any import or namespace path. A `graph` parameter is a fixed reference to an existing named graph in
the same containing CDRF document. References neither instantiate graphs nor change node types.

```json
"selected_part": {"type": "node_type", "value": "Part"},
"selected_assembly": {"type": "graph", "value": "assemblies.example"}
```

Groups and references are not expression values, and a graph cannot override them. A reference requires `value`;
`default` and free reference domains are invalid. The removed `tree` datatype is invalid.
Graph references contribute the target name to the Space hash, not the graph contents. Graphs may therefore
refer to their containing Space's hash without recursive hashing. Imported graph-reference parameters keep
referencing graphs in their source document.

---

## 6. Node types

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

`ports` maps a port id to a frame. Each port carries at most one edge in a graph.

### 6.2 Sites **E**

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

---

## 7. Materials and edge types

### 7.1 Materials **E**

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

---

## 8. Hyperedge types

A hyperedge spans several nodes or edges, each bound to a **role**:

```json
"members": {"a": {"edge": "proximal_middle"}, "tip": {"node": "Distal"}}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `kind` **req** | `coupling`, `fixed_tendon`, `spatial_tendon`, `slider_crank` | — | below |
| `members` **req** | role → `{"node": pattern}` or `{"edge": pattern}` | — | `node` patterns select node types; `edge` patterns select edge type names |
| `features` | name → feature (§3.3) | `{}` | the hyperedge type's own features |
| `tags` | list of tag names (§3.5) | `[]` | author-defined type classifications, inherited by every hyperedge |
| `description` | text | — | documentation |

1. Fields are **E** and read `<role>.<f>` (§3.2).
2. Sites are named `role.site`; joints `{"member": role, "index": k}`, `index` default `0`.

| `kind` | Fields (**bold** required) | Means |
|---|---|---|
| `coupling` | **`joints`** (two), **`ratio`**, `offset` (default `0`) | `q_b = ratio·q_a + offset`, `a` the first joint (the leader) and `b` the second (the follower), held as closely as the simulator allows. A gear train or mimic joint |
| `fixed_tendon` | **`joints`**, each with **`coef`**; `rest_length`, `stiffness`, `damping`, `limit`; `drive` | a length `L = Σ coefₖ·qₖ` with a spring about `rest_length`, limits on `L`, and optionally an actuator on `L` |
| `spatial_tendon` | **`route`** (two or more steps); `rest_length`, `stiffness`, `damping`, `limit`; `drive` | a cord through `{"site": …}` points in order, wrapping around `{"wrap": …}` sites (§6.2); `L` its length |
| `slider_crank` | **`crank`**, **`slider`** (sites), **`rod_length`**, **`drive`** | a rod of fixed length from the crank site to a pin on the slider site's z axis; the drive acts on the pin's travel `x` |

1. A hyperedge's `drive` is a drive (§6.4) acting on `L` (tendons) or `x` (slider-cranks).
2. A coupling has no drive: the joints it couples keep their own.
3. A coupling's `ratio` is not 0, and its two joints differ. In a graph, a joint follows at most one other, and
   couplings form no loop, even where they agree. Chains are fine: a follower may lead other joints.
4. Positive force on a tendon lengthens it. A spatial tendon is a cord, so its spring and drive only pull: the spring
   acts only while `L` is over `rest_length`, and the drive's force is never positive. Pulling with a `torque` drive
   takes a negative `gear·u`. A fixed tendon's spring and drive act both ways.
5. A spatial tendon whose `stiffness` isn't 0 needs a `rest_length`. A fixed tendon's `rest_length` is 0 when unset.
6. In a `route`, each wrap has a site just before it and one just after.
7. A slider-crank's pin is a point, not a body. Of the two points on the slider site's z axis that are `rod_length`
   from the crank site, it is the one with the lower z. `x` is its z in the slider site's frame, and positive force
   pushes it along +z. The rod only passes on the drive's force: it doesn't constrain the bodies. Where the rod can't
   reach the axis, the pin's position is up to the simulator.
8. A slider-crank's `rod_length` is more than 0.

---

## 9. Collision and constraints

### 9.1 Collision

```json
"collision": {"groups": {"palm": {"collides_with": ["world"]}, "finger": {"collides_with": ["world", "finger"]}},
              "exclude": [["Palm", "@phalanx"]]}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `groups` | name → `{"collides_with": [group, …]}` | `{}` | collision groups; the list holds this space's groups, `default` or `world` |
| `exclude` | list of `[pattern, pattern]` | `[]` | pairs of node-type patterns whose nodes never collide |

1. Every collision shape is in one group: the one it names, else `default`, which collides with everything.
2. Two shapes collide when either's group lists the other's (collision is symmetric); `world` means everything
   outside this graph.
3. The two nodes of an edge never collide unless its type says `collide: true`.
4. A converter **may** report a rule its simulator cannot express exactly.

### 9.2 Constraints

```json
"constraints": [{"expr": "scale > 0.6", "description": "…"}, {"node_type": "Knee", "expr": "length >= 2 * radius"}]
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `expr` **req** | Starlark expression returning bool or structured result | — | must hold |
| `node_type` | node type name | — | checked on every node of that type; absent, once per graph |
| `description` | text | — | documentation |

A graph that breaks a constraint is invalid. Results must be actual bools or the structured
result below; numbers and strings are not accepted through truthiness. `description` supplies
the diagnostic for a false boolean result. Every imported Space's constraints also apply.

```json
"constraints": [
  {"expr": "len(graph.nodes('#motor')) <= 4", "description": "Motor count budget"},
  {"expr": "sum([n.feature('cost') for n in graph.nodes()]) <= budget"},
  {"expr": "graph.is_tree() and graph.depth() <= 4"}
]
```

Starlark string literals may use single quotes inside JSON expressions. There are no special
`node_count` or `tree_depth` declaration forms in CDRF 4.0. Costs, weights, mechanical analysis and
other domain-specific calculations are author-defined features/functions, without built-in policy.

#### Graph queries

| API | Meaning |
| --- | --- |
| `graph.nodes(pattern=None)`, `edges`, `hyperedges` | element selections, using §3.4 selectors |
| `graph.drives(pattern=None)`, `joints` | declared drives and instantiated joints; pattern selects owning nodes; an edge joint matches either endpoint |
| `neighbors(node)`, `degree(node)` | unique adjacent nodes; incident edge-end count, with a self-edge contributing two |
| `components()`, `is_connected()`, `is_acyclic()`, `is_tree()`, `cycle_count()` | attachment topology; cycle count is `edges - nodes + components` |
| `root()`, `parent(node)`, `children(node)`, `ancestors(node)`, `descendants(node, pattern=None)` | rooted relationships |
| `subtree(node, pattern=None)`, `leaves(pattern=None)`, `depth(node=None)` | subtree including its start, rooted terminals, node depth or greatest graph depth |
| `path_nodes(a, b)`, `path_edges(a, b)`, `distance(a, b)` | unique tree path, its edges and its edge count |

Methods in the last four rows are on `graph`. Node arguments accept an element or node ID.
Collections are unique and deterministic in declaration/traversal order. A selector that matches
no declared type is an error; a valid type may have no graph instances. Element selections reuse
type/group/tag ownership and import rules. An omitted selector selects all elements of that kind.

Elements expose `id`, `kind`, qualified `type`, qualified `tags`, `feature(name, default=...)`,
`has_feature(name)`, and `field(path, default=...)`. The latter lazily evaluates a declared scalar
field, such as a drive's `effort`; it does not infer a mass or a world-space pose. Paths traverse
object fields and numeric list indices separated by dots. Missing reads fail unless an explicit
default is supplied. Features remain literal declarations (§3.3).

Edges expose stored `parent` and `child` elements. Joints and drives expose their owning element;
joints expose a `driver` drive or `None`. Joint queries include selected anchor joints and passive
joints. Drives are declarations on installed nodes, independent of how many joints use them.
Hyperedges expose `members()` as a role-to-element dictionary. Element references in diagnostics
contain both kind and ID, avoiding node/edge ID collisions.

General topology tests work on empty, disconnected and cyclic attachment multigraphs. The empty
graph is acyclic and disconnected, and is not a tree. Rooted relationships, depth, leaves and
unique paths require a nonempty connected acyclic attachment graph. They orient away from the
selected root regardless of stored edge direction, with the normal selected/default/anchored/first-node
root fallback. Ancestors and descendants exclude the starting node; node paths include both endpoints.
Hyperedges do not add branches, attachment connections, distance, or cycles. Spatial path lengths
and built-in force analysis are outside this API; sum declared features along paths instead.

#### Structured results

In a declared `.star` module:

```python
load("cdrf", "result", "violation")

def finger_budget(graph, maximum):
    failures = []
    for finger in graph.nodes("#finger"):
        actual = len(graph.subtree(finger, "#motor"))
        if actual > maximum:
            failures.append(violation(
                message="Finger motor budget exceeded",
                elements=[finger],
                values={"actual": actual, "maximum": maximum},
            ))
    return result(violations=failures)
```

A result contains `cdrf_result: true` and a `violations` list. Each violation contains a string
`message`, a list of `{kind, id}` element references, and a JSON object `values`. Unknown element
references and malformed result objects fail validation. An empty violation list succeeds.
Syntax/asset/resource/dependency errors are failures of evaluation, distinct from false constraints.
Python `Problem.details` retains constraint, graph, offending references and measured values;
error details instead identify the failure kind. Error text retains Starlark source locations.

---

## 10. Graph

```json
"graphs": {"<name>": {"space": {"name": "…", "hash": "sha256:…", "path": "…"}, "parameters": {…}, "shared": {…},
                      "nodes": {…}, "edges": {…}, "hyperedges": {…}}}
```

| Field | Value | Default | Meaning |
|---|---|---|---|
| `space.name` **req** | string | — | identifies the space, with `hash` |
| `space.hash` **req** | `sha256:…` (§12) | — | the space's hash |
| `space.path` | relative path | — | optionally locates it |
| `root` | node id | unique node of `space.default_root`, if declared | the node the robot is built out from; its type **must** have `root: true` |
| `parameters` | name → value | each `default` | free parameter values |
| `shared` | `{type: {feature: value}}` | each `default` | values of `shared` features of node, edge or hyperedge types |
| `nodes` | id → node | `{}` | below |
| `edges` | id → edge | `{}` | below |
| `hyperedges` | id → hyperedge | `{}` | below |

If the file also has a `space`, that is the one, and every graph's name and hash **must** match it.

An explicit `root` takes precedence. Otherwise, when the space declares `default_root`, exactly one existing
node must have that type; zero or multiple matches require an explicit `root`. No node is created. The default
type must exist and have `root: true`. Without a default, layout uses the first anchored node, else the first node.

**Node:**

| Field | Value | Default | Meaning |
|---|---|---|---|
| `type` **req** | node type name | — | the kind of part |
| `features` | name → value | each `default` | free feature values |
| `merge_rigid` | boolean | `settings.merge_rigid_default`, else `true` | allow this node to merge into its layout parent's output body across a rigid edge (§11.2) |

**Edge:**

| Field | Value | Default | Meaning |
|---|---|---|---|
| `type` **req** | edge type name | — | the permission it uses |
| `parent`, `child` **req** | node ids | — | the two nodes joined |
| `parent_port`, `child_port` **req** | port ids | — | where on them |
| `features` | name → value | each `default` | free feature values |
| `initial` | one entry per joint; `null` keeps the type's | the type's | start positions |

**Hyperedge:**

| Field | Value | Default | Meaning |
|---|---|---|---|
| `type` **req** | hyperedge type name | — | what it is one of |
| `members` **req** | role → node or edge id | — | who plays each role; every role of the type |
| `features` | name → value | each `default` | free feature values |

A feature value is resolved, in order, from the element in the graph (or `graph.shared` for a shared feature), then
the declaration's `default`; a fixed feature always has its `value`.

### 10.1 Validity

A graph is valid when all of these hold; a reader **must** report every failure, not only the first. It
**may** stop early at a file that breaks the schema or a space that is invalid, since the rest can't be judged:

1. its space is found and its hash matches;
2. every type it names exists;
3. every value is in its domain, no fixed feature is set, `nodes.*.features` sets no shared feature, and every
   constraint holds;
4. every edge: its nodes exist, its ports exist on them, and its type's `parent`, `child`, both port patterns and
   `where` match, and `initial`, if given, has one entry per joint;
5. no port carries more than one edge;
6. every hyperedge: its members exist and match their roles, and every site, joint index and drive it names exists, and
   couplings, tendons and slider-cranks follow §8's rules;
7. every expression evaluates to the kind of value its field needs;
8. every drive a joint names exists on its driver;
9. its `root`, if given, names a node whose type has `root: true`.

A space is valid when graph-independent expressions type-check at defaults (§3.2), every declaration
pattern matches something, referenced materials/assets/groups/drives exist, module pins and source validate,
and imports resolve. Graph-dependent expressions and selectors are checked against complete candidates.

Branches, cycles and disconnected graphs are valid. A converter **may** refuse what its simulator cannot build (§11).

---

## 11. Converters

A converter writes one graph as one simulator file (`vsim`, `mjcf`, `urdf`, …) plus, when needed, a sidecar.

### 11.1 Names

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

Anchor joints become joints between the world and the base (or between the world and each other anchored node, where
the simulator allows several). A floating base becomes a free body.

### 11.4 What the target cannot hold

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

---

## 12. Space hash

`sha256:` + the lower-case hex SHA-256 of the space's **canonical form**, serialised by RFC 8785 (JSON
Canonicalization Scheme). Derived Spaces are materialized first. Namespace declarations use full dot paths in the canonical form, so
nested namespace arrays and full-path keys have the same identity. Graph references hash their target names,
not graph contents. The canonical form is the effective `space` object with:

- every `description` removed, every import's and module's `path` (it locates a space; the hash identifies it), and every
  `root: false`, literal `zero_offset: 0` on drives and on passive joints;
- every other default in §13 written out explicitly (`dynamics` only on drives and on joints with driver `none`: a driven
  joint's missing fields come from its drive, so filling them would change what it means);
- every frame's rotation written as `rpy` if it was given as `rpy`, else `quat` (no conversion).
- each type's `tags` sorted by name; an empty list removed, so omitted and empty tags have the same identity.

Only §13's defaults are written out. A default given elsewhere says what leaving the field out means, but writing it
out gives another hash: `shared: false`, `scale: [1, 1, 1]` or an empty `features` each change it.

The canonical form includes `expression_profile: "cdrf-starlark-1/starlark-pyo3-2026.1.3"`.
Assets enter through their hashes in `assets`, imports through theirs, and modules through every
declared content pin (including transitive dependencies). Module paths locate source without changing identity.
The profile identifies both the runtime and bundled CDRF standard library. CDRF 4.0 hashes differ from 3.0. `meta` is outside the space and never
hashed. Two spaces with the same canonical form are the same space.

---

## 13. Defaults

| Field | Default |
|---|---|
| `mate`, any frame (port, site, shape, anchor) | identity |
| `joints` | `[]` (rigid) |
| `collide` | `false` |
| node type `root` | `false` (removed, not written out) |
| type `tags` | `[]` (removed, not written out); nonempty lists are sorted in canonical form |
| `zero_offset` on a drive or passive hinge | `0` (removed, not written out); a driven joint inherits when absent, so an explicit joint `0` remains significant |
| `scaling` | `none` |
| mesh `convex` | `hull` |
| drive `gear` | `1` |
| drive `time_constant` | `0` |
| drive `transmission` | `joint` |
| `dynamics` fields | `0` |
| sensor `noise` | `0` |
| coupling `offset` | `0` |
| hyperedge joint `index` | `0` |
| collision shape `group` | `default` |
| drive named by `parent` / `child` / `self` | `main` |

---

## 15. Importers

An importer reads a simulator's robot file once and writes a document whose graph is that robot and whose space
holds only what the file shows. A person then edits the space; nothing reads a simulator file at runtime.

1. Every body (MJCF) or link (URDF) is one node type and one node, named after it; the root body or link is the graph's root. Every other
   body is one edge type and one edge, from its parent to it, through a port on the parent named after the child
   (`c_<child>`, MJCF) or the joint (`j_<joint>`, URDF).
2. A node's frame is its body's or link's frame. Its `in` port sits where its joints act, with no rotation, so the
   child's pose and joint axes are the file's.
3. Joints keep their order. The root's joints are its `anchor` (its default value, `source`); a free root has
   none, so it floats.
4. Every number is the one the file means after its own defaults: the MJCF importer compiles the file with MuJoCo and
   reads the compiled model, plus each geom's density from the file.
5. The importer reports what CDRF doesn't hold, and refuses what it can't build. Written back out by the same
   simulator's converter (MJCF with `keep_bodies`), an imported robot **must** move as the original.

### 15.1 MJCF

1. A geom that collides or has mass is a collision shape with its density (a stated `mass` becomes one); others are
   visual. Spheres, capsules, cylinders, boxes and ellipsoids are read; any other geom is refused.
2. When a body's shape densities don't give its compiled mass (an `<inertial>`, or a compiler rule), it states the
   compiled inertial instead.
3. Contact numbers become materials, one per distinct set (`friction`, `margin`, `mujoco.condim`, `solimp`, `solref`,
   `priority`); the commonest is `settings.material`. Unless every geom has `contype` and `conaffinity` 1, each
   distinct pair becomes a collision group that lists the groups MuJoCo lets it touch, and `world` when bit 0 is in
   either.
4. Actuators on joints become drives on the child's node type, named after the joint: `motor` a `torque` drive
   (`gear`), `position` and `velocity` servos with their gains. `ctrlrange` is `action_range`; `forcerange`, else the
   joint's `actuatorfrcrange`, is `effort`.
5. Joint limit settings that aren't MuJoCo's defaults become the joint's `mujoco`; the integrator becomes
   `settings.mujoco.integrator`. Touch sensors become site sensors; other sites are kept as sites.
6. Reported: a joint's `ref`, other sensors, tendons, equality constraints, keyframes and scene settings (timestep,
   solver, gravity, fluid). Refused: several bodies on the world, a free joint below the root, joints of one body at
   different points.

### 15.2 URDF

1. Collision and visual geometries keep their kind; a mesh is listed in `assets` by its path relative to the file. A
   `package://` or URL mesh is refused.
2. A link's `<inertial>` is its body's inertial; a link with collision shapes and none is massless.
3. A joint with a `<transmission>` is driven: a `torque` drive with its `mechanicalReduction` as `gear` and its limit's
   `effort` and `velocity`. Without one it is passive, and those limits are reported.
4. A `<mimic>` is a coupling: the mimicked joint leads, `multiplier` is `ratio`, `offset` is `offset`.
5. Gazebo's per-link `mu1` becomes the link's friction, and `kp` and `kd` its contact.
6. A `world` root link's joint is the anchor. A floating or planar joint is refused.
