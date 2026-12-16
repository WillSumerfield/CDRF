---
title: Expressions are not code
tags: [leaf]
---
## Decision in CDRF 4.0
Expressions use Starlark, including reusable functions in hash-pinned `.star` files. CDRF does
not execute source as Python. The old custom arithmetic grammar is removed.

Authors are trusted. The host supplies graph queries and numerical helpers, and permits only
declared module loads. Filesystem/network access, native/Python imports, clocks and randomness
are unavailable. Cooperative cancellation and application limits guard accidental runaways;
this is not hostile-code isolation or a hard memory sandbox.

See [[Expressions]] and [[Reference/02 Values|the language profile]].
