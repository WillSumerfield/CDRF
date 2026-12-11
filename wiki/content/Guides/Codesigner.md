---
title: Codesigner
tags: [leaf]
---
## Summary
Codesigner is the design-search package CDRF was built for. A codesigner morphology library holds one CDRF document,
kept to the [[Chain profile]]: the library holds that document, a run edits its space at setup, and every body is
built through CDRF. A space someone else wrote is searched the same way, with no Python geometry class.
The gym library constructs its document in memory from the environment's design bounds.

```python
from codesigner.components.morphology_libraries import make_library
import cdrf

lib = make_library("simple")                    # components/morphology_libraries/cdrf/simple.cdrf
lib.graph(lib.default_morphology([0, 2]), "robot")
cdrf.save(lib.export(["robot"]), "ant.cdrf")    # the space and that graph
```

## Details
- **Libraries are files.** `simple.cdrf` and `hand.cdrf` ship with codesigner. A registry name is a file plus
  overrides: `basic` keeps three of simple's modules, and `simple_continuous` searches only values. A Library config
  overrides space parameters, node-type features, the module subset and `search_mode` (`combined`, `values_only`,
  `topology_only`); `parameter_only` is a values-only shorthand. Simple roots expose radius, density and shared
  slot tilt; planar setup fixes tilt to zero. Wildcard feature overrides also apply to generated roots.
- **A run edits the space.** Before the search starts, the run puts the body on its root (a root type in the file, a
  body kind, or slots for the general root). The task then writes the mount as the root's [[Anchors|anchor]], and a
  planar task turns every drive axis onto its plane's normal. Then the space is sealed: graphs still change, the
  space does not.
- **Runtime.** Each body is a graph in the held document. Bodies are built as one batch: graphs →
  [[Resolve]] → [[VSim converter]] → codesigner's Body.
- **Checkpoints** store the sealed space, so a run is rebuilt without library code. Loading against another library
  checks the space hash: a different grammar is refused, and different values only warn.
- **`.cdrf` bodies.** A run's Body field may name a `.cdrf` file. The file is its own library: its space, with the
  body its one graph on that graph's root type. With no graph, the body is the default limb in every slot. The
  Library field must be empty.
- **From the command line:** `codesigner export <library> [--body F] [key=value ...] -o out.cdrf`. `--body` adds a
  body file as the graph, on that file's root. Each `key=value` is a library override, such as `parameter_only=true`.
  The root floats.

  ```
  codesigner export simple --body ant_benchmark -o ant.cdrf
  cdrf check ant.cdrf
  ```

## Relates To
- [[Guides/index|Guides]]: parent
- [[Chain profile]]: what a library file holds
- [[One-way conversion]]: files are the source, simulator files are output
