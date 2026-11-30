---
title: Patterns
tags: [leaf]
---
> **Lives in:** the [[Concepts/Space/index|space]].

## Summary
A pattern names one or many types at once. Instead of writing "a foot may go on a knee" twice, once for flat
feet and once for ball feet, the walker writes it once for every foot:

```json
"parameters": {"feet": {"type": "group", "value": ["re:^Foot/.*"]}},
"knee_foot": {"parent": "Knee", "child": "@feet", …}
```

## Details
| Form | Matches |
|---|---|
| `"Knee"`, `"acme:Knee"` | that one type (the second imported, see [[Imports]]) |
| `"@feet"`, `"@acme:feet"` | everything in that group, a fixed `group` [[Parameters\|parameter]] |
| `"re:^Foot/.*"` | every type whose *whole* name matches the regex |
| `["Knee", "@feet"]` | the union |

Patterns appear in edge type ends, hyperedge members, groups and collision exclusions. Port fields take a port id or
a `re:` pattern over port ids, like the torso's `re:slot[0-9]+`.

Names may contain `/`, so a family of types can share a prefix (`Foot/Flat`, `Foot/Ball`) and a regex picks the
family.

## Rules
- A pattern that matches nothing is refused: a typo is caught when the space loads.
- Regexes use only syntax Python and JavaScript share: literals, `.`, `[…]`, `\d \w \s`, anchors,
  `* + ? {m,n}`, alternation and non-capturing groups.
- Groups may contain groups; a cycle is refused.
- An [[Expressions|expression]] on an edge type whose end is a pattern may read only features *every* matched type
  has.

## Reference
- [[Reference/02 Values#3.4 Patterns|§3.4 Patterns]]

## Relates To
- [[Concepts/index|Concepts]]: parent
- [[Concepts/Space/Edge types/index|Edge types]]: their main user
- [[Parameters]]: where groups are declared
