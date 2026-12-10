---
title: One-way conversion
tags: [leaf]
---
## Summary
CDRF is written by design tools and turned into simulator files. An importer may read an MJCF or URDF file once to
start a CDRF file; after that, the CDRF file is the source and nothing reads a simulator file back.

## Details
- **Why.** Simulator files lose information (features, ranges, which joins were allowed, what was emulated). Read back
  automatically, the guesses would look authoritative.
- **Importers.** A person runs one once to turn an existing robot (say a MuJoCo `ant.xml`) into a starting `.cdrf`:
  its graph is the robot, its space only what the file shows. The person then edits the space (ranges, allowed joins)
  and commits it. Nothing reads a `.vsim` file.
- **Consequence.** The committed CDRF file is the source; simulator files are build output, like compiled code. No run
  reads a simulator file, and an imported robot is never re-imported over its edited `.cdrf`.
- **Runtime.** Codesigner's libraries are CDRF files, and every body is built through CDRF, in batches. The same
  direction holds: graph to simulator file, never back.

## Relates To
- [[Decisions/index|Decisions]]: parent
- [[Pipeline/Converters/index|Converters]]: the one direction
- [[Codesigner]]: builds every body through CDRF
