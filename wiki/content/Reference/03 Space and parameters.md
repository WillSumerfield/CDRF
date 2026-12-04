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
| `name` **req** | string without spaces | — | who builds bodies from this space (below) |
| `config` | any JSON object | — | for a `codesigner/` space, how its library was set up |
| `imports` | alias → import (§4.1) | `{}` | other spaces used here |
| `parameters` | name → feature (§5) | `{}` | space-wide features |
| `materials` | name → material (§7.1) | `{}` | what shapes are made of |
| `settings` | settings (§7.3) | none | space-wide simulator settings |
| `node_types` | name → node type (§6) | `{}` | the kinds of part |
| `edge_types` | name → edge type (§7.2) | `{}` | the permitted joins |
| `hyperedge_types` | name → hyperedge type (§8) | `{}` | couplings, tendons, linkages |
| `collision` | groups and exclusions (§9.1) | — | which parts collide |
| `constraints` | list (§9.2) | `[]` | rules every graph keeps |
| `assets` | path → hash (§4.2) | `{}` | every file the space uses |

1. A `name` beginning `codesigner/` means the codesigner library of that registry name builds the bodies, and
   `config` records how it was set up (its descriptor and mount); a reader that has that library **must** refuse a space that differs from what the
   library writes today, naming the differences.
2. Any other name is a free label, and the space is identified by its name together with its hash (§12).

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
   available as `acme:Name`, `@acme:group`, `acme:param`.
2. The imported space **must** hash to `hash`. A reader **may** also find it by name and hash.
3. Imported types keep their own scope: their expressions read their own space's parameters.
4. Imported constraints apply. A graph sets an imported parameter as `"acme:param"`.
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

---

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

A parameter of type `tree` is also always fixed. Its `value` is a node `[type, child, …]`: a node type's name, then
each child a node or `null`, so a tree of node types such as `["Hip", ["Knee", ["Foot"]], null, ["Toe"]]`. Every
name **must** be a node type. CDRF gives the shape no meaning; a profile may (§14). Neither a group nor a tree is a
value: no expression reads one, and a graph sets neither.
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Concepts/Space/index|Space]] · [[Imports]] · [[Assets]] · [[Parameters]]: in plain words
<!-- /wiki -->
