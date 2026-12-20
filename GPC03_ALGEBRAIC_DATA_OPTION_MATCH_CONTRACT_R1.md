# GPC-03 — Algebraic Data + Option + Exhaustive Match R1

## Purpose

GPC-03 deliberately uses one semantic mechanism for closed alternatives, optional values, and pattern-directed control flow: a typed closed sum (tagged union) plus exhaustive `match`. `Option<T>` is not a nullable mode and is not represented by a magic sentinel; it is the predeclared sum `none | some(T)`.

## Surface R1

```text
type Sign {
    negative(Int)
    zero
    positive(Int)
}

fn maybe(x: Int) -> Option<Int> {
    if x > 0 { return Option.some(x) }
    else { return Option.none() }
}

fn read(x: Option<Int>) -> Int {
    match x {
        some(value) => { return value }
        none => { return 0 }
    }
}
```

Variant construction is explicit (`Type.variant(...)`). Inside `match`, the scrutinee type supplies the variant namespace, so arms stay compact. R1 requires every variant exactly once; there is no wildcard arm yet.

## Proved finite executable subset

The proof covers user-defined closed sums whose variants carry zero or one `Int`/`Bool` payload, plus `Option<Int>` and `Option<Bool>`. Values are by-value tagged unions, lower through Typed Semantic IR and CFG/SSA, and compile to ordinary C11 structs/unions without hidden heap allocation or dynamic dispatch.

The payload binding exists only inside its arm. Mutations of already-visible outer values can escape a match arm and are joined by SSA phi values. New arm-local bindings cannot escape.

## Deliberate boundaries

User-defined generic data types, recursive data, products with multiple named fields, wildcard/or-patterns, destructuring deeper than one payload, stable external ADT ABI and ADT process-entry arguments/results are **not** part of this proof. They must not silently pass as supported. General generic abstraction remains GPC-04.

## Evidence

The deterministic validation is stored in `examples/gpc03_validation_r1.json`. The bounded C220 design choice is in `examples/gpc03_data_design_selection_r1.json`; the next-gate selection is in `examples/post_gpc03_selection_r1.json`. C217 must prove `r_gpc03_algebraic_data_option_match` before this gate counts.
