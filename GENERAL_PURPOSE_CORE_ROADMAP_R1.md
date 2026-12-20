# General-Purpose Core R1 — analyzer-defined post-MVP roadmap

This is the deterministic post-MVP counter. It is **not** a claim of full production-language completeness.

A gate counts only after a finite explicit contract is implemented, independently tested, and accepted by the local read-only PRIME C217 proof graph. C220 ranks bounded alternatives under the project goals: **simplicity, understandability, speed, universality**.

| Gate | Capability | State |
|---|---|---|
| GPC-01 | typed calls + multi-function + explicit modules/import/export | **PROVED** |
| GPC-02 | loops + block-local lifetimes + loop-header SSA phi | **PROVED** |
| GPC-03 | closed algebraic data + `Option<T>` + exhaustive `match` | **PROVED** |
| GPC-04 | constrained generic functions + inference + monomorphization | **PROVED** |
| GPC-05 | typed errors + deterministic cleanup/resource semantics | **PROVED** |
| GPC-06 | structured concurrency + isolated task ownership | **PROVED** |
| GPC-07 | explicit `extern c` + exact scalar ABI + unsafe boundary | **PROVED** |
| GPC-08 | portable WebAssembly backend equivalence | **PROVED** |
| GPC-09 | optimizer/performance proofs without semantic drift | **PROVED** |
| GPC-10 | GPU/quantum runtime contracts and backend boundaries | **PROVED** |

Current counter: **10 / 10 = 100%**.

## GPC-04 result

C220 selected inline capability constraints plus argument inference and monomorphization over alternatives based on `where`/trait boilerplate, runtime dictionaries, and erased dynamic `Any`.

The proved surface is intentionally small:

```text
fn same<T: Eq>(a: T, b: T) -> Bool {
    return a == b
}
```

R1 constraints are compile-time operation capabilities: `Value`, `Eq`, `Order`, `Number`. A generic body must be valid under the declared capability, rather than merely happen to work for the concrete type used by one call site.

Code generation is on-demand monomorphization. The proof includes generic `Option<T>` algorithms and exported cross-module generics, with no runtime generic dictionary or hidden dynamic dispatch.

Validation: **20 bounded source inputs, 40 compiled executions across two host C toolchains, 0 four-way mismatches**, 7 concrete specializations, 8 negative boundary cases, and an independent deliberate specialization-target corruption check.

## GPC-05 result

C220 selected **typed throw lowered to a closed Outcome + explicit `attempt` + existing exhaustive `match`** over result-only boilerplate, stack-unwind exceptions and sentinel error codes. Throwing functions preserve the source `throw:E` interface but lower to ordinary concrete tagged-union returns, so the proved backend needs no hidden unwind runtime.

The compiler also derives a deterministic reverse lexical cleanup schedule for owned locals on `return`, `throw` and normal scope exit. The schedule is independently reconstructed from source AST and Semantic IR and preserved in backend artifact metadata; custom destructor execution remains deliberately outside this finite proof.

Validation: **20 bounded source inputs, 40 compiled executions across two host C toolchains, 0 four-way mismatches**, 8 negative typed-error boundary cases, and deliberate error-tag corruption detection.

## GPC-06 result

C220 selected **lexical explicit tasks with `spawn / await / cancel`** over implicit futures, actor-first runtime and raw threads/locks. The proved subset uses native C11 threads, immutable non-copyable task handles, copied read-only primitive arguments and exact task-scope closure. Async typed errors reuse the already-proved `Outcome<Success,E>` path.

Validation: **20 bounded source inputs, 40 compiled executions across two host C toolchains, 0 four-way mismatches**, 10 negative concurrency boundaries, real two-spawn-before-first-join native shape, and deliberate spawn-target corruption detection.

`cancel` closes the child scope and discards its result but R1 does **not** claim forced preemptive interruption of a running computation.

After closing GPC-06, C220 uniquely selects **GPC-07 FFI + ABI + explicit layout** next.


## GPC-07 result

C220 selected an **explicit `extern c` boundary with exact-width scalar ABI and direct caller-side `requires unsafe` authority** over implicit C-header import, automatic ABI coercion and dynamic universal FFI.

The finite proved ABI is intentionally narrow: language `Int` crosses the boundary as signed C `int64_t` by value. Generated C emits explicit foreign prototypes and a 64-bit static assertion; target alignment is recorded/probed rather than pretending aggregate layout is universal.

Validation: **20 bounded inputs, 40 native foreign-linked executions across clang and cc, 0 mismatches**, 8 negative FFI boundary cases, two independent size/alignment probes, and deliberate foreign-symbol corruption detected by the native linker.

Pointers, aggregates, callbacks, varargs, header import and ownership transfer remain outside R1.

After closing GPC-07, C220 uniquely selects **GPC-08 portable WebAssembly backend** next.


## GPC-08 result

C220 selected an **independent CFG/SSA → LLVM IR → freestanding wasm32 backend** over recompiling the C11 backend, default WASI dependence, or JavaScript translation. This keeps the portable backend meaningfully separate from the native C path.

The finite R1 export ABI is intentionally narrow: `own_entry: Int(...Int) -> Int`. Bool is supported internally. The proved subset includes scalar arithmetic/comparisons, branches, `while`/SSA phi, internal typed calls/modules, and monomorphized constrained generics. The module requires **zero host imports**.

Validation: **20 bounded source inputs, 20 real WebAssembly executions plus 20 native cross-backend executions, 0 mismatches** across AST / Semantic IR / CFG / native / Wasm observations. Deliberate LLVM arithmetic corruption is detected by the independent source oracle.

Optimizer correctness is intentionally not smuggled into this gate: Wasm R1 is compiled at `-O0`. C220 selects **GPC-09 optimizer + performance proofs** next.


## GPC-09 result

C220 selected a **small verified SSA simplifier** over trusting backend optimization, aggressive whole-program transforms, or PGO/JIT. The R1 pass set is deliberately compact: constant propagation/folding, exact scalar algebraic identities, and dead pure SSA elimination. Opaque calls and runtime/FFI/task/ADT boundaries are preserved.

Validation: **20 bounded source inputs, 40 optimized native executable runs, 0 mismatches**. Static scalar arithmetic/compare operations fell from **20 to 6**; deterministic executed scalar work fell from **184 to 98**, with no bounded input increasing under the declared metric. Deliberate optimizer corruption was detected independently.

This is not a universal wall-clock performance percentage and does not prove inlining/CSE/LICM/vectorization/PGO/JIT. Host codegen stays at `-O0` in the proof so the transform evidence belongs to our optimizer.

C220 selects **GPC-10 GPU / quantum runtime contracts** next.

## GPC-10 result

C220 selected **one explicit heterogeneous runtime envelope** over separate GPU/quantum languages, implicit auto-offload, or opaque device magic. The boundary reuses the existing semantic concepts: execution domain, explicit capability ownership/transfer, ownership mode, effects and typed payload.

The deterministic GPU reference adapter matches an independent oracle on **12 scalar cases**. The exact one-qubit quantum reference contract matches **8 finite X/H/probability cases**, forbids qubit cloning, requires `take` transfer, and consumes a basis-state qubit on measurement. A second GPU adapter consumes the same request envelope and matches the reference adapter on 4 bounded replaceability cases.

This gate proves the **runtime contract**, not physical GPU/QPU hardware equivalence or acceleration. Vendor drivers, device memory, multi-qubit entanglement/noise, NPU support and physical-device benchmarking remain future adapter work.

General-Purpose Core R1 is now **10 / 10 = 100%**. C220 selects **value records + collections** as the next production-foundation direction; no Production Core R2 percentage is assigned until its finite gate set is separately frozen.
