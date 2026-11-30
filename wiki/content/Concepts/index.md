---
title: Concepts
tags: [node]
---
## Summary
What each part of a CDRF file is. Every page starts in plain words with an example, usually from
the walker (`examples/walker.cdrf`), then gets technical, then lists the rules and what simulators do with it. The field tables
live in [[Reference/index|Reference]].

## Details
A CDRF file holds a **space**, a **graph**, or both.

- The [[Concepts/Space/index|Space]] is the catalogue: the kinds of part, and the rules for joining them. It says what
  is *allowed*.
- The [[Concepts/Graph/index|Graph]] is one robot built from that catalogue: these parts, joined like this. It says
  what *is*.

Some ideas cut across both: [[Features]] (the knobs on every element), [[Expressions]] (numbers that depend on
features), [[Patterns]] (naming many types at once), and [[Frames and units]]. The [[Chain profile]] is an optional
extra set of rules for tools that search over limbs. New words are defined in the [[Glossary]].

## Contains
- [[Concepts/Space/index|Space]]: the catalogue of parts and joins
- [[Concepts/Graph/index|Graph]]: one robot
- [[Features]]: named, typed knobs, fixed or free
- [[Expressions]]: `${…}` values computed from features
- [[Patterns]]: `Name`, `@group`, `re:` selectors over types
- [[Frames and units]]: positions, rotations, SI units
- [[Chain profile]]: rules for limb-search tools
- [[Glossary]]: every term in one place

## Relates To
- [[index|CDRF Wiki]]: parent
- [[Reference/index|Reference]]: the normative field tables
