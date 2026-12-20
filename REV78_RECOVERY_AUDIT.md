# REV78 — recovery of outstanding work

Base: exact PRIME_REV77_CANON_LOCAL.zip, SHA-256 verified against its prior validation report. No original missing chat-only changes are reconstructed or claimed.

## Implemented in compiler sources

- `compiler_lab/pcr2_05c_collection_algorithms.py`: scalar comparison lowering for local Vec sum/count in if, scalar call arguments, declarations, assignments and returns. Preserve lexical borrow checks and left-to-right materialization; no while-condition hoisting.
- `compiler_lab/c11_checked_int.py`, `own_language_program.py`, `own_language_e2e.py`, `cfg_ssa.py`: validate Int parameters at all six executable reference entry paths; reject non-int and bool as Int, overflow beyond signed 64 bits. Other argument types and exact math libraries unchanged.
- Reproduced on REV77: `if xs.sum()>4` rejected with MODULE_NOT_IMPORTED/TYPE_MISMATCH; identity function returned 9223372036854775808 in all three linked reference evaluators. REV78 fixes both.
- Evidence: 43 targeted and 17 adjacent tests passed; new native C11 comparison examples exercised by tests/test_rev78_recovered_boundaries.py. Exact REV77 regression 395/395 retained with hash binding in examples/rev77_exact_archive_validation.json.

## Outstanding / scope boundaries

| Item | Status | Source / action |
|---|---|---|
| REV54 analyzer core root | Source exists; fresh root replay pending | REV54_CORE_CHAIN.md, self_audit.py, test_rev54_core_chain.py; two negative regression tests are not root proof |
| REV55 vendor benchmarks | Bounded wrapper only | Direct vendor scripts under -OO not certified; original vendor files preserved |
| REV56/57 mathematical complexity | Finite checks only | No universal bit complexity or memory bound |
| REV58–64 translation, binary, signature, installation | Finite evidence | Publisher production signature, hermetic build, restored persistent state and general equivalence not proven |
| REV65–74 application fixes | Existing sources and tests retained | Exact REV77 suite passed; do not treat as unrestricted coverage |
| REV75–78 collection expressions | Partially implemented | While re-evaluation, arbitrary imported/generic/effectful/affine arguments, other expression contexts remain |
| General Python API inputs | Partial | Int scalar parameter bounds fixed; aggregate/Bool APIs not comprehensively validated |
| R3 | Six finite gates retained | No universal proof, general native mathematical/quantum API or physical device equivalence |
| Platform and release | Open | Exact REV78 full regression, author acceptance, licensing, signing, public distribution; Windows/macOS unverified |

The full historical `not_yet_verified` and `known_gaps` arrays are preserved in CANON/CURRENT_STATE.json. Some entries reflect outdated milestones; they are not automatically closed or asserted as current defects. All list-valued evidence paths in CANON/OPEN_BLOCKERS.json existed at audit time. Historical original REV31–39 and unsaved chat-only patches cannot be recovered from this archive alone.
