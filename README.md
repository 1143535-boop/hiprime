# HiPrime — PRIME language prototype (research preview)

**Author:** Pavlo Hinkulov · **DOI:** [10.5281/zenodo.25465690](https://doi.org/10.5281/zenodo.25465690) · **Version:** 0.1.0rc3.dev37 (canon REV90) · **License:** MIT (code), CC BY 4.0 (texts)

HiPrime is a small statically typed, Rust-like systems language with a compiler written in Python that emits C11 (and a bounded wasm32 path). It is a **prototype**: a finite, carefully checked core, not a general-purpose language yet.

## What is in it

- `fn`, modules/imports/exports, immutable-by-default bindings, `while`/`for`, `if`, closed sum types with exhaustive `match`, `Option<T>`, constrained generics (`Value`, `Eq`, `Order`, `Number`, monomorphized).
- Ownership with one model: `read` (default), `mut` (exclusive), `take` (move). Use-after-move, mut/mut and read/mut aliasing, mutation during iteration or under a live slice are rejected at compile time.
- Typed effects and capabilities: `with throw E`, `attempt` + `match ok/err`; structured `spawn`/`await`; typed local `File` I/O.
- Checked Int64: `+ - *` trap `INT64_OVERFLOW`; `/ %` truncate (C/Rust) and trap `DIV_ZERO` and `INT64_MIN/-1`; `& | ^`; `<< >>` with shift amount 0..63 (else `SHIFT_RANGE`); bounds-checked `Vec<Int>` (`INDEX_ERROR`).
- Four independent executors — AST, Semantic IR, CFG/SSA and native C11 (plus optimized CFG and wasm32) — are used as oracles against each other.
- Hypercube library written in HiPrime (`examples/rev90_apps/cube.prime`): popcount, Hamming distance, Walsh–Hadamard and Möbius butterflies, checked against the reference implementation in `compiler_lab/research_math.py`.

## Install and run (Linux x86_64 or macOS, Python 3.12+, a C11 compiler)

```sh
python3.12 install_prime.py --prefix "$HOME/hiprime"
export PATH="$HOME/hiprime/bin:$PATH"
hiprime --version
cp examples/rev87_apps/*.prime /tmp/ && cd /tmp
hiprime own-program-compile stock.prime warehouse.prime --entry warehouse.main --exe warehouse --compiler cc --out build.json
./warehouse 12        # RESULT:I:450
```

Native builds use `-O2` by default (`--debug` gives `-O0`). On a 2·10⁷ sieve this runs at C/Rust speed (0.12 s vs C -O2 0.13 s, Rust -O3 0.14 s, Apple M-series). wasm32 needs LLVM clang and `wasm-ld` (e.g. Homebrew `llvm` + `lld`) and Node.js. Signed-release checks need the optional `cryptography` package.

## Honest limits

- No floating point, no general strings/text processing beyond a bounded UTF-8 `Text`/`Bytes`, collections are essentially `Vec<Int>`, one generic parameter, one payload per variant.
- `on gpu` / `on quantum` are a contract model with a one-qubit reference adapter; they do not execute on devices.
- "PROVED" in this repository means a finite contract passed deterministic checks. It is **not** a machine-checked proof of compiler correctness (unlike, e.g., projects that prove x86 output against contracts).
- Full regression of REV90 was run on macOS; Linux regression of REV90 is pending. Remaining macOS failures are environment-only (Swift/TypeScript reference compilers, GCC/Clang binary identity).

## History

The design canon dates from October 2026 (`COMPILER_LAB_CANON_REV30`, 15–16 Oct 2026, SHA-256 `63283116ffe01addd0395b2804b4c8873a5d4b72fb6642c9b920101375cf79f1`). Every revision is recorded append-only in `CANON/REVISION_LOG.jsonl`. HiPrime was developed independently.

## Credits

Author and copyright holder: **Pavlo Hinkulov**. Development assisted by AI tools: GPT / Codex (OpenAI) — compiler canon since October 2026; Claude (Anthropic) — independent audit and REV89–REV90 (macOS build, optimizer trap fix, release mode, dominator complexity, division/bitwise/shift operators, hypercube library), December 2026. AI assistants are tools, not authors.

Audit report: `AUDIT_REV88_RU.md` (Russian).
