---
title: "§1–2 Terms and files"
tags: [leaf]
---
<!-- wiki -->
## Summary
The words the spec uses, and what a `.cdrf` file is: its top-level keys, assets, units, frames and identifiers.
Plain-words versions: [[Glossary]], [[Frames and units]].
<!-- /wiki -->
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

<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Glossary]]: the same terms, in plain words
- [[Frames and units]]: what frames mean, with examples
- [[Assets]]: how files travel with a space
<!-- /wiki -->
