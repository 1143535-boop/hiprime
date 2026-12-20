# Compiler Core + Language Roadmap

## Закон проекта

**Простой surface, строгий semantic core, заменяемые backends.**

## Analyzer R1 — scopes + symbols — VALID

`SCOPE_GRAPH_SUBSET_R1`: lexical scopes, declarations, shadowing, import dependency symbols, unresolved names, name-level overload sets для заявленного Swift/C++/Go/TypeScript subset.

## Analyzer R2 — constraint types — VALID

`TYPE_CONSTRAINT_SUBSET_R1`: primitive/literal constraints, simple initializer/return checks, calls и finite type-directed overload ranking.

## Analyzer R3 — ownership + effects — VALID

`OWNERSHIP_CORE_SUBSET_R1`: `read | mut | take`, move/reinit, shared vs exclusive borrow, mutation permission, non-escapable borrow.

`EFFECT_CAPABILITY_SUBSET_R1`: fixed-point `async/io/throw/nondeterministic`, explicit authority capabilities и explicit `cpu/gpu/quantum` transfer boundaries.

## Analyzer R4 — CFG/SSA + executable backend — VALID

`CFG_SSA_SUBSET_R1` + `PORTABLE_C_BACKEND_SUBSET_R1`: bounded typed Semantic IR lowers through verified CFG/SSA to real C11 executables with observable differential checks.

PRIME C217: `r_compiler_grade_language_understanding=PROVED` for the declared finite contracts.

## Language R1 — semantic freeze — PROVED / FROZEN

`LANGUAGE_SEMANTIC_CONTRACT_R1` freezes 18 analyzer-checkable laws before final syntax:

```text
Values/types        static, value-first, immutable-default, Option<T>
Ownership           read | mut | take
Effects             pure-default, typed propagation
Capabilities        explicit authority, separate from effects
Errors              typed throw:E + explicit handling
Concurrency         structured, isolated shared mutation
Domains             cpu | gpu | quantum, explicit transfer
Generics            parametric constraints
Modules             explicit import/export, private-default
Backends            semantics-preserving replaceable lowerings
```

Bounded PRIME C220 selection is run independently for 8 design problems. It is a project-constrained Pareto selection, **not** a global optimum proof.

## Language R2 — OWN_LANGUAGE_FRONTEND_R1 — PROVED

Real lexer/token stream + recursive-descent parser + AST. Five bounded C220 syntax groups select braces, immutable-default bindings with explicit `mut`, implicit `read` plus `mut/take`, keyword `with/requires/on` clauses, and newline with optional semicolon. Supported source lowers deterministically into the verified Typed Semantic IR/CFG subset; unsupported semantics cannot silently pass.

## Language R3 — OWN_LANGUAGE_END_TO_END_R1 — PROVED

Own-language source now compiles through Typed Semantic IR, verified CFG/SSA and the portable C11 backend to real executables. An independent AST source evaluator, Semantic IR interpreter, CFG interpreter and compiled binary agree on 20 bounded source cases; two host C toolchains execute 40 runs with zero mismatches. Ownership parameter metadata is preserved through backend annotations and deliberate lowering corruption is detected.

This closes the **first compilable own-language MVP 10/10**, not the full production language.

## Post-MVP — General-Purpose Core R1

The analyzer now defines a separate 10-gate post-MVP roadmap in `GENERAL_PURPOSE_CORE_ROADMAP_R1.*`. **GPC-01 typed calls + explicit modules is PROVED**. **GPC-02 loops + block-local lifetimes is PROVED**. **GPC-03 closed algebraic data + `Option<T>` + exhaustive `match` is PROVED**. **GPC-04 constrained generic functions is PROVED**: inline capability constraints, argument inference, generic Option algorithms and monomorphized linked C11 execution without runtime generic dispatch. Current counter: **10/10 = 100%**.

**GPC-05 typed errors + deterministic cleanup is PROVED**: one typed `throw:E` boundary is lowered to a hidden `Outcome<Success,E>` tagged sum, `attempt` exposes that outcome for the existing exhaustive `match`, and no stack-unwind exception runtime is present in the proved backend. Reverse lexical cleanup schedules for owned locals are independently derived from AST and Semantic IR and preserved into backend metadata; custom destructors remain deferred.

GPC-06 structured concurrency is now PROVED on its finite contract: explicit spawn/await/cancel, non-escaping task handles, copied read-only primitive arguments, typed-error Outcome transport and a native C11 thread backend.

**GPC-07 FFI + ABI + explicit scalar layout is PROVED** on its finite contract: explicit `extern c` declarations, exact signed `Int` ↔ `int64_t` by-value ABI, direct caller-side `requires unsafe`, generated foreign prototypes and native linking across two host C toolchains. Pointers, aggregates, callbacks, varargs and ownership transfer remain deferred. **GPC-08 portable WebAssembly backend is PROVED** on a finite freestanding contract: independent CFG/SSA → LLVM IR → wasm32 lowering, zero host imports, and cross-backend semantic equivalence. GPC-09 is now PROVED on its bounded verified-optimizer contract; C220 now selects **GPC-10 GPU / quantum runtime contracts** next. This remains a bounded project-priority selection, not a global optimum proof.

## Later work / remaining GPC gates

- complete parametric generic implementation;
- complete module/export resolver;
- generic/recursive ADTs and richer wildcard/or/nested pattern matching;
- closure capture and lifetime relations;
- optimizer correctness;
- native ABI completeness;
- Wasm/GPU/NPU/quantum executable backend equivalence;
- richer error handlers/effect polymorphism.

## Запреты

- Не выдавать finite subset за standards-complete implementation.
- Не смешивать effects, authority capabilities и execution domains.
- Не считать unsupported construct успешным из-за отсутствия diagnostic.
- Не смешивать correctness proof и optimization.
- Не называть C220 bounded selection доказательством глобально оптимального языка.
- Не менять замороженную семантику через синтаксис без новой canonical decision/revision.

## Revision 20 checkpoint

General-Purpose Core R1 is complete at **10/10** after GPC-10 heterogeneous runtime contracts. The next analyzer-selected production-foundation direction is value records + collections. A new R2 counter is intentionally deferred until an explicit finite gate set is canonically frozen.

## Production Core R2 — ACTIVE (Revision 21)

Finite analyzer-defined roadmap is frozen in `PRODUCTION_CORE_R2_ROADMAP_R1.*`.

- PCR2-01 value records + fixed inline arrays — **PROVED**
- PCR2-02 slices + dynamic collections + allocator — **PROVED**
- PCR2-03 UTF-8 text + bytes — **PROVED**
- PCR2-04 deterministic resource finalizers + I/O — **PROVED**
- PCR2-05 iterators + `for` + collection algorithms — OPEN
- PCR2-06 package/build + incremental compilation — OPEN
- PCR2-07 diagnostics/debug metadata/tooling — OPEN
- PCR2-08 cross-platform hardening/fuzzing/compatibility — OPEN

Current Production Core R2 counter: **4/8 = 50%**. PCR2-05 is in progress: 05A is PROVED; 05B/05C remain.

### Revision 22 micro-cycle
PCR2-02A PROVED: owned Vec + allocator contract. PCR2-02 not closed. Next: PCR2-02B borrowed Slice aliasing/invalidation.

### Revision 23
PCR2-02B borrowed Slice aliasing/invalidation partial subgate PROVED; PCR2-02C remains.


### Revision 24
PCR2-02C source/end-to-end Vec/Slice integration PROVED; combined PCR2-02 is now PROVED. R2 advances to **2/8 = 25%**. Next short cycle: PCR2-03A byte/UTF-8 value and indexing laws.

### Revision 26
PCR2-03B source/end-to-end Text/Bytes integration is PROVED; combined PCR2-03 is now PROVED. Text literals are validated UTF-8 values, raw bytes use `Bytes(...)`, indexing semantics stay explicit, and `Text.fromBytes(Bytes) -> Option<Text>` performs strict validation. 20 bounded source cases × 2 native toolchains = 40 executions with zero four-layer mismatches. R2 advances to **3/8 = 37.5%**. Next analyzer-selected gate: PCR2-04 resource finalizers + I/O, to be split into short proof cycles before implementation.


Revision 27: PCR2-04A deterministic owned-resource finalization PROVED. PCR2-04 remains open; next short cycle PCR2-04B minimal File I/O + typed errors/effects.


### Revision 29
PCR2-04C source → native File I/O integration is PROVED; combined PCR2-04 is now PROVED. Automatic lexical File cleanup reaches generated `fclose`, typed FileError paths and authority requirements remain explicit, and 10 native runs across two toolchains match AST/Semantic IR/CFG. R2 advances to **4/8 = 50%**. Next short cycle: PCR2-05A iterator law + explicit/manual `next()`; `for` remains deferred.


### Revision 30
PCR2-05A iterator semantic law + explicit/manual `next()` is PROVED. C220 selects a borrowed read-iterator returning explicit Option-like `some/none`; active iteration reuses PCR2-02 shared-borrow rules, exhaustion releases the borrow, and 340 independent bounded state-machine traces have zero mismatches. PCR2-05 remains OPEN, so R2 stays **4/8 = 50%**. Next short cycle: PCR2-05B `for` syntax sugar lowering to the exact proved `next()` law.
