# PCR2-07B — reconstructed C11 function/CFG source debug mapping

**Provenance:** new independent reconstruction from verified RECON REV39; not original historical REV40.

## Interface

`python -m compiler_lab.cli own-debug-map app.prime lib.prime --entry app.main --emit-c app.c --out debug-map.json`

Produces `PRIME_C11_FUNCTION_DEBUG_MAP_R1` JSON with `accepted`, `complete`, `generated_c_sha256`, and a function list. For each emitted (unoptimized) C11 function: canonical Prime name, exact source file and content SHA-256, token-confirmed `fn name` span (1-based, end-exclusive), exact C symbol and C function-definition line, and precise generated CFG block labels/lines. `--emit-c` optionally writes the matching C source; it does not compile or emit an executable. The C-line mapping is valid only when bytes match `generated_c_sha256`.

For compilation failure, no fake C/debug artifact is created and ordinary 07A diagnostics are returned. When symbol/source matching is ambiguous, fields become null and `complete=false`. No existing `ProgramReport`, C11 backend, package build or compiler API is changed.

## Scope boundary

This is a finite **function and CFG-block debug metadata interface**, not statement/expression line mapping, DWARF/PDB, native step-through debugger, LSP, optimized C11 map, Wasm map, complete FFI ABI/source-map solution or independent Windows proof. The combined R2 PCR2-07 gate is closed **only** for the stated finite A/B subgates.

Evidence: `tests/test_pcr2_07b_debug_metadata_recovered.py`, `compiler_lab/pcr2_07b_validation.py`, `examples/pcr2_07b_recovery_evidence_r1.json`.
