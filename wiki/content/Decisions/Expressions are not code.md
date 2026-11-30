---
title: Expressions are not code
tags: [leaf]
---
## Summary
[[Expressions]] are a tiny language of arithmetic, comparisons and a few functions. An implementation must never run
them as Python or JavaScript.

## Details
- **Why.** A `.cdrf` file from a stranger must be safe to open. With no loops, assignments or calls out, an
  expression can't do anything but compute a value.
- **Why so small.** Every reader in every language must give the same number. The grammar uses only what Python
  and JavaScript agree on, including the regex syntax in [[Patterns]].
- Borrowed from xacro's `${}`.

## Relates To
- [[Decisions/index|Decisions]]: parent
- [[Expressions]]: the language
