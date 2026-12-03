---
title: Command line
tags: [leaf]
---
## Summary
The `cdrf` command checks, fingerprints, converts and summarises CDRF files without writing any Python. It comes with
the package: see [[Python API]] to install it.

```
cdrf check examples/walker.cdrf
cdrf convert examples/walker.cdrf --to mjcf -o out/walker.xml
```

## Details
| Command | Does |
|---|---|
| `cdrf check F` | schema check and full validation; prints one problem per line with its JSON Pointer, and nothing when the file is valid |
| `cdrf hash F` | prints the [[Space hash]]; with a graph, also whether the hash it names matches |
| `cdrf convert F --to vsim\|mjcf\|urdf [-o OUT] [--strict]` | writes the simulator file and its [[Sidecar]], and says how much the sidecar reports. MJCF and URDF also copy meshes beside the file; VSim points to them by absolute path. `OUT` defaults to the input's path with the extension `.vsim`, `.xml` or `.urdf` |
| `cdrf import F [-o OUT] [--name NAME]` | reads a MuJoCo (`.xml`) or URDF (`.urdf`) robot into a starting `.cdrf` (see [[Importers]]) and lists what it left out. The MJCF importer needs `mujoco` (`pip install cdrf[mjcf]`). `OUT` defaults to the input with `.cdrf`; `NAME`, the space's name, to `import/<model name>` |
| `cdrf inspect F` | a plain-text summary: parameters, node, edge and hyperedge types and their free features; then the graph's nodes, edges and hyperedges, total mass, and joint DoFs (edges and anchors; a floating base's six aren't counted) |

A problem line looks like `/graph/edges/e2/parent_port: node 'l1' (Knee) has no port 'tip'`: the pointer says
exactly where in the file. A problem in an imported space starts with its alias: `acme:/space/…`.

**Exit codes:** 0 for success; 1 for any problem, refusal or unreadable file, or when `hash` finds a mismatch; 2 for
bad usage.

## Rules
- `convert` needs a graph; a file holding only a space is refused.
- A space that isn't in the file is found by its `path` only. To search folders by name and hash, use the
  [[Python API]]'s `search`.
- `--strict` refuses a conversion that would emulate or drop anything.

## Relates To
- [[Guides/index|Guides]]: parent
- [[Python API]]: the same steps as calls
- [[Pipeline/Converters/index|Converters]]: what `convert` runs
