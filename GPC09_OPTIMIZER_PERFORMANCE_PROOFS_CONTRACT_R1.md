# GPC-09 — Verified SSA optimizer + deterministic performance evidence — R1

Status: **PROVED**. Authority effect: **NONE**.

## Chosen model

C220 selects a small independently verifiable SSA optimizer instead of trusting backend `-O2/-O3`, introducing a global aggressive optimizer, or adding PGO/JIT machinery. R1 uses three transform families only:

- constant propagation/folding for exact `Int`/`Bool` scalar values;
- safe algebraic identities such as `x + 0`, `x - 0`, `x * 1`, and reflexive scalar comparisons;
- dead elimination only for pure SSA values proven unused.

Calls, FFI, tasks, ADT/runtime operations and other effectful/opaque boundaries are not optimized across. No inlining, CSE, LICM, vectorization, alias analysis, PGO/JIT, overflow-based rewrites or universal wall-clock speed claim is made.

## Proof result

- semantic input cases: **20**
- optimized native executable runs: **40** across 2 host C toolchains
- observable mismatches: **0**
- static scalar arithmetic/compare ops: **20 → 6**
- deterministic executed scalar work across the bounded fixtures: **184 → 98**
- dynamic work removed: **86** primitive scalar operations
- optimizer transform events: **50**
- no bounded input regressed under the declared deterministic scalar-work metric: **true**
- deliberate optimizer corruption detected by independent source oracle: **true**

The native backend is compiled at `-O0` for this proof so the measured transform effect belongs to our optimizer rather than an opaque host optimizer. The metric is deterministic primitive-work reduction, not a claim that every target CPU will show the same wall-clock percentage.

## Practical path

```text
own-program-compile app.lang --entry app.main --exe app.out --optimize
```

The optimized CFG is verified again before code generation.

## Next gate

C220 selects **GPC-10 GPU / quantum runtime contracts** next.
