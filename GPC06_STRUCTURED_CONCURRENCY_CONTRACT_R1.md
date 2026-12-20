# GPC-06 — Structured Concurrency R1

Status: **FROZEN / PROVED FINITE SUBSET**  
Authority effect: **NONE**  
Prime policy: local vendored C217/C220 are read-only references.

## Human-facing rule

R1 uses one explicit task lifecycle:

```text
fn work(x: Int) -> Int with async {
    return x * 2
}

export fn main(x: Int) -> Int {
    a := spawn work(x)
    b := spawn work(x + 1)

    first := await a
    second := await b
    return first + second
}
```

`spawn` starts a child task, `await` joins it and obtains the result, and `cancel task` closes the child scope while discarding its result. A task handle cannot be copied or allowed to escape its proved lexical scope.

The finite R1 lifecycle is intentionally linear: spawn/await/cancel are top-level operations in the containing function, and every spawned task must be resolved exactly once before a branch, return, throw or scope exit. This keeps the visible rule small while making task lifetime statically checkable.

## Isolation rule

R1 async workers accept only `read Int|Bool` arguments. Arguments are copied into task-owned storage before the native thread starts. No user shared mutable state, lock primitive, actor runtime or hidden reference alias is present in the proved subset.

This is a deliberately narrow base for future ownership-aware task transfer. `mut/take` across task boundaries, shared state and synchronization primitives are not yet proved.

## Typed errors

Typed errors reuse GPC-05 rather than creating a second async-error system:

```text
fn checked(x: Int) -> Int with async, throw Fail {
    if x < 0 { throw Fail.negative() }
    return x
}

export fn main(x: Int) -> Int {
    t := spawn checked(x)
    r := await t

    match r {
        ok(v)  => { return v }
        err(e) => { return 0 }
    }
}
```

The awaited value is the already-proved `Outcome<Success, Error>` tagged sum.

## Native runtime

The R1 native backend emits C11 `thrd_create` and `thrd_join`. Multiple `spawn` operations can occur before the first join, so the emitted executable contains real native parallel task execution rather than a synchronous future simulation.

`cancel` in R1 guarantees structured scope closure and result discard, but **does not claim forced preemptive interruption** of an already-running computation. Workers in this subset are pure CPU computations, so whether a cancelled worker finishes internally has no user-visible side effect. A later cancellation-token/preemption contract must be proved separately.

## Evidence

`examples/gpc06_validation_r1.json` contains four program families, 20 bounded inputs and 40 native compiled executions across two C toolchains with zero AST/Semantic-IR/CFG/executable mismatches. The proof also checks two-spawn-before-join structure, native C11 thread emission, typed-error transport, explicit cancellation, ten negative concurrency boundaries and deliberate spawn-target corruption detected by the independent source AST oracle.
