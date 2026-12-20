# PCR2-06C — deterministic C11 public headers and backward ABI baseline

**Status:** finite `PROVED` in the reconstructed branch, not the original historical REV35 source. Parent PCR2-06 remains OPEN and Production Core R2 stays **5/8 (62.5%)**.

## Additive opt-in surface

- Python: `compiler_lab.module_objects.build_local_package_incremental(manifest, output, *, compiler=None, emit_c=None, cache_dir=None, abi_dir=None, abi_baseline=None)`; existing positional/keyword inputs and old return keys are retained.
- CLI: `own-package-build prime-package.json --exe app.out --incremental [--abi-dir ./abi] [--abi-baseline ./old/prime-abi.json]`.
- Existing `own-package-build` without `--incremental` is unchanged. The two ABI flags require `--incremental`.
- When supplied, `--abi-dir` writes `prime-abi.json` and one `<module>.h` file per module under `modules/`. Without the flag no ABI files are written. Report includes `abi_contract` and, when requested, `abi_manifest`.

## Binary interface and header consistency

The compiler checks and emits a finite **same-toolchain C11 scalar interface**: Prime `Int` -> C `int64_t`, Prime `Bool` -> C `int`, Prime `Void` -> C `void`; all functions are CPU-only and non-generic. Each exported signature records canonical name, generated C symbol, ordered scalar parameter types and borrow modes, return type, declared effects, capabilities and domain. Parameter *names* are not part of this ABI contract. A deterministic C header exposes `extern` prototypes and includes `<stdint.h>` and a 64-bit assertion. The actual generated C translation unit also contains the matching own and directly imported public header declarations so a native C11 compiler checks the public prototypes against function definitions/calls. The existing CFG function emitter is reused without modification.

The manifest schema is `PRIME_SCALAR_C11_PUBLIC_ABI_R1`. It records the existing public ABI hash and the SHA-256 of each exact header. Identical semantic interfaces produce identical header and manifest bytes, irrespective of the local package directory. The old object-cache key still includes direct-imported public ABI hashes and the exact generated C source. Header/manifest generation detects duplicate exported C symbol names (`abi_symbol_collision`) before emitting objects.

An optional `abi_baseline` must be a readable JSON manifest of this schema. Every previous module/export must remain present with an *exact* signature and C symbol; additive exports/modules are accepted. A changed or removed export produces `abi_incompatible` with explicit affected symbols and **does not overwrite an existing executable** because checking occurs before object/link publication. Invalid baseline JSON produces `abi_baseline_invalid`. This is a conservative **signature compatibility** law, not proof of semantic equivalence, C struct layout, cross-target ABI stability or external-library compatibility.

## Verification

- 6 PCR2-06C dedicated native pytest PASS: exported header consumed by an independently compiled C11 caller linked with `lib.o`; additive changes; changed/removed export rejections with existing executable untouched; malformed baseline; both old and opt-in CLI.
- 21 total scoped pytest PASS with 06A/B regressions; no existing frontend or legacy builder API removed.
- Local read-only C220 selected `H_EMITTED_C11_ABI_AND_BASELINE` from three finite hypotheses; C217 returned `PROVED` on six bounded replay checks (`examples/pcr2_06c_recovery_evidence_r1.json`). This is not a general theorem.

## Open boundaries

No non-scalar types, arbitrary FFI, virtual dispatch, generic ABI, native Windows, cross-compiler headers or bit-identical native binaries. No locking of concurrent cache writers, atomic multi-file publication for ABI directory plus executable, or guarantees of baseline provenance. No incremental *frontend* cache; all modules are revalidated on every incremental call. **PCR2-06D..06F remain open.**
