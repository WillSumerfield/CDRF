---
title: "§4–5 Space and parameters"
tags: [leaf]
---
<!-- wiki -->
## Summary
The space object, imports of other spaces, the asset list, and space-wide parameters.
Plain-words versions: [[Concepts/Space/index|Space]], [[Imports]], [[Assets]], [[Parameters]].
<!-- /wiki -->
## 4. Space
<!-- wiki -->
What this is → [[Concepts/Space/index|Space]]
<!-- /wiki -->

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
<!-- wiki -->
What this is → [[Imports]]
<!-- /wiki -->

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
<!-- wiki -->
What this is → [[Assets]]
<!-- /wiki -->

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
<!-- wiki -->
What this is → [[Parameters]]
<!-- /wiki -->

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
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Concepts/Space/index|Space]] · [[Imports]] · [[Assets]] · [[Parameters]]: in plain words
<!-- /wiki -->
