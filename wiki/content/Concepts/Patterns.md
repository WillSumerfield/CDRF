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
| `"Knee"`, `"acme.Knee"` | that one type (the second imported, see [[Imports]]) |
| `"@feet"`, `"@acme.feet"` | everything in that group, a fixed `group` [[Parameters\|parameter]] |
| `"#motor"`, `"#acme.motor"` | types with that tag, declared locally or in the named imported Space |
| `"re:^Foot/.*"` | every type whose *whole* name matches the regex |
| `["Knee", "@feet"]` | the union |

Patterns appear in edge type ends, hyperedge members, groups, collision exclusions, node-count constraints and
Derived Space type selections. Port fields take a port id or
a `re:` pattern over port ids, like the torso's `re:slot[0-9]+`.

Names may contain `/`, so a family of types can share a prefix (`Foot/Flat`, `Foot/Ball`) and a regex picks the
family.

### Type tags

Node, edge and hyperedge types can carry `"tags": ["motor", "sensor"]`. These are author-chosen classifications,
not features that a graph can change. Names are case-sensitive simple identifiers (`motor`, `soft_sensor`);
dots qualify imports rather than belonging to the tag name. Tags have no built-in meaning or counting weight.

`#motor` matches all local types carrying that tag, including types in local namespaces. It excludes imports;
use `#acme.motor` for an imported Space's motor types. `@motor` is still a separate group. A group can combine
`["#motor", "#acme.motor"]`, or a selector list can use those patterns directly. Lists mean union, so a node
tagged both `motor` and `sensor` is counted once by `["#motor", "#sensor"]`.

Tag ordering is irrelevant, duplicates are invalid, and empty/omitted tags are equivalent. Membership changes
the Space hash. Derived Spaces replace the whole tag list through ordinary field edits.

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
