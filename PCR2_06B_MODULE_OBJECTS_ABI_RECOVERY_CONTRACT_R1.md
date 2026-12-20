# PCR2-06B — isolated C11 module objects and public ABI invalidation

**Status:** finite reconstructed contract proved by native checks and the local C220/C217 evidence receiver; **not** the missing historical REV34.

## Opt-in interface

- Python: `compiler_lab.module_objects.build_local_package_incremental(manifest, output, *, compiler=None, emit_c=None, cache_dir=None) -> dict`.
- CLI: `python -m compiler_lab.cli own-package-build prime-package.json --exe ./app --incremental [--compiler clang] [--cache-dir ./cache] [--emit-c ./whole-program.c]`.
- The original `build_local_package(...)`, original `own-package-build` command without `--incremental`, and `build_own_program_executable` remain unchanged.

## Finite permitted subset

Source modules and import graph use the same `PRIME_LOCAL_PACKAGE_R1` manifest and the same deterministic DAG resolver as PCR2-06A. This opt-in path supports **only C11 scalar Int/Bool/Void CPU functions**, their calls, primitive arithmetic, comparisons, CFG phi, `while` and branching. No FFI, generic templates, structured tasks, non-scalar records/Vec/Slice/Text/Bytes/Files, external registries or cross-machine binary reproducibility is claimed. On unsupported but otherwise valid programs it returns `incremental_unsupported` and the old package builder can be used instead.

Each build **reruns the complete existing `compile_own_program`** on all sources before any object reuse. The existing CFG verification and semantic errors are not bypassed by cache hits. Validated CFG functions are emitted through the unchanged C11 instruction emitter; `static` is removed only from the opt-in module-level function definitions, and calls are given C11 `extern` prototypes. The generated `main` wrapper is extracted from the existing accepted program artifact. All modules have independent object files; a separate entry-wrapper object is linked with them. `--emit-c` continues to provide the original monolithic C11 diagnostic source, not a reconstruction of linked per-module text.

## Object-cache key and invalidation

SHA-256 key includes the module name, **its complete source bytes**, its own exported scalar signatures (return, ordered parameter types/modes, effects/capabilities/domain), directly imported modules' exported ABI hashes, the exact emitted C source, the host C compiler file hash/path, Python/backend hashes, machine/platform and C11 flags. Cached objects have an independently checked SHA-256 metadata record, and any missing/corrupt object/metadata is rebuilt. Cache is sequential (no concurrent writers/locking claim) and located under `module-objects-r1/` within the specified cache root.

An implementation-only change in `lib` recompiles `lib.o` but **reuses** unchanged caller `app.o` and relinks. A public API change in `lib` conservatively recompiles imported caller objects even when they do not call the newly added export. Unrelated modules are not included in caller prototypes; changes to their exports do not invalidate independent cached objects. The executable is **relinked on every successful incremental build**. Reproducible *cache keys* on one verified toolchain do not establish bit-for-bit reproducible binaries on different systems.

Failure cases produce structured `ok:false` errors. A failed parse, typecheck, object compilation or linking does not publish an executable or a new successful-build snapshot. Existing output from an earlier successful build is not removed on failure.

## Verified scope — 2026-12-13

- Nine dedicated object-cache pytest cases passed on the available native C11 toolchain: cold/warm, body change reuse, public ABI invalidation, corrupted object recovery, failed typecheck retaining old executable, unsupported collection preserving old builder, opt-in/legacy CLI, stable module keys in independent directories, unrelated-module isolation.
- Read-only local C220 selected `H_MODULE_OBJECTS_PUBLIC_ABI` within the explicitly ranked finite hypothesis set; local C217 returned `PROVED` for six factual bounded replay witnesses, see `examples/pcr2_06b_recovery_evidence_r1.json`.
- The complete PCR2-06 parent gate remains **OPEN**; subgates PCR2-06C..06F, concurrency/reproducibility hardening and broader language support are not asserted.
- Production Core R2 remains **5/8 (62.5%)**. Historical REV34 through REV39 source archives were not recovered.
