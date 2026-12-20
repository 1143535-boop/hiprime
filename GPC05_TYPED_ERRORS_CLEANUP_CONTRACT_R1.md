# GPC-05 — Typed Errors + Deterministic Cleanup R1

Status: **FROZEN / PROVED FINITE SUBSET**  
Authority effect: **NONE**  
Prime policy: local vendored C217/C220 are read-only references.

## Human-facing rule

Recoverable failure is declared as a typed effect:

```text
fn checked(x: Int) -> Int with throw Fail {
    if x < 0 {
        throw Fail.negative()
    }
    return x + 1
}
```

A throwing call is never silently treated like an ordinary value-returning call. R1 handling is explicit:

```text
r := attempt checked(x)

match r {
    ok(value) => { return value }
    err(error) => { return 0 }
}
```

`attempt` does not introduce a second exception runtime. It exposes the call as one closed algebraic outcome:

```text
Outcome<Success, Error> = ok(Success) | err(Error)
```

That outcome uses the same tagged-sum representation and exhaustive `match` law already proved in GPC-03.

## Runtime model

A source function declared `with throw E` is lowered internally to an ordinary concrete return value `Outcome<R,E>`. A source `return v` becomes `ok(v)` and a source `throw e` becomes `err(e)`. In the proved subset there is no stack unwinding runtime, no `setjmp/longjmp`, no hidden heap allocation and no unchecked exception channel.

The process entry point must handle all typed errors before crossing the process ABI in R1.

## Cleanup model

GPC-05 also freezes a deterministic lexical cleanup plan for owned local bindings. On `return`, `throw` and normal lexical scope exit, locals are scheduled in reverse declaration/nesting order. Example:

```text
outer := ...
if condition {
    inner := ...
    throw Fail.bad()
}
```

The throw exit schedules:

```text
inner
outer
```

The R1 proof preserves this cleanup schedule from source AST to Semantic IR and into the backend artifact manifest. **Custom destructors, `Drop`, file/socket resources and executable destructor calls are not yet proved**; R1 proves ordering and preservation of cleanup metadata for owned values, not a production resource-finalizer runtime.

## Proved boundary

R1 proves one closed user ADT error type per non-generic host-CPU throwing function, successful result `Int|Bool`, error variants with zero/one `Int|Bool` payload, explicit `attempt` handling, exhaustive `match`, cross-module throwing functions, and lexical cleanup-plan preservation.

Deferred: propagating `try`, multiple typed error effects, generic throwing functions, throwing process entry, custom destructors/resource finalizers, async cancellation cleanup, effect polymorphism and device-domain error transport.

## Evidence

`examples/gpc05_validation_r1.json` contains 4 program families, 20 bounded source inputs, 40 compiled executions across two host C toolchains, zero AST/Semantic-IR/CFG/executable mismatches, 8 negative boundary checks, cleanup-order checks, and an independent deliberate error-tag corruption test.
