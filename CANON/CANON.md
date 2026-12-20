# Language Project Canon — Revision 36 (reconstructed from verified REV30)

Portable, chat-independent state for **Language Program / Compiler Lab**. Prime remains read-only; local vendored C217/C220 snapshots are the only PRIME code executed. History files are append-only and `MANIFEST.json` provides SHA-256 transfer integrity.

## Counters

```text
Analyzer Core                    7 / 7 = 100%
First compilable language MVP  10 / 10 = 100%
General-Purpose Core R1        10 / 10 = 100%
Production Core R2              5 / 8 = 62.5%
```

## Revision 30 (preserved source)

PCR2-05A is **PROVED**. C220 selects one borrowed read-iterator law with explicit Option-like `next()`: active iteration is a shared read borrow, multiple read iterators may coexist, owner mutation/resize/move/destroy is blocked while active, first exhausted `next()` releases the borrow, repeated exhausted `next()` stays `none`, and early `release()` invalidates further `next()`. An independent state machine checked 340 bounded action traces with zero mismatches.

PCR2-05 remains OPEN; R2 4/8.

## Reconstruction revision 31 (2026-12-12)

Original historical REV31 is not available. Reconstructed PCR2-05B `for` from verified REV30; see `RECOVERY_PROVENANCE.md`, the added finite contract and tests. Existing `while` + `match` + `Option` CFG lowering is reused. Ten targeted pytest passed. Next PCR2-05C; R2 stays 4/8.

## Read order
1. `CANON/CURRENT_STATE.json`
2. `CANON/REVISION_LOG.jsonl`
3. `CANON/DECISIONS.jsonl`
4. `CANON/CLAIMS.jsonl`
5. `CANON/OPEN_BLOCKERS.json`
6. `PRODUCTION_CORE_R2_ROADMAP_R1.*`
7. `PCR2_05A_ITERATOR_SEMANTIC_LAW_MANUAL_NEXT_CONTRACT_R1.*`
8. Relevant implementation/tests/evidence only as needed

## Reconstruction revision 32 (2026-12-12)

Recovered 05C collection algorithms on reconstructed REV31: sum()/count() on local Vec<Int> lower to previously verified for/Option.next. Nine four-level accepted cases; 18 native C11 runs; 3 negative cases; 14 targeted pytest. Finite PCR2-05 gate closed; Production Core R2 **5/8 = 62.5%**. The original historical REV32 source archive remains unavailable. Next PCR2-06A.

## RECON revision 33 (2026-12-13)

Independent package DAG + whole-program cache PCR2-06A verified on reconstructed REV32. Finite contract only; 14 targeted pytest PASS. This does not reconstruct historical REV33 bytes. PCR2-06 OPEN; R2 stays 5/8. Next 06B per-module .o, ABI invalidation.

## RECON revision 34 (2026-12-13)

PCR2-06B finite scalar C11 module objects and public ABI invalidation PROVED via 9 dedicated native pytest and C220/C217 independent finite replay. New entry is `own-package-build --incremental`; the legacy path is unchanged. Module body edit relinks while preserving cached caller .o; imported exported ABI change recompiles the caller; damaged .o triggers rebuild. No general ABI/external FFI, concurrent writer safety or full 06 closure. Parent PCR2-06 OPEN, R2 5/8. Next 06C. Archive is RECON REV34, not original historical REV34.

## RECON revision 35 (2026-12-13)

PCR2-06C finite scalar C11 headers and JSON public ABI manifest verified with standalone C11 consumer/object linking and opt-in baseline checks. Six new and 15 earlier scoped pytest PASS; local C220/C217 finite replay PROVED. No original historical REV35 recovered. PCR2-06 remains OPEN, Production Core R2 5/8 = 62.5%. Next 06D: concurrent writer exclusion.

## RECON revision 36 (2026-12-13)

PCR2-06D finite POSIX OS-advisory writer lock across same-cache incremental build and snapshot; two-process native pytest and C220/C217 replay PROVED. No original historical REV36 restored; no Windows/network proof. PCR2-06 parent remains OPEN; R2 5/8. Next 06E toolchain pinning.

## RECON revision 37 (2026-12-13)

PCR2-06E finite same-host toolchain identity pin PROVED with opt-in `own-toolchain-pin` and `own-package-build --incremental --toolchain-pin`; native cold/warm, binary drift rejection, malformed profile and legacy regressions: 28 A-E pytest PASS; C220/C217 finite PROVED. Original historical REV37 unavailable; PCR2-06F and parent 06 OPEN; Production Core R2 stays 5/8. Next 06F local lockfile.

## RECON revision 38 (2026-12-13)

PCR2-06F finite same-host local package lockfile added, exact source/module/manifest/compiler/backend identity. Six new and 34 PCR2-06A-F native pytest PASS; read-only C220/C217 finite PROVED. Classic and incremental CLI preserved and lockfile optional. Parent PCR2-06 finite local PROVED; R2 = 6/8 (75%). Next PCR2-07A diagnostics. Original historical REV38 source still unavailable.

## RECON revision 39 (2026-12-14)

PCR2-07A structured diagnostic view PROVED in finite reconstructed subset. Lex/parser/import/unique identifier spans are exact 1-based end-exclusive; ambiguous semantic/type positions remain null. New `own-diagnostics` command is read-only, legacy `ProgramReport` format and native/Wasm backends are unchanged. Five dedicated and 20 total scoped tests PASS; C220/C217 finite PROVED. Parent PCR2-07 OPEN, next PCR2-07B debug metadata/tooling; R2 remains 6/8 (75%). This does not recover the historical REV39.

## RECON revision 40 (2026-12-14)

PCR2-07B source/function and CFG block to emitted unoptimized C11 line and SHA-256 metadata, optional C output through `own-debug-map`. Five new and 25 combined scoped pytest PASS including executable native C, read-only C220/C217 finite PROVED. Combined PCR2-07A/B closed only for explicit limited contract. R2 **7/8 = 87.5%**, next PCR2-08A hardening/fuzz/compatibility. No native DWARF, full source-level debugger, LSP, statement map, Wasm/optimized-map or original historical REV40 claim.

## RECON revision 41 (2026-12-18)

RECON REV41: finite PCR2-08A native/Wasm compatibility and bounded malformed-input validation; fixed parser recursion overflow, malformed manifest/lock JSON and optimized Wasm __multi3 link failure. 166 source scenarios, 36 malformed rejections, 80 backend executions, 96 helper pairs; 20 targeted pytest PASS, C220/C217 PROVED. R2 8/8 finite, release candidate remains OPEN.

Linux x86_64 GCC 14.2 and Clang 17 native C11, freestanding wasm32-unknown-unknown Clang 17 O0/O2 in Node 22.16, frozen scalar fixtures only; bounded seeded malformed-source/JSON tests and specific __multi3 helper. No Windows/macOS, unrestricted fuzz proof, arbitrary resource limits, full Wasm language, all optimized runtime helpers, or commercial-release claim.

Next: Release candidate: package the verified RECON REV41 compiler as an installable source distribution with precise prerequisites, CLI quickstart, clean-environment native/package/Wasm smoke checks and release notes. Do not claim Windows/macOS without execution evidence. Preserve existing APIs and history; no R2 gate remains open in the finite roadmap.

## RECON REV42 — Prime 0.1.0rc1 (2026-12-19)

RECON REV42 / Prime 0.1.0rc1: offline full-source installation into isolated no-pip venv, prime CLI launcher, quickstart and real installed native/package/diagnostic/Wasm smoke. 15 finite C220/C217 evidence conditions passed. Compiler and vendored analyzers byte-identical to RECON REV41. R2 8/8 unchanged. Local RC1 complete; public publication, licensing and author-side acceptance remain open.
See `RELEASE_RC1_RU.md` and `RELEASE_RC1_CLEAN_INSTALL_CONTRACT_R1.md`.


## RECON REV43 — Verified Core R3 (2026-12-19)

RECON REV43: begin Verified Core R3; additive finite scalar sidecar contracts, non-vacuous exhaustive checking, normalized predicate IR and exact counterexamples. Existing capability requires and compiler semantics unchanged. R3-01A PROVED only; six parent gates remain open. RC1 REV42 preserved. Development version 0.1.0rc2.dev1; no public publication.

Read `R3_01A_FINITE_CONTRACTS_R1.md`, `VERIFIED_CORE_R3_ROADMAP_R1.json` and `PRIME_TECHNICAL_POSITION_2026-12-19.md`. Next: R3-01B: compatible mathematical contract syntax/API and explicit checking semantics. Existing source capability requires must retain its meaning. Then R3-02 typed verification conditions with explicit overflow obligations.

## RECON REV44 — finite typed path obligations (2026-12-19)

RECON REV44: R3-01B compatible opt-in sidecar API and R3-02 finite typed path verification conditions PROVED in initial pure scalar loop-free fragment; explicit Int64 definedness, branch guards, typed returns and postconditions, exact source-bound plan replay, per-input result crosscheck. Parent R3-01/02 closed only for finite API/fragment; R3-03 independent proof kernel and R3-04/05/06 open. Development 0.1.0rc2.dev2; no publication.

Read `R3_01B_02_TYPED_PATH_VERIFICATION_R1.md`. R3 2/6 finite. Next: R3-03A: independently replayable proof language and small trusted checker for the finite scalar fragment; do not trust unvalidated plans or claim unbounded proof. Then R3-04 bounded lowering preservation.

## RECON REV45 — independent finite proof kernel (2026-12-19)

RECON REV45: R3-03A independent stdlib-only finite path certificate replay PROVED for externally trusted plan digest; complete admitted tuple coverage, exact typed rows, overflow/nonvacuity/postconditions and tamper rejection. Source adapter regenerates trusted plan; source-to-plan and native preservation remain open. R3 3/6 finite; development 0.1.0rc2.dev3; no publication.

Read `R3_03_FINITE_PROOF_KERNEL_R1.md`. R3-04: mechanically checked lowering preservation for the declared finite scalar fragment; distinguish translation, execution and external toolchain assumptions. Then R3-05 and R3-06.

## RECON REV46 — finite translation validation (2026-12-19)

RECON REV46: R3-04A finite extensional translation validation PROVED for admitted scalar tuples: checked source AST, independent certificate, AST/Semantic IR/CFG and real C11 O0 UBSan output agree. 417 native invocations and 11 evidence conditions; universal lowering theorem remains open. R3 4/6 finite; development 0.1.0rc2.dev4; no publication.

Read `R3_04_FINITE_TRANSLATION_VALIDATION_R1.md`. R3-05: recover exact hypercube and tetration research definitions and implement independently checked libraries with explicit domains and mathematical oracles. Then R3-06 symbolic Pauli algebra and 594-qubit class certificate.

## RECON REV47 — exact mathematical baseline (2026-12-19)

RECON REV47: R3-05A standard exact host arithmetic baseline and native Q4 module PROVED in finite evidence: 112 cube vectors, 127 spectral characters, 31 deletion-neighbor cases, 540 CRT and 87 direct tower comparisons, 90 suffix cases, 648 native Q4 invocations, 9 C220/C217 evidence conditions; 62 targeted pytest PASS. Specific Hinkulov math manuscripts unavailable; R3-05 remains OPEN, R3 4/6, development 0.1.0rc2.dev5. No publication.

Read `R3_05_EXACT_MATH_BASELINE_R1.md`. R3-06A: implement and independently reproduce symbolic Pauli/BCC class certificate from supplied 594-qubit research ZIP; R3-05B remains blocked on original hypercube and stable-digit manuscripts and language binding scope. Do not equate host reference math with native arbitrary-precision Prime.

## RECON REV48 — symbolic Pauli certificate

RECON REV48: R3-06A and parent R3-06 PROVED for exact host Pauli algebra and fixed BCC abstract class replay, 1,003,104 checks, exact operator multiset agreement, 4,352 matrix pairs, 80 adjoints, C220/C217 9/9; 17 targeted pytest PASS. R3-05B remains blocked on original math manuscripts. R3 5/6 finite; development 0.1.0rc2.dev6; no public publication.

R3-05B: obtain original punctured-hypercube and tetration stable-digit manuscripts, recover exact definitions, implement and independently validate explicit host/native scope; then prepare final release and author acceptance. R3-06 finite parent closed; general native bindings and full JW replay remain outside contract.

Read `R3_06_SYMBOLIC_PAULI_CLASS_CERTIFICATE_R1.md` and `PRIME_PUBLIC_RELEASE_DRAFT_REV48.md`.

## REV49
REV49: original PDFs recovered; coprime decimal tetration host formulas and thresholds validated (2418 valuations, 603 thresholds, 11 baseline tests). R3-05B remains OPEN for cube and remaining tetration scope.
R3-05B: implement punctured-cube v3 exact spectral host contract; review remaining tetration v4 noncoprime and other-radix scope before parent closure.

## REV50
REV50: finite exact punctured-cube host contract PROVED; 10 direct matrix polynomials, 62 identities, 558 pole/sign cases, 29 defect brackets, 4 Eisenstein certificates; 13 targeted tests passed. R3-05B remains OPEN for remaining tetration scope and final review.
R3-05B: review and implement remaining tetration v4 noncoprime and other-radix scope; final finite parent gate review.

## REV51
REV51: bounded decimal nonunit and coprime radix host operations; 948 decimal valuation comparisons, 16 targeted tests. R3-05B remains OPEN pending stronger independent radix oracle and final parent review.
R3-05B: independent general-radix oracle and final finite parent gate review; prepare public release.

## REV52
REV52: R3-05B and R3-05 PROVED for finite host contract; 8946 capped CRT comparisons, C217 5/5, 19 targeted tests. R3 6/6; public release pending.

## REV53
Local RC2 release candidate; author acceptance and distribution rights pending. See RELEASE_RC2_RU.md.

## REV54 — partial hardening
55 owned assert statements replaced with mandatory checks. Fresh math replay under -OO. Existing semantic evidence regression remains open; no publication.

## REV55
Historical REV54 continuation recognized by exact fingerprint; new duplicates rejected. Use compiler_lab.vendor_benchmarks for checked benchmarks. Complexity hardening and full regression remain pending.

REV56: exact quadratic radial spectrum; see REV56_RADIAL_COMPLEXITY.md. Complexity hardening remains partial.

REV58: fresh finite translation replay, IR/CFG digests; retained binary authentication and release regression pending.

REV59: finite local binary identity PROVED; publisher authentication and public release pending. See examples/rev59_binary.json.

REV60: finite detached release authentication; see REV60_RELEASE_SIGNATURE.md. Full regression, production key and publication pending.

REV65: local release candidate 0.1.0rc3.dev12; see RELEASE_REV65_RU.md. Full regression, author acceptance, licensing and production signing pending.

REV66: local application audit candidate; see REV66_INPUT_AUDIT.md.

REV68: bounded native/LLVM literals; see REV68_LITERALS.md.

REV71: virtual IO evaluation isolation; see REV71_IO.md.

REV76: bounded multiple collection arguments and nested unary call repair; see REV76_RELEASE_STATUS.md. General effect order and final release acceptance remain open.

REV77: 0.1.0rc3.dev24, scalar collection argument prefixes and executable Int64 trap parity; 49 targeted tests, two CLI apps. See REV77_RELEASE_STATUS.md. Full exact archive regression is external; public release remains open. Continue REV78.

REV78: 0.1.0rc3.dev25. Scalar collection comparison contexts and six Int64 reference input boundaries implemented. See REV78_RECOVERY_AUDIT.md and NEXT_BLOCKERS.json. Full REV77 regression recorded; full REV78 regression not claimed. Continue REV79 from this archive.

REV79: 0.1.0rc3.dev26. Collection-dependent while headers, imported/scalar generic calls, attempt/spawn scalar arguments implemented; 82 targeted tests; fresh finite analyzer root PROVED. See REV79_RELEASE_STATUS.md. Continue REV80; exact final regression and general affine/effectful arguments remain open.

REV80: 0.1.0rc3.dev27. Ordered local scalar mutations/reads, computed indices and supported local method operands; 105 targeted tests. See REV80_RELEASE_STATUS.md. Continue REV81; interprocedural ownership, general effects and full exact regression remain open.

REV81: 0.1.0rc3.dev28. Bounded internal read/mut Vec<Int> calls, 138 targeted tests; see REV81_RELEASE_STATUS.md. Continue REV82; take, general effects and full exact regression remain open.

REV82: 0.1.0rc3.dev29. Bounded take Vec<Int> and move checks, native normal-return cleanup, 128 targeted tests; see REV82_RELEASE_STATUS.md. Continue REV83; general move/reinit, effects and full exact regression remain open.

REV83: 0.1.0rc3.dev30. Bounded post-take Vec reinit and scalar assignment, 122 tests; see REV83_RELEASE_STATUS.md. Continue REV84; general effects/ownership, collection returns and full exact regression remain open.

REV84: 0.1.0rc3.dev31. Bounded owned Vec return and result inference/reinit, 157 tests; see REV84_RELEASE_STATUS.md. Continue REV85; general effects/ownership, Wasm and full exact regression remain open.

REV85: 0.1.0rc3.dev32. Live owned Vec replacement and sole fresh take argument, 110 targeted tests; see REV85_RELEASE_STATUS.md. Continue REV86; general effects/ownership, Wasm and full exact regression remain open.

REV86: 0.1.0rc3.dev33. REV86: multiple independent fresh take arguments and direct composed scalar arguments; 178 targeted/adjacent tests, 24 new, CLI and ASan/UBSan 12/12. See REV86_RELEASE_STATUS.md. Next: scope freeze and exact release regression; remaining unsupported contexts must stay explicit.

REV87: REV87: freeze bounded release scope, reject CLI output alias collisions before dispatch, retain exact REV86 603/603 evidence and add installed multi-module warehouse example. See RELEASE_REV87_RU.md; exact current checks in release packet. Author acceptance, licensing, signing and publication remain open.

REV88: REV88: reject aliased explicit build outputs and input/output overlap in CLI, six build APIs, valid package graphs and package lock creation; protect generated ABI members. See RELEASE_REV88_RU.md and REV88_RELEASE_STATUS.md. Author acceptance, license, production signature and publication remain open.
