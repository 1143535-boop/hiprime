# REV90 — weak spots closed with the author's cube principles (division, bitwise, speed, closure)

Base: REV89 (this audit). Language semantics are extended, nothing removed.

| # | Weak spot (audit) | Principle from the author's work | REV90 change | Evidence |
|---|---|---|---|---|
| 1 | No `/` and `%` | — (required base) | Truncating Int64 `/`, `%` (C11/Rust rounding). `x/0`, `x%0` trap `DIV_ZERO`; `INT64_MIN/-1`, `INT64_MIN%-1` trap `INT64_OVERFLOW` (as Rust), never C UB. Optimizer never folds or deletes a trapping division. | `tests/test_rev90_div_bitwise.py` (14 edge cases × AST/IR/CFG/opt-CFG/C11/opt-C11) |
| 2 | No bit operations | Hypercube addresses: vertex = bitmask, neighbour = XOR one bit, Hamming = popcount(x^y) (CUBE.PRIME) | `&`, `|`, `^` on Int; precedence Rust-like (bitwise above comparison). | same tests + `examples/rev90_apps/cube.prime` |
| 3 | Hypercube math only in Python | Resonance: level n+1 = Kronecker sum of level n (CUBE.RESONANCE) | Walsh–Hadamard and Möbius as butterflies written in PRIME; `popcount`, `hamming`. | equal to `research_math.walsh/mobius` |
| 4 | Native code 4–5× slower than C (-O0) | — | CLI `own-program-compile` builds -O2 by default; `--debug` = REV88 -O0; `--release` kept. Python build APIs keep -O0 default (evidence paths unchanged). Traps identical in both modes (fuzz compares -O0/-O2). | sieve 2·10⁷: 0.12 s (C -O2 0.13, Rust -O3 0.14) |
| 5 | Compile time superlinear | G2 closure: compute only Cl(R+e), what the consumer needs (PRIME.CLOSURE) | `verify_cfg_ssa(..., include_maps=False)` for internal callers skips the O(n²) sorted dominator/edge maps; public report unchanged. Plus REV89 CHK dominators. | 1600 `if`: 10.0 s → 0.37 s; 1600 loops: 12.3 s → 1.0 s |
| 6 | `v.sum()` inside new operators broke | — (found by fuzz) | `pcr2_05c_collection_algorithms` traverses the new operators. | fuzz 0 rejects |

| 7 | No shifts | — | `<<`, `>>` (Rust semantics: amount 0..63 else `SHIFT_RANGE`; `<<` wraps through uint64, `>>` arithmetic, no C UB). Type parser splits `>>` when closing generics (`Option<Option<Int>>`), as C++11/Rust. | 10 shift edge cases × 7 executors; fuzz 0 mismatches |
| 8 | Wasm lacked the new ops | — | wasm32 lowering for `/ % & | ^ << >>` with the same traps. | all 24 edge cases equal to native in Node (Homebrew LLVM clang + lld) |
| 9 | Release naming | — | Installer also creates `hiprime` launcher; LICENSE (MIT code / CC BY 4.0 texts), README.md, AUDIT_REV88_RU.md. | clean install test |

Not done (honest): no floats, legacy single-file `own-compile` (R1 backend) and finite proof kernel do not accept the new ops. `a // b` remains a comment.
