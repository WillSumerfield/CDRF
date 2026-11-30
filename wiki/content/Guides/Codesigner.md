---
title: Codesigner
tags: [leaf]
---
## Summary
Codesigner is the design-search package CDRF was built for. CDRF connects to it three ways: its module libraries
**export** themselves as CDRF; a run can take a **`.cdrf` body**; and the **File library** searches any space that
keeps the [[Chain profile]], so a space someone else wrote is searched with no Python.

```python
from codesigner.components.modular_libraries import build_library
import cdrf

lib = build_library({"name": "simple"})
cdrf.save(lib.export_cdrf(), "simple.cdrf")     # the space; pass a morphology to include a body
```

## Details
- **Export.** `library.export_cdrf(morphology=None, root_axes=None)` gives the library as configured, as a document:
  its space, named `codesigner/<library>` with `config` recording its descriptor and mount, plus `morphology` as a graph when
  given. `root_axes` is the mount, written as the torso's [[Anchors|anchor]]. Meshes are copied by `cdrf.save`.
  The export is tested on a fixed set of Simple, Basic and hand bodies: converted to VSim, it gives the body the
  library builds itself (see [[VSim converter]] for what is compared).
- **`.cdrf` bodies.** A run's Body field may name a `.cdrf` file. Its space's name picks the library:
  - `codesigner/<name>`: that library is built from the run's Library config (else the one called `<name>`), on the
    torso and mount the space's `config` records. The run is refused unless it writes the same space (same hash).
  - any other name: a File library over that space. The Library field must be empty, `file`, or the space's name.
  - The body is the file's graph. With no graph, it is the library's default limb in every slot; a File library's is
    `codesigner:default_limb`, else the first effector a slot takes, with the first cap that fits it.
- **File library.** Recorded as `file`, but never picked by name: a `.cdrf` body picks it. It reads a chain-profile space and builds each body through CDRF:
  graph → [[Resolve]] → [[VSim converter]] → codesigner's body record. Free module features become Module
  parameters the search tunes. A space outside the profile is refused with every reason.
- **Runtime.** Codesigner's own libraries don't go through CDRF when running: they build VSim bodies directly,
  which is about 4× faster. CDRF is their export format. The File library is the exception, because it has no other
  way to build a space it didn't write.
- **From the command line:** `codesigner export <library> [--body F] [key=value ...] -o out.cdrf`. `--body` adds a
  body file as the graph, on that file's torso. Each `key=value` is a library setting, such as `density=900`. The
  torso floats: to export a mount, use `export_cdrf(morphology, root_axes)`.

  ```
  codesigner export simple --body ant_benchmark -o ant.cdrf
  cdrf check ant.cdrf
  ```

## Rules
- A `codesigner/` space is checked against the library on read: if the library has changed since the export, the
  space no longer matches and is refused, naming the differences.

## Relates To
- [[Guides/index|Guides]]: parent
- [[Chain profile]]: what the File library reads
- [[One-way conversion]]: why runtime stays off CDRF
