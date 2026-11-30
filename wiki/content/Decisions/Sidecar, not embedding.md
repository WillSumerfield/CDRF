---
title: Sidecar, not embedding
tags: [leaf]
---
## Summary
CDRF is its own JSON file. It is never embedded in a simulator file as custom tags; what a simulator file can't hold
goes in a [[Sidecar]] next to it.

## Details
- **Tried first:** an XML prototype embedded the format in `.vsim` files under its own namespace. It tied the
  format to one simulator and to XML.
- **Why JSON.** Others read and write it with any language's standard library; JSON Schema checks its structure.
- **Why a sidecar.** Each simulator file stays exactly what its simulator expects, and what it can't
  hold is reported in one place, per conversion.

## Relates To
- [[Decisions/index|Decisions]]: parent
- [[Sidecar]]: what it holds
