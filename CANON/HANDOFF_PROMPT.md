# Промпт продолжения в новом чате

Скопируй этот текст в новый чат и приложи последний канонический архив.

> **ПРОДОЛЖЕНИЕ ИЗ КАНОНА**
>
> Продолжи Language Program / Compiler Lab из приложенного архива. Считай `CANON/` источником состояния проекта; не полагайся на историю других чатов, память модели или старые summary.
>
> Сначала проверь `CANON/MANIFEST.json` и canon-аудит. Затем восстанови состояние строго в порядке: `CANON/CURRENT_STATE.json` → `CANON/REVISION_LOG.jsonl` → `CANON/DECISIONS.jsonl` → `CANON/CLAIMS.jsonl` → `CANON/OPEN_BLOCKERS.json` → roadmap → только нужные source/tests/evidence. Соблюдай `authority_order` из snapshot: моя новейшая явная инструкция имеет приоритет, но изменение канонического решения затем должно быть записано новой записью, без переписывания истории.
>
> Prime не изменяй: используй локальный analyzer snapshot внутри Compiler Lab. Не повышай compiler-semantic claim до `PROVED` без детерминированного evidence. Продолжай с `next_primary_task`, если моя текущая инструкция не меняет приоритет.
>
> После значимой работы выполни `CANON/SAVE_PROMPT.md` и верни новый полный архив следующей ревизии.

Also read `CURRENT_STATE.json.readiness_counter` before work. Treat its gate counts as canonical only insofar as the referenced deterministic evidence still passes; update it only after a new proof gate is closed.

> Reconstruction note (REV32): this tree is an independent recovery from verified REV30 through reconstructed REV31/REV32, NOT the inaccessible historical REV32/REV39. Current next task: PCR2-06A. See RECOVERY_PROVENANCE.md before changes.

RECON REV33 note: PCR2-06A local package DAG+whole-program cache proof is in package_build.py and its finite tests; next PCR2-06B. This artifact is not historical REV33.

RECON REV34 note: PCR2-06B scalar module objects and ABI invalidation implemented under `--incremental` only; read `PCR2_06B_MODULE_OBJECTS_ABI_RECOVERY_CONTRACT_R1.md` and `RECOVERY_PROVENANCE.md`; next PCR2-06C. This is not historical REV34.

RECON REV39 note: PCR2-07A finite additive `own-diagnostics` JSON source positioning proven. Next PCR2-07B debug metadata/tooling, then PCR2-08. R2 remains 6/8. Historical original REV39 was not restored.

RECON REV40 note: PCR2-07 finite A/B diagnostics and function/CFG-block-to-C11 mapping proven, R2 7/8. Next PCR2-08A finite hardening/fuzz/platform compatibility. Source-level debugger, DWARF, LSP, Wasm/optimized mapping not claimed; historical REV40 not recovered.


## RECON REV43 — Verified Core R3 (2026-12-19)

RECON REV43: begin Verified Core R3; additive finite scalar sidecar contracts, non-vacuous exhaustive checking, normalized predicate IR and exact counterexamples. Existing capability requires and compiler semantics unchanged. R3-01A PROVED only; six parent gates remain open. RC1 REV42 preserved. Development version 0.1.0rc2.dev1; no public publication.

Read `R3_01A_FINITE_CONTRACTS_R1.md`, `VERIFIED_CORE_R3_ROADMAP_R1.json` and `PRIME_TECHNICAL_POSITION_2026-12-19.md`. Next: R3-01B: compatible mathematical contract syntax/API and explicit checking semantics. Existing source capability requires must retain its meaning. Then R3-02 typed verification conditions with explicit overflow obligations.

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

## REV55
Historical REV54 continuation recognized by exact fingerprint; new duplicates rejected. Use compiler_lab.vendor_benchmarks for checked benchmarks. Complexity hardening and full regression remain pending.

REV56: exact quadratic radial spectrum; see REV56_RADIAL_COMPLEXITY.md. Complexity hardening remains partial.

REV58: fresh finite translation replay, IR/CFG digests; retained binary authentication and release regression pending.

REV59: finite local binary identity PROVED; publisher authentication and public release pending. See examples/rev59_binary.json.

REV60: finite detached release authentication; see REV60_RELEASE_SIGNATURE.md. Full regression, production key and publication pending.

REV65: local release candidate 0.1.0rc3.dev12; see RELEASE_REV65_RU.md. Full regression, author acceptance, licensing and production signing pending.

REV77: 0.1.0rc3.dev24, scalar collection argument prefixes and executable Int64 trap parity; 49 targeted tests, two CLI apps. See REV77_RELEASE_STATUS.md. Full exact archive regression is external; public release remains open. Continue REV78.

REV78: 0.1.0rc3.dev25. Scalar collection comparison contexts and six Int64 reference input boundaries implemented. See REV78_RECOVERY_AUDIT.md and NEXT_BLOCKERS.json. Full REV77 regression recorded; full REV78 regression not claimed. Continue REV79 from this archive.

REV79: 0.1.0rc3.dev26. Collection-dependent while headers, imported/scalar generic calls, attempt/spawn scalar arguments implemented; 82 targeted tests; fresh finite analyzer root PROVED. See REV79_RELEASE_STATUS.md. Continue REV80; exact final regression and general affine/effectful arguments remain open.

REV81: 0.1.0rc3.dev28. Bounded internal read/mut Vec<Int> calls, 138 targeted tests; see REV81_RELEASE_STATUS.md. Continue REV82; take, general effects and full exact regression remain open.

REV82: 0.1.0rc3.dev29. Bounded take Vec<Int> and move checks, native normal-return cleanup, 128 targeted tests; see REV82_RELEASE_STATUS.md. Continue REV83; general move/reinit, effects and full exact regression remain open.

REV83: 0.1.0rc3.dev30. Bounded post-take Vec reinit and scalar assignment, 122 tests; see REV83_RELEASE_STATUS.md. Continue REV84; general effects/ownership, collection returns and full exact regression remain open.

REV84: 0.1.0rc3.dev31. Bounded owned Vec return and result inference/reinit, 157 tests; see REV84_RELEASE_STATUS.md. Continue REV85; general effects/ownership, Wasm and full exact regression remain open.

REV85: 0.1.0rc3.dev32. Live owned Vec replacement and sole fresh take argument, 110 targeted tests; see REV85_RELEASE_STATUS.md. Continue REV86; general effects/ownership, Wasm and full exact regression remain open.

REV86: 0.1.0rc3.dev33. REV86: multiple independent fresh take arguments and direct composed scalar arguments; 178 targeted/adjacent tests, 24 new, CLI and ASan/UBSan 12/12. See REV86_RELEASE_STATUS.md. Next: scope freeze and exact release regression; remaining unsupported contexts must stay explicit.

REV87: REV87: freeze bounded release scope, reject CLI output alias collisions before dispatch, retain exact REV86 603/603 evidence and add installed multi-module warehouse example. See RELEASE_REV87_RU.md; exact current checks in release packet. Author acceptance, licensing, signing and publication remain open.

REV88: REV88: reject aliased explicit build outputs and input/output overlap in CLI, six build APIs, valid package graphs and package lock creation; protect generated ABI members. See RELEASE_REV88_RU.md and REV88_RELEASE_STATUS.md. Author acceptance, license, production signature and publication remain open.
