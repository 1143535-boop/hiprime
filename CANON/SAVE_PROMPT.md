# Промпт канонического сохранения

Скопируй этот текст в конце любого рабочего чата проекта и приложи последний актуальный архив Compiler Lab / Canon.

> **КАНОНИЧЕСКОЕ СОХРАНЕНИЕ ПРОЕКТА**
>
> Зафиксируй полное актуальное **проектное состояние** Language Program / Compiler Lab в новый переносимый канон так, чтобы следующий чистый чат мог продолжить разработку без доступа к этой переписке, памяти модели или предыдущим summary.
>
> **Источник прошлого состояния:** используй последний приложенный архив и его `CANON/` как предыдущую каноническую ревизию. Сначала проверь `CANON/MANIFEST.json` и текущий canon-аудит. Если целостность нарушена, не маскируй проблему и не называй сохранение каноническим: зафиксируй блокер и сохрани только то, что можно восстановить доказуемо.
>
> **Что обязательно сохранить:** все проектно значимые новые решения и изменения архитектуры; новые/изменившиеся гипотезы и их статус; реализованный код и тесты; результаты детерминированных проверок; подтверждённые факты; отвергнутые варианты и причину отказа, если это влияет на будущие решения; открытые блокеры и критерии их закрытия; что именно завершено в этой сессии; точный следующий основной шаг; незавершённые вопросы; версии/ограничения поддерживаемого подмножества. Не сохраняй сырой диалог ради объёма — сохраняй достаточное состояние проекта, основания решений и воспроизводимые артефакты.
>
> **Правило истории:** предыдущие строки `CANON/REVISION_LOG.jsonl`, `CANON/DECISIONS.jsonl` и `CANON/CLAIMS.jsonl` сохраняй дословно. Не переписывай прошлое. На это сохранение увеличь `canon_revision` ровно на 1 и добавь ровно одну новую запись в `REVISION_LOG.jsonl`. Новое решение получает новый стабильный ID. Если оно заменяет старое — добавь новое решение с `supersedes: "D-...."`; старое не удаляй. Изменение статуса утверждения оформляй новой записью, а не тихим редактированием старой.
>
> **Статусы утверждений:** разрешены только `PROPOSED | TESTING | PROVED | REFUTED | BLOCKED | DEPRECATED`. Для компиляторной семантики `PROVED` разрешён только при детерминированном проверяемом evidence; мнение LLM доказательством не считается.
>
> **Текущий snapshot:** полностью обнови `CANON/CURRENT_STATE.json`, чтобы он самодостаточно описывал текущее состояние без истории чата: цель, активные архитектурные законы, реализованные и ещё не доказанные возможности, текущий pipeline, активные ограничения, завершённую работу, `next_primary_task`, authority order и политику изоляции Prime. Обнови `CANON/OPEN_BLOCKERS.json` и связанные roadmap/source/tests/evidence.
>
> **Изоляция Prime:** не изменяй, не синхронизируй и не записывай ничего в установленный/исходный Prime. Для анализа используй только локальную копию анализатора внутри Compiler Lab. Если локальный analyzer snapshot обновляется, это отдельное явное каноническое решение с новым hash/evidence.
>
> **Проверка перед упаковкой:** пересобери `CANON/MANIFEST.json` по фактическим SHA-256 файлов; запусти deterministic canon audit через локальный read-only C217 analyzer snapshot; запусти относящиеся к изменениям тесты. Не утверждай, что перенос «гарантирует одинаковое мышление модели» — канон должен гарантировать восстановимость проектного состояния и выявлять повреждение/недостаток evidence.
>
> **Критерий успешного сохранения:** `state reconstructable`, `history append protocol`, `transfer integrity`, `cross-chat continuity` и `canonical save` должны быть `PROVED`; тесты изменений должны пройти. Если какой-либо пункт `BLOCKED/REFUTED`, сохрани это честно как блокер, а архив не помечай как полностью канонический.
>
> **Выход:** упакуй весь Compiler Lab вместе с обновлённым `CANON/` в один новый архив. Верни архив и кратко перечисли: номер ревизии, что добавлено/изменено, что доказано, что остаётся заблокированным и какой `next_primary_task`. Этот архив должен быть достаточен для продолжения проекта в совершенно новом чате.

## Readiness counter rule

Preserve and update `CURRENT_STATE.json.readiness_counter` on every meaningful revision. A gate may advance only when deterministic evidence is `PROVED/VALID` for its explicit finite contract. Never increase progress because code was merely drafted, because an LLM judges it likely correct, or because a future step is planned. Keep both counters: `analyzer_core` and `first_compilable_language_mvp`, and list remaining gates explicitly.

RECON REV33 save: preserve REV30 baseline and reconstructed 31/32 source provenance; never relabel this archive historical REV33. Next 06B.

RECON REV34 save: preserve all original REV30 + reconstructed 31–34 source history and named provenance; only PCR2-06B finite scalar object cache proved. Next PCR2-06C; parent PCR2-06 remains OPEN.

RECON REV35 save: 06C public scalar C11 headers and exact-signature baseline completed; next 06D concurrency hardening; parent 06 OPEN and R2 5/8. All earlier source and append-only rows remain preserved.

RECON REV36 save: 06D finite same-cache POSIX writer exclusion proved; next 06E native compiler pinning. Parent PCR2-06 OPEN, R2 5/8; preserve all past JSONL rows.

RECON REV42: preserve exact compiler modules from REV41, keep RC1 source installer and evidence; R2 finite 8/8 unchanged. Public release and author acceptance separate.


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

REV81: 0.1.0rc3.dev28. Bounded internal read/mut Vec<Int> calls, 138 targeted tests; see REV81_RELEASE_STATUS.md. Continue REV82; take, general effects and full exact regression remain open.

REV82: 0.1.0rc3.dev29. Bounded take Vec<Int> and move checks, native normal-return cleanup, 128 targeted tests; see REV82_RELEASE_STATUS.md. Continue REV83; general move/reinit, effects and full exact regression remain open.

REV83: 0.1.0rc3.dev30. Bounded post-take Vec reinit and scalar assignment, 122 tests; see REV83_RELEASE_STATUS.md. Continue REV84; general effects/ownership, collection returns and full exact regression remain open.

REV84: 0.1.0rc3.dev31. Bounded owned Vec return and result inference/reinit, 157 tests; see REV84_RELEASE_STATUS.md. Continue REV85; general effects/ownership, Wasm and full exact regression remain open.

REV85: 0.1.0rc3.dev32. Live owned Vec replacement and sole fresh take argument, 110 targeted tests; see REV85_RELEASE_STATUS.md. Continue REV86; general effects/ownership, Wasm and full exact regression remain open.

REV86: 0.1.0rc3.dev33. REV86: multiple independent fresh take arguments and direct composed scalar arguments; 178 targeted/adjacent tests, 24 new, CLI and ASan/UBSan 12/12. See REV86_RELEASE_STATUS.md. Next: scope freeze and exact release regression; remaining unsupported contexts must stay explicit.
