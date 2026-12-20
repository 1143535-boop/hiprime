# REV89 — independent audit fixes (macOS native build, optimizer trap preservation, installer message)

Base: exact REV88 archive, SHA-256 0fd8c448d877e3dde26782b47cb1165366a945d9e0fd595ecc7e18d2d322536c. Audit by Claude (Anthropic) for the author, 2026-12-20.

1. **Native C11 on macOS.** REV88 always emitted `#include <threads.h>`; Apple libc has no C11 threads, so every native build failed on macOS (172 regression failures on macOS 26 / Apple clang 21). REV89 `_threads_include_lines()`: off macOS the emitted text is byte-identical to REV88; on macOS the real header is used if present, otherwise a pthread shim for the two calls used (`thrd_create`, `thrd_join`).
2. **Optimizer removed overflow traps (critical).** `optimizer.py` listed checked `add/sub/mul` as pure, so dead-code elimination deleted unused arithmetic that traps with `INT64_OVERFLOW` in AST, Semantic IR, CFG and unoptimized C11. Repro: `unused:Int = x * x; return 1` with x=4294967296 → unoptimized trap, `--optimize` returned 1. REV89 adds `TRAPPING_OPS`: unfolded checked arithmetic is never dead-eliminated. Constant folding (which already refuses overflowing results) and x+0/x*1/x*0 identities are unchanged.
3. **Installer.** Apple Command Line Tools Python 3.9 cannot create copy-venvs; the installer printed a raw traceback. Now a clear error advising Python 3.12+. Partial directories were and are removed.

No language semantics, API signatures, analyzers, libraries or existing algorithms removed. Evidence: differential fuzz (AST/Semantic/CFG/C11 -O0/-O2/optimized CFG/optimized C11) and macOS regression in the audit folder. Linux was not re-run by the auditor.

## Additions after first REV89 snapshot (same revision, before packaging)

4. **macOS shim only when tasks are used.** `_threads_include_lines(uses_tasks)`: macOS programs without `spawn` get no thread header (keeps GPC-04 "no `(*`" and PCR2-01 "no hidden heap" text checks valid). **Validation change disclosed:** `gpc06_validation.py` isolation check forbade any `pthread_` text; it now forbids locking primitives (`pthread_mutex/rwlock/cond/spin/barrier`, `mtx_`) and allows the shim's `pthread_create/join`. Non-macOS output is unchanged, so the check is equivalent there.
5. **Opt-in `--release` (C11 `-O2`)** for `own-program-compile` (with or without `--optimize`); default stays `-O0`, so all existing evidence paths and binary identity are unchanged. Sieve to 2·10⁷ on Apple M-series: PRIME -O0 0.58 s, PRIME --release 0.12–0.13 s, C -O2 (int64) 0.13 s, Rust -O3 0.14 s, Rust -O3 with overflow checks 0.15 s. Overflow and bounds traps are kept in release.
6. **Dominator complexity.** `cfg_ssa.compute_dominators` iterated full sets in string order (~n^2.4; 1600 sequential `if`: 10 s). Now Cooper–Harvey–Kennedy idoms in reverse postorder, materialized to the same sets; exact REV88 iteration retained for graphs with unreachable predecessors. 3000 random CFGs: identical results to REV88. 1600 `if`: 0.8 s.
7. **Per-statement environment scan** for pending tasks now runs only before control flow (same diagnostic).

Known remaining: loops still compile superlinearly (whole-environment copy per loop in borrow checking, 1600 loops ≈ 2 s); no `/` or `%`; `-O2` not default.

macOS regression (auditor): all failures remaining are environment-only — absent `wasm-ld` (Wasm suites), absent Swift/TypeScript reference compilers (`test_effect_r1`, `test_scope_r1`, `test_type_r1`, `test_r0` probes, `test_language_semantics_r1`, `pcr2_08a` matrix), GCC/Clang binary identity (`gcc` is Apple clang).
