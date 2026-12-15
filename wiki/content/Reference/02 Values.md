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

Grammar inside `${}`:

```
expr    := cond
cond    := or ( "?" expr ":" expr )?
or      := and ( "||" and )*
and     := not ( "&&" not )*
not     := "!" not | cmp
cmp     := sum ( ( "==" | "!=" | "<" | "<=" | ">" | ">=" ) sum )?
sum     := term ( ( "+" | "-" ) term )*
term    := unary ( ( "*" | "/" ) unary )*
unary   := "-" unary | power
power   := atom ( "**" unary )?
atom    := number | string | "true" | "false" | "pi" | name | call | "(" expr ")"
name    := ident ( "." ident )*
call    := func "(" expr ( "," expr )* ")"
func    := sin cos tan asin acos atan atan2 sqrt abs min max clamp
string  := "'" [^']* "'"
```

1. A `name` is one token: dotted names such as `dimensions.length` take no spaces. Colon is the conditional
   separator, as in `c ? a : b`.
2. Numbers are IEEE doubles; `**` is right-associative.
3. `==` and `!=` compare numbers, bools or strings; the others numbers only. `&&`, `||` and `?:` short-circuit.
4. There are no loops, assignments or user functions, and an implementation **must not** evaluate expressions as
   host-language code.
5. Division by zero, a domain error or a type mismatch is an error naming the field.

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
2. No expression can read a node's position in a graph, so a type means the same thing wherever it is used.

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
| `"re:<regex>"` | every type whose whole name matches `<regex>` |
| `[p, …]` | the union |

1. `<regex>` uses only syntax shared by Python `re` and ECMAScript: literals, `.`, classes `[…]`, `\d \w \s`,
   anchors, `* + ? {m,n}`, alternation and non-capturing groups.
2. Regexes match names in the current space; an imported type is matched as `alias.Name`.
3. A pattern that matches nothing is refused.
4. Port fields take a port id or `re:<regex>` over port ids.
<!-- wiki -->

## Relates To
- [[Reference/index|Reference]]: parent
- [[Expressions]] · [[Features]] · [[Patterns]] · [[Feature values]]: what each is, in plain words
<!-- /wiki -->
