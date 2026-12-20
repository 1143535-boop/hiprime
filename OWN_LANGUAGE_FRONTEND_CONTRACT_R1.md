# OWN_LANGUAGE_FRONTEND_R1

Revision 9 freezes and implements the first real surface frontend for the new language. It is intentionally a **finite executable subset**, not the final standards-complete grammar.

## Syntax law

The surface may make the frozen semantics easier to read, but may not invent hidden meaning. `LANGUAGE_SEMANTIC_CONTRACT_R1` remains the semantic authority.

```text
module demo.core
import math.base

export fn choose(c: Bool, mut x: Int, take token: Int) -> Int with async requires clock on cpu {
  mut y: Int = x + 1
  if c {
    y = y * 2
  } else {
    y = y - token
  }
  return y
}
```

### Deliberate R1 choices

- blocks use `{ ... }`;
- newline ends a statement; `;` is optional;
- `fn` declares a function;
- parameter access is `read` by default, with explicit `mut` and `take` prefixes;
- a binding is immutable unless prefixed with `mut`;
- typed local declaration: `x: Int = 1`;
- inferred local declaration: `x := 1`;
- reassignment is `x = 2`, therefore declaration and assignment are syntactically distinct;
- effects use `with ...`;
- authority requirements use `requires ...`;
- execution domain uses `on cpu|gpu|quantum`;
- modules/imports/exports are explicit.

These choices were compared in five separate bounded PRIME C220 universes. Each universe has one selected survivor. This is a project-constrained syntax choice, not a claim of universal aesthetic optimality.

## Real parser

`compiler_lab/own_language.py` contains a character lexer, token stream, recursive-descent parser and precedence expression parser. It does not use regex declaration extraction.

The AST preserves module/import/export data, parameter ownership modes, declared effects, capabilities and execution domain. The supported executable subset lowers to the existing Typed Semantic IR and then to the already verified CFG/SSA layer.

## Verified executable frontend subset

The R1 lowering currently proves:

- `Int`, `Bool`, `Void` executable types;
- integer/boolean literals and variables;
- `+`, `-`, `*`, `==`;
- immutable/mutable local bindings;
- assignment with immutable-assignment rejection;
- `if/else`;
- `return`;
- function parameters and signature metadata;
- parsed module/import/export surface;
- parsed `read/mut/take`, `with`, `requires`, `on` metadata.

## Explicit proof boundary

The parser already recognizes generic function syntax and declarations inside nested blocks, but their current semantic lowering is deliberately marked unsupported:

- generic constraints/typechecking remain a later compiler extension;
- the current `CFG_SSA_SUBSET_R1` does not model lexical destruction/lifetime of branch-local bindings;
- calls, loops, cross-file module resolution, rich ADTs/pattern matching and full typed error handlers are not part of this frontend proof.

A parsed construct outside the verified lowering subset **cannot silently become accepted**.

## Validation

`compiler_lab/own_language_validation.py` checks:

- five bounded C220 syntax decisions;
- valid source → AST → Typed Semantic IR → verified CFG/SSA;
- 8 bounded execution comparisons between Semantic IR and CFG with expected results;
- six negative syntax/semantic programs;
- two parsed-but-deferred constructs that must remain outside the proof domain;
- preservation of parameter modes, effects, capabilities and execution domain.

PRIME C217 consumes these as evidence for `r_own_language_frontend_r1`.

## Next gate

`OWN_LANGUAGE_END_TO_END_R1`: connect this source frontend through the verified CFG/SSA and portable C backend, compile real executables, and compare their outputs/effect boundary against source semantics.
