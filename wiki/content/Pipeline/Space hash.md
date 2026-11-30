---
title: Space hash
tags: [leaf]
---
## Summary
A space's hash is its fingerprint: a SHA-256 of its contents, written in a fixed form so the same space always gives
the same hash. A graph names its space by name *and* hash, so a robot can't be built against a space that has since
changed underneath it.

```python
cdrf.space_hash(doc.space)   # "sha256:58cedae7e66f…"
```

## Details
The hash is `sha256:` + the hex SHA-256 of the space's **canonical form**, serialised by RFC 8785 (JSON
Canonicalization). The canonical form is the `space` with:
- every `description`, every import `path` and every `torso: false` removed (they don't change what the space
  means);
- every other default in the reference's §13 table written out, so writing one explicitly doesn't change the hash
  (except `dynamics` on driven joints, whose missing fields come from the drive). A default that isn't in that
  table, like `shared: false`, does change the hash when written out;
- rotations kept as written: `rpy` stays `rpy`, `quat` stays `quat`.

Assets enter through their hashes; imports through theirs. `meta` is outside the space and never hashed.

## Rules
- Two spaces with the same canonical form are the same space.
- A graph whose `space.hash` doesn't match is invalid.

## Reference
- [[Reference/10 Hash and defaults|§12–13 Hash and defaults]]

## Relates To
- [[Pipeline/index|Pipeline]]: parent
- [[Concepts/Space/index|Space]]: what is hashed
- [[Imports]] · [[Assets]]: pinned by their hashes
