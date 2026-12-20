# PCR2-06A: local package DAG and whole-program build cache — reconstruction

**Status:** verified in the explicitly bounded local test contract below. **Not the unavailable historical REV33.**

## Additive entry points

- `compiler_lab.package_build.resolve_local_package(manifest: Path) -> PackageGraph`
- `compiler_lab.package_build.build_local_package(manifest: Path, output: Path, *, compiler: str | None = None, emit_c: Path | None = None, cache_dir: Path | None = None) -> dict`
- CLI `python -m compiler_lab.cli own-package-build prime-package.json --exe ./app [--compiler clang] [--emit-c ./app.c] [--cache-dir ./cache] [--out ./report.json]`

The original `own-program-compile`, `build_own_program_executable`, typed multi-module frontend, CFG, C11 generation, and all old execution paths are preserved. No new language syntax or FFI is introduced.

## Manifest contract

UTF-8 JSON, example:

```json
{
  "schema": "PRIME_LOCAL_PACKAGE_R1",
  "entry": "app.main",
  "modules": {
    "app": "src/app.prime",
    "lib": "src/lib.prime"
  }
}
```

Paths are relative to the manifest directory; absolute paths, `..` path traversal, and symlinks resolving outside the package are rejected. Each listed file declares exactly its mapped module name. Imports must resolve within the manifest; all modules are parsed, the DAG is sorted deterministically with dependencies first, and import cycles are rejected with an explicit cycle path. Missing entry modules and duplicate files are rejected.

## Cache contract

Cache key is SHA-256 of canonical JSON containing: entry, declared paths, sorted imports, SHA-256 of every source file, SHA-256 and path of the resolved host C compiler, fingerprint of every `compiler_lab/*.py` file, Python version, OS/platform and machine. Inputs are hashed after reading from disk once; the program is then compiled from those in-memory bytes. Cache stores `program.out`, generated `program.c`, and a checksummed manifest; checksums are verified on every reuse. Corrupted artifacts are rebuilt. Output copies are placed by same-directory atomic file replacement.

`changed_modules` is the difference from the previous successful package snapshot and `affected_modules` is the reverse transitive dependency closure for **reporting only**. PCR2-06A **does not** compile module `.o` files separately, does not skip semantic validation on a whole-program cache miss, and does not provide parallel writer safety, ABI invalidation independent of source hashing, cross-OS binary identity, registry resolution or an external package manager. These belong to later contracts.

Deterministic content/C11 output across independent directories is tested for the same source and toolchain. Cache hits avoid the compiler invocation; the tested behavior does not imply identical native binaries across platforms. The host C toolchain remains required even for cache lookup, because its fingerprint is part of the key.

## Validation (2026-12-13)

- 14 targeted pytest: PCR2-06A (6), PCR2-05C (5), and GPC-01 (3) — PASS.
- Native executable comparison with `RESULT:I:12`, cache hit, then `RESULT:I:13` after dependency edit — PASS.
- Same cache key and C output across independently located equivalent packages — PASS.
- Missing import, cycle, name mismatch, traversal, corrupted executable and unchanged old build API — PASS.
- The complete historical REV33–REV39 source artifacts have not been independently recovered or tested.

This is a finite integration contract only, not an assertion of industrial package-manager completeness or full R2 readiness. Production Core R2 remains **5/8 (62.5%)** until the combined PCR2-06 gate is closed.
