# RECON REV31: реконструкция из проверенного REV30

**Не является оригинальным архивом REV31 от 27 ноября 2026 года.**

Источник: повторно загруженный `COMPILER_LAB_CANON_REV30_LOCAL.zip` (SHA-256 `63283116ffe01addd0395b2804b4c8873a5d4b72fb6642c9b920101375cf79f1`). Исходный REV30 прошёл ZIP/manifest-проверку. Архивы REV31–REV39 видны в прежних сообщениях, но их байты получить не удалось. Новые изменения восстановлены по контракту PCR2-05B исходного REV30, а не перенесены из оригинального REV31.

Сохранены все файлы исходной REV30; изменения ограничены `compiler_lab/own_language.py`, `compiler_lab/own_language_program.py`, `compiler_lab/cfg_ssa.py`, `compiler_lab/gpc02_validation.py`, добавленным тестом/документацией и явным дополнением `CANON/`. В GPC02 старая негативная проверка `for ... in Int` теперь требует `FOR_REQUIRES_VEC` вместо `PARSE_ERROR`; сама ошибочная программа по-прежнему отвергается.

Новый `for item in namedVec` допускает только локальный `Vec<Int>`. Он держит shared borrow при исполнении тела; source-lowering сохраняет `for` в Semantic IR, а CFG понижает его в существующие `while + Option.match + iter_next`. Состояние `next()` завершает итерацию при первом `none`; повторный `none` стабилен. Выход из тела `return/throw/cancel` намеренно запрещён до поддержки раннего release, а `break/continue` не реализованы.

Этот пакет завершает только повторную реализацию **PCR2-05B**. PCR2-05C, PCR2-06, PCR2-07, PCR2-08 не восстанавливались. Счётчик остаётся **4/8 (50%)**. Никакая исследовательская или нейронная ветка не изменена.

Тесты восстановления на этом коде: `python -m pytest -q tests/test_pcr2_05b_for_recovered.py tests/test_pcr2_05a_iterator_semantics.py tests/test_gpc02_loops_lifetimes.py tests/test_pcr2_02c_vec_slice_e2e.py` — 10 passed. Новые проверки: три базовых native-пути (Clang), три варианта вложенности/повторного использования на двух компиляторах (6 запусков), 6 негативных форм, сравнение внутреннего `next()` с законом REV30 для 0..5 элементов. Проверки полного проекта и исходных REV31–REV39 этим не заменяются.

## RECON REV32 — 2026-12-12

Added PCR2-05C as a fresh reconstruction from recovered REV31, not from the missing historical REV32. No claims of byte or semantic identity with the original historical 32–39 series. Preserved all original recovered REV31 files except the documented minimal edits; only AST desugaring and dedicated tests/evidence were added. Verified 14 targeted pytest and 18 C11 compilations/executions over 9 accepted scenarios; 3 negative cases. Finite PCR2-05 closed (5/8), next PCR2-06A.

## RECON REV33 — 2026-12-13

Recovered PCR2-06A as a newly authored independent package build layer on verified RECON REV32. The original historical REV33 ZIP bytes remain unavailable. Existing compiler semantic/core files and old build entry points are unchanged (except an additive CLI import/subcommand). This revision verifies the local DAG, deterministic source/compilation fingerprint, whole-program checksummed cache, invalidation and corruption rebuilding. Does not claim per-object incremental compilation or recover historical REV33–REV39. PCR2-06 remains open; R2 5/8.

## RECON REV34 — 2026-12-13

Reconstructed PCR2-06B starting from the actually verified RECON REV33 ZIP (SHA-256 `ef5769fc896fd43aeb790fa9a3e1ff2e023991bf983e396b27d82e44bc86250e`). Added isolated scalar-only object C11 emitter/cache (`module_objects.py`), opt-in `own-package-build --incremental`, and dedicated tests/evidence. The original source/backend generator, whole-program package build path and prior history remain intact. Historical REV34 through REV39 byte artifacts remain unavailable. Parent PCR2-06 OPEN, R2 5/8.

## RECON REV35 — 2026-12-13

Derived exclusively from verified RECON REV34 ZIP (SHA-256 `a660b5cd12a737def9c7da2cdf8a6636d032f2b33c6310da1310f98e89f6b2ca`). Implements new finite ABI/header interoperability and baseline checks; no historical REV35 source recovered. Preserves prior compiler APIs and C11 backend. Scoped native regression 21/21, C217 finite PROVED; remaining PCR2-06D..F, 07, 08 unresolved.

## RECON REV36 — 2026-12-13

Derived exclusively from verified RECON REV35 ZIP (SHA-256 `c689bd2fe35e1d438a037ae146ac859cb71845d4ada58f87af621b61c50dd35b`). Added bounded POSIX cooperating same-cache writer lock and tests/analyzer evidence; did not recover original historical REV36. No upstream or neural/physical source modified.

## RECON REV37 — 2026-12-13

Derived exclusively from verified RECON REV36 ZIP (SHA-256 `b85fd65efb030d293535ffffe1ab097b7e1c2d3ec0361cabab572717ab59133c`). Added opt-in C11 native toolchain profile capture/check and isolated tests/read-only C220/C217 finite replay. Original historical REV37 source not recovered. PCR2-06F, PCR2-07, PCR2-08 remain open; R2 5/8.

## RECON REV38 — 2026-12-13

Derived exclusively from verified RECON REV37 ZIP (SHA-256 `ae68ab4cb8cec1e95c5f14c8ef050df1ebe4d8573dcc897b70f3e608a5904cd2`). Added opt-in local package source/compiler/backend lockfile, tests and C220/C217 finite replay. Parent PCR2-06 closed only for finite local scope; Production Core R2 6/8. Original historical REV38 ZIP byte content not recovered. Diagnostics PCR2-07 and platform PCR2-08 remain open.

## RECON REV39 — 2026-12-14

Derived exclusively from verified RECON REV38 archive (SHA-256 `3ca7242c3c27867a0f7ab2bb5b7af89963bd01f3d0aff040a0c3fa58eed63d41`), not original historical REV39. Added optional read-only JSON diagnostic CLI, faithful lexer/parser token spans and unique import/name locations. Legacy compiler APIs and output schema preserved; unsupported precise type/semantic locations intentionally null. Scoped pytest 20/20, C220/C217 bounded PROVED; production R2 still 6/8, PCR2-07 parent OPEN.

## RECON REV40 — 2026-12-14

Derived exclusively from verified RECON REV39 (SHA-256 `0c45600ac64a9d560ce560cb3c243acce08db7fc9a0adb0cd8fa544e4bb0072b`), **not** original historical REV40. Added separate metadata-only unoptimized C11 mapping of token-confirmed Prime `fn` declaration positions to real emitted C definition and CFG block label line positions, with source/C content SHA-256. Optional `--emit-c` writes matching text, not an executable. Five new, 25 combined scoped pytest and read-only C220/C217 bounded PROVED. Parent PCR2-07 closed for explicit finite A/B contract; R2 7/8, PCR2-08 OPEN.

## RECON REV42 — Prime RC1

Derived exclusively from checked RECON REV41 ZIP (SHA-256 `63ebc36d57969be9bd0a9ebbbab5c28987f493782c728dea209fc3c254bfb7fd`). RECON REV42 / Prime 0.1.0rc1: offline full-source installation into isolated no-pip venv, prime CLI launcher, quickstart and real installed native/package/diagnostic/Wasm smoke. 15 finite C220/C217 evidence conditions passed. Compiler and vendored analyzers byte-identical to RECON REV41. R2 8/8 unchanged. Local RC1 complete; public publication, licensing and author-side acceptance remain open.


## RECON REV43 — Verified Core R3 (2026-12-19)

RECON REV43: begin Verified Core R3; additive finite scalar sidecar contracts, non-vacuous exhaustive checking, normalized predicate IR and exact counterexamples. Existing capability requires and compiler semantics unchanged. R3-01A PROVED only; six parent gates remain open. RC1 REV42 preserved. Development version 0.1.0rc2.dev1; no public publication.

Read `R3_01A_FINITE_CONTRACTS_R1.md`, `VERIFIED_CORE_R3_ROADMAP_R1.json` and `PRIME_TECHNICAL_POSITION_2026-12-19.md`. Next: R3-01B: compatible mathematical contract syntax/API and explicit checking semantics. Existing source capability requires must retain its meaning. Then R3-02 typed verification conditions with explicit overflow obligations.

RECON REV44: direct verified continuation of RECON REV43, SHA-256 `7f17db8961928300c83694545661c2786656c1672d1fbbe62a7b9e5e581c7cff`; RECON REV44: R3-01B compatible opt-in sidecar API and R3-02 finite typed path verification conditions PROVED in initial pure scalar loop-free fragment; explicit Int64 definedness, branch guards, typed returns and postconditions, exact source-bound plan replay, per-input result crosscheck. Parent R3-01/02 closed only for finite API/fragment; R3-03 independent proof kernel and R3-04/05/06 open. Development 0.1.0rc2.dev2; no publication.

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
