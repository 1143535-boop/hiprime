# GPC-04 — Constrained Generics R1

Status: **FROZEN / PROVED FINITE SUBSET**  
Authority effect: **NONE**  
Prime policy: local vendored C217/C220 are read-only references.

## Human-facing rule

R1 adds one generic form:

```text
fn id<T: Value>(x: T) -> T {
    return x
}
```

The text after `:` is a **compile-time capability constraint**, not a superclass or runtime interface object.

R1 built-ins are deliberately small:

- `Value` — the value can flow through a generic abstraction.
- `Eq` — adds `==` / `!=`.
- `Order` — adds ordering comparisons.
- `Number` — adds arithmetic.

A weaker constraint cannot use a stronger operation. For example, `T: Value` cannot silently compile `x + x` merely because the current call happens to use `Int`; that definition must say `T: Number`.

## Inference

Type arguments are inferred from call arguments. R1 intentionally has no second explicit type-application syntax. Ambiguous, conflicting or non-inferable type arguments are compile-time errors.

```text
fn same<T: Eq>(a: T, b: T) -> Bool {
    return a == b
}

same(1, 2)       // T = Int
same(true, false) // T = Bool
```

`Option<T>` participates in the same inference and keeps the GPC-03 tagged-sum semantics:

```text
fn orElse<T: Value>(v: Option<T>, fallback: T) -> T {
    match v {
        some(x) => { return x }
        none => { return fallback }
    }
}
```

## Runtime model

Every used concrete instantiation becomes an ordinary concrete internal function. Example conceptual lowering:

```text
id<Int>  -> concrete Int -> Int function
id<Bool> -> concrete Bool -> Bool function
```

There is no runtime dictionary, type-erased `Any`, hidden heap box or generic dynamic dispatch in the proved subset.

## Proved boundary

R1 proves one type parameter per generic function, `Int|Bool` concrete type arguments, the four built-in constraints, generic algorithms over `Option<T>`, exported cross-module generic functions, and on-demand monomorphization through the existing CFG/SSA and C11 backend.

Deferred: user generic data families, multiple generic parameters, user-defined constraints/traits, associated types, higher-rank generics, generic process entry points, generic `mut/take` transfer and effect/device-polymorphic generics.

## Evidence

`examples/gpc04_validation_r1.json` contains 4 program families, 20 bounded source inputs, 40 compiled executions across two host C toolchains, zero AST/Semantic-IR/CFG/executable mismatches, 8 negative boundary checks, and an independent deliberate specialization-target corruption test.
