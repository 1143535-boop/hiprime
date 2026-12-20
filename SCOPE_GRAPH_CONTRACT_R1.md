# SCOPE_GRAPH_SUBSET_R1

## Status

Deterministically validated on the declared subset. This is **not** a standards-complete frontend claim.

## Verified languages

- Swift
- C++
- Go
- TypeScript

## Semantics proved in R1

- module and brace-delimited lexical scopes;
- function scopes and parameters;
- global/local variable declarations in the tested subset;
- lexical lookup through parent scopes;
- inner-scope shadowing;
- unresolved-name detection;
- multiple same-scope function declarations represented as a name-level overload set;
- imports represented as dependency symbols for the supported import forms.

## Explicitly not proved

- standards-complete parsing;
- type-directed overload selection;
- generic substitution during lookup;
- member lookup and extension/trait/protocol lookup;
- access control;
- cross-module export tables;
- conditional compilation/preprocessor semantics;
- Python indentation scopes;
- Rust, Kotlin, Zig, Mojo scope semantics.

## Why this boundary exists

Symbol lookup and type selection are separate compiler layers. R1 resolves *which declarations are lexically eligible*. R2 will determine *which eligible declaration is type-correct and preferred*. Mixing those stages would make the proof harder to localize and would hide errors behind heuristics.
