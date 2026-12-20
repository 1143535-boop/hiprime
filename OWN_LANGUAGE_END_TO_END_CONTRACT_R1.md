# OWN_LANGUAGE_END_TO_END_R1

Status: **PROVED** for the explicitly bounded executable MVP subset.

## Purpose

Close the first own-language executable gate without expanding proof claims beyond the already verified compiler core.

```text
Own-language source
  -> lexer/parser/AST
  -> Typed Semantic IR
  -> verified CFG/SSA
  -> portable C11 backend
  -> clang/cc
  -> real process executable
```

Observable results are checked four ways: an independent source-AST interpreter, the Typed Semantic IR interpreter, the CFG interpreter, and the compiled executable.

## Executable proof subset

R1 accepts exactly one function and proves host-CPU, pure synchronous execution for `Int`, `Bool`, and `Void` over the acyclic arithmetic/equality/branch subset already covered by `CFG_SSA_SUBSET_R1` and `PORTABLE_C_BACKEND_SUBSET_R1`.

Parameter ownership modes `read | mut | take` are preserved as metadata through Semantic IR, CFG value metadata, and the backend annotation manifest. The R1 process ABI does not claim runtime enforcement of full lifetime semantics; those rules remain the responsibility of the verified ownership semantic layer.

## Explicit boundaries

The following may parse or exist in the frozen language semantic contract but are **not executable under this R1 backend proof**:

- runtime `async`/I/O/typed-effect execution;
- runtime capability providers;
- `gpu` or `quantum` execution domains;
- cross-file import/link resolution;
- generics, function calls, loops, branch-local lifetime lowering;
- `String` and other types outside the current portable C ABI;
- signed-overflow equivalence outside bounded validation inputs.

These cases must return `unsupported`; they may not silently count as successful compilation.

## Evidence

- 5 executable own-language source fixtures.
- 20 bounded source input cases.
- 2 independent host C toolchains (`clang`, `cc`) when available in the validation environment.
- 40 real compiled process executions in the canonical validation run.
- 0 four-way observable result mismatches.
- ownership parameter metadata preserved source -> Semantic IR -> CFG -> backend manifest.
- 5 runtime-boundary rejection fixtures.
- deliberate source-to-Semantic-IR corruption detected by an independent AST oracle.
- `compiler-lab own-compile` materializes a real executable (and optionally emitted C) from accepted R1 source.

PRIME C217 claim: `r_own_language_end_to_end_r1=PROVED` only when every dependency and every R1 evidence node is valid.

Authority effect: **NONE**. PRIME snapshots are imported read-only from `compiler_lab/vendor/`.
