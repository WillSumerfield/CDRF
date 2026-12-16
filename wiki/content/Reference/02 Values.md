---
title: "§3 Values"
tags: [leaf]
---
<!-- wiki -->
## Summary
How values are written: expressions, what a name in one reads, how features are declared, and type patterns.
Plain-words versions: [[Expressions]], [[Features]], [[Patterns]].
<!-- /wiki -->
## 3. Values

### 3.1 Expressions
<!-- wiki -->
What this is → [[Expressions]]
<!-- /wiki -->

A field marked **E** holds either a literal or an expression string. A string containing `${…}` is an
expression:

- exactly one `${…}` and nothing else yields the expression's value (number, bool or string);
- `${…}` inside a longer string is replaced by the value's text, yielding a string (e.g. a mesh path). A number
  is written as ECMAScript writes it (`3`, not `3.0`); a bool as `true` or `false`.

CDRF 4.0 uses Starlark for every expression, including bare `where` and constraint expressions.
The executable profile is `cdrf-starlark-1/starlark-pyo3-2026.1.3`: standard Starlark with
floating-point numbers and the `struct` extension, plus the CDRF library below. There is no legacy evaluator.
A 3.0 document must be migrated manually and is rejected by a 4.0 reader.

Use `True`/`False`, `and`/`or`/`not`, and `a if condition else b`. Exponentiation is `pow(a, b)`;
`**`, `&&`, `||`, `!` and `?:` are not supported. Strings, lists, dictionaries, indexing,
comprehensions, and ordinary Starlark truthiness follow the runtime profile. Undefined names fail
compilation even in an untaken branch; runtime operations in untaken branches are skipped.
Integers remain integers and `/` performs floating-point division. Physical numeric fields reject
bools. Division by zero, math domain errors, nonfinite numeric results, and type errors are failures.

Inline fields contain one expression. Reusable functions and statement bodies live in separate
hash-pinned `.star` modules (§4.4). Modules may define functions, construct local lists/dictionaries,
and load declared modules. Implementations must never execute source as Python or other host code.

The expression scope includes `pi`, standard Starlark built-ins (`len`, `all`, `any`, `min`, `max`,
`sorted`, and others), and numerical helpers `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `atan2`,
`sqrt`, `floor`, `ceil`, `exp`, `log`, `pow`, `clamp`, `sum`. `distinct`, `average`, `result` and
`violation` are provided by the CDRF library. Modules may use `load("cdrf", "sum", "violation", ...)`.
`clamp(x, lo, hi)` requires `lo <= hi`. `sum([])` is zero; `all([])` is true and `any([])` false.
`min` and `max` require nonempty inputs; supply a fallback with an explicit condition. `average`
accepts `default=...` for an empty input. Missing feature/field reads require an explicit fallback.

Only explicit host capabilities are available: no Python/native imports, arbitrary filesystem/network
access, clocks, or randomness. Authors are trusted. Application-controlled cancellation, wall-time,
checkpoint, stack, source-size and module-count limits guard accidental runaways. Cooperative
cancellation cannot guarantee a hard memory bound or interrupt every native allocation.
Function recursion is allowed within those limits. Module-import cycles and lazy graph-data
dependency cycles are rejected independently.

### 3.2 Scope

A bare `name` resolves, in order, to the element's own feature, then a space parameter (§5). A feature with the same
name as a parameter is refused, so the order never matters. Dotted names read another element's features:

| Where | Reads |
|---|---|
| node type (ports, sites, body, drives) | own features; parameters |
| edge type (`mate`, joints, `compliance`, `where`) | own features; `parent.<f>`, `child.<f>`; parameters |
| hyperedge type | own features; `<role>.<f>` for each member role; parameters |
| material | parameters |
| constraint | parameters; with `node_type`, as inside that node type |
| imported parameters | `alias.name` |

1. An expression in an edge type whose `parent` or `child` is a pattern **must** read only features that **every**
   matched type defines; otherwise the space is invalid (checked when the space is loaded, not when a graph is
   built). The same holds for hyperedge roles.
2. Every graph-evaluated expression may read `graph`, local module aliases and `measurements` (§9.2).
   Geometry may depend on graph selection without resolving unrelated geometry. Explicit scalar declaration
   reads are lazy and cached per graph; dependency cycles fail with their chain. Graph-dependent formulas
   are deferred from default-value Space checks to candidate evaluation.
3. `graph`, `measurements`, module aliases, `__cdrf_context__`, and implementation names beginning `_cdrf_` are reserved.
   Imported declarations keep the graph query and module scope of their declaring Space.

### 3.3 Features
<!-- wiki -->
What this is → [[Features]]
<!-- /wiki -->

A feature is declared in an element's `features` object (in `parameters` for the space):

| Field | Value | Default | Meaning |
|---|---|---|---|
| `type` **req** | `real`, `integer`, `bool`, `enum`, `string`, `anchor` (and `group`, `node_type`, `graph`, parameters only, §5) | — | the feature's type |
| `value` | in the domain | — | **fixed**: the value everywhere; a graph **must not** set it |
| `default` | in the domain | — | **free**: the value when the graph sets none |
| `min`, `max` | numbers; `real` and `integer` only | unbounded | inclusive bounds |
| `values` | `real`/`integer`: allowed numbers; `enum`: allowed strings; `anchor`: name → anchor (§6.5) | — | explicit domain; required for `enum` and `anchor`, optional for numeric types, forbidden otherwise |
| `shared` | bool; free only | `false` | one value per type for the whole graph (in `graph.shared`) instead of one per node |
| `unit`, `description` | text | — | documentation |

1. Exactly one of `value` and `default` **must** be present, and it **must** lie in the domain.
2. Feature values are literals, never expressions.
3. A feature that no expression and no spec field reads is a **user feature**: CDRF gives it no meaning, validates
   its domain, and converters pass it through (§11.4).
4. A feature named `sim.name` (simulator namespace, e.g. `mujoco.solref`, `vsim.rest_offset`) is meant for that
   simulator's converter; other converters ignore it.
5. **Spec features.** One feature name has meaning to CDRF itself: `anchor` (§6.5), which **must** have type `anchor`.
6. A `real` or `integer` feature may declare `values` instead of bounds. `values` **must not** coexist with either
   `min` or `max`. The list **must** be nonempty, contain unique numbers of the declared type, and include the
   fixed `value` or free `default`. A single choice is allowed. Membership and uniqueness use exact numeric
   equality: `1` and `1.0` are equal; no rounding tolerance applies. A graph value outside the list is invalid.

```json
"length": {"type": "real", "values": [0.02, 0.05, 0.08], "default": 0.05, "unit": "m"},
"count": {"type": "integer", "values": [2, 4, 8], "default": 4}
```

Namespaced expression names use full dot paths, including `parent.dimensions.length` for a parent feature.
A Space is invalid if a parameter, local feature or role-qualified feature would give the same expression name
two meanings. Namespace names are otherwise unrestricted.

### 3.4 Patterns
<!-- wiki -->
What this is → [[Patterns]]
<!-- /wiki -->

Wherever a field selects types (edge type ends, hyperedge members, groups, collision exclusions):

| Form | Matches |
|---|---|
| `"Name"`, `"alias.Name"` | that type |
| `"@group"`, `"@alias.group"` | every pattern in that group, recursively; a group cycle is refused |
| `"#tag"`, `"#alias.tag"` | types carrying a tag in this Space, or the named imported Space (§3.5) |
| `"re:<regex>"` | every type whose whole name matches `<regex>` |
| `[p, …]` | the union |

1. `<regex>` uses only syntax shared by Python `re` and ECMAScript: literals, `.`, classes `[…]`, `\d \w \s`,
   anchors, `* + ? {m,n}`, alternation and non-capturing groups.
2. Regexes match names in the current space; an imported type is matched as `alias.Name`.
3. A pattern that matches nothing is refused.
4. Port fields take a port id or `re:<regex>` over port ids.

### 3.5 Type tags

Node, edge and hyperedge types may declare `tags`, a list of author-defined, case-sensitive names matching
`[A-Za-z_][A-Za-z0-9_]*`. Names have no reserved meaning and need no central declaration. A type may carry
several tags; duplicates are invalid. Tags belong to types only: graph elements inherit them and cannot add,
remove or override them.

```json
"node_types": {"Motor": {"tags": ["motor", "sensor"]}, "Tip": {"tags": ["fingertip"]}},
"parameters": {"actuators": {"type": "group", "value": ["#motor", "#vendor.motor"]}}
```

1. `#motor` matches local types with that tag, including types in local namespaces, but not imported types.
   `#vendor.motor` matches types declared by the `vendor` import; nested imports use their full alias path.
   A group in an imported Space resolves its tag selectors in that Space's scope.
2. Matching is restricted to the type kind expected at the use site. `#motor` as a node selector never selects
   an edge or hyperedge. It does not select ports, materials, parameters, drives or graph-element ids.
3. `@motor` remains a group reference, independent of `#motor`. Groups can combine tags from several Spaces.
   Selector lists retain union semantics: matching several selectors does not count an element several times.
   A selector matching no declared type is invalid, even if a node-count bound is zero. A valid selector may
   match no instances in a particular graph. No intersection, negation or tag-regex syntax is introduced.
4. Tags are unordered membership. Omitting `tags` and writing `[]` are equivalent. Membership changes the
   Space hash; ordering does not (§12). Tags neither create physical capabilities nor imply a counting weight.
5. Derived Space edits follow §4.3: `set.tags` replaces the complete list, `tags: null` removes it, and later
   overrides select the current effective tags. Imported declarations retain their existing ownership rules.
6. Resolved graph elements expose immutable tag sets qualified from the consuming root Space, for example
   `motor` or `vendor.motor`, without `#`. Converter sidecars preserve these tags by original element kind/id
   (§11.4), including nodes merged into a simulator link. Tags do not alter simulator physics.
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Expressions]] · [[Features]] · [[Patterns]] · [[Feature values]]: what each is, in plain words
<!-- /wiki -->
