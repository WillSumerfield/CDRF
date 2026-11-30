---
title: One-way conversion
tags: [leaf]
---
## Summary
CDRF is written by design tools and turned into simulator files. Nothing reads a `.vsim`, MJCF or URDF file back
into CDRF.

## Details
- **Why.** Simulator files lose information (features, ranges, which joins were allowed, what was emulated). A
  converter back would have to guess it, and guessed CDRF would look authoritative.
- **Consequence.** The CDRF file is the source; simulator files are build output, like compiled code.
- **Runtime.** Codesigner's code libraries build bodies directly rather than through CDRF: the CDRF path was about 4×
  slower per body (2.8 ms against 0.64 ms). Tests compare the two on a fixed set of bodies. The File library is the exception,
  since CDRF is the only description it has.

## Relates To
- [[Decisions/index|Decisions]]: parent
- [[Pipeline/Converters/index|Converters]]: the one direction
- [[Codesigner]]: the runtime exception
