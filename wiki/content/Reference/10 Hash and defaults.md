---
title: "§12–13 Hash and defaults"
tags: [leaf]
---
<!-- wiki -->
## Summary
How a space's identity is computed, and every default in one table.
Plain-words version: [[Space hash]].
<!-- /wiki -->
## 12. Space hash
<!-- wiki -->
What this is → [[Space hash]]
<!-- /wiki -->

`sha256:` + the lower-case hex SHA-256 of the space's **canonical form**, serialised by RFC 8785 (JSON
Canonicalization Scheme). Derived Spaces are materialized first. Namespace declarations use full dot paths in the canonical form, so
nested namespace arrays and full-path keys have the same identity. Graph references hash their target names,
not graph contents. The canonical form is the effective `space` object with:

- every `description` removed, every import's and module's `path` (it locates a space; the hash identifies it), and every
  `root: false`, literal `zero_offset: 0` on drives and on passive joints;
- every other default in §13 written out explicitly (`dynamics` only on drives and on joints with driver `none`: a driven
  joint's missing fields come from its drive, so filling them would change what it means);
- every frame's rotation written as `rpy` if it was given as `rpy`, else `quat` (no conversion).
- each type's `tags` sorted by name; an empty list removed, so omitted and empty tags have the same identity.

Only §13's defaults are written out. A default given elsewhere says what leaving the field out means, but writing it
out gives another hash: `shared: false`, `scale: [1, 1, 1]` or an empty `features` each change it.

The canonical form includes `expression_profile: "cdrf-starlark-1/starlark-pyo3-2026.1.3"`.
Assets enter through their hashes in `assets`, imports through theirs, and modules through every
declared content pin (including transitive dependencies). Module paths locate source without changing identity.
The profile identifies both the runtime and bundled CDRF standard library. CDRF 4.0 hashes differ from 3.0. `meta` is outside the space and never
hashed. Two spaces with the same canonical form are the same space.

---

## 13. Defaults

| Field | Default |
|---|---|
| `mate`, any frame (port, site, shape, anchor) | identity |
| `joints` | `[]` (rigid) |
| `collide` | `false` |
| node type `root` | `false` (removed, not written out) |
| type `tags` | `[]` (removed, not written out); nonempty lists are sorted in canonical form |
| `zero_offset` on a drive or passive hinge | `0` (removed, not written out); a driven joint inherits when absent, so an explicit joint `0` remains significant |
| `scaling` | `none` |
| mesh `convex` | `hull` |
| drive `gear` | `1` |
| drive `time_constant` | `0` |
| drive `transmission` | `joint` |
| `dynamics` fields | `0` |
| sensor `noise` | `0` |
| coupling `offset` | `0` |
| hyperedge joint `index` | `0` |
| collision shape `group` | `default` |
| drive named by `parent` / `child` / `self` | `main` |
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Space hash]]: in plain words
- [[Decisions/index|Decisions]]: why `root: false` is dropped
<!-- /wiki -->
