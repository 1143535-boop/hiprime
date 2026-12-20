# PRIME — REV88 / 0.1.0rc3.dev35

Актуальный локальный кандидат: [установка, пример приложения и границы поддержки](RELEASE_REV88_RU.md). Историческая документация ниже сохранена и не является текущим статусом.

# Prime 0.1.0rc1 — RECON REV42

Локальный установочный выпуск: см. `RELEASE_RC1_RU.md`, `install_prime.py` и `prime.py`. Компилятор RECON REV41 сохранён побайтово; R2 8/8 конечных контрактов.

# Compiler Lab — RECON REV41

Актуальное состояние: Production Core R2 **8/8 (100% конечных контрактов)**. Проверены Linux x86_64 GCC/Clang и ограниченный wasm32 в Node. Windows/macOS и установочный release candidate ещё не проверены. См. `CANON/CURRENT_STATE.json` и `PCR2_08A_BOUNDED_COMPATIBILITY_HARDENING_RECOVERY_CONTRACT_R1.md`. Ниже сохранена документация REV30 и последующих ревизий.

# Compiler Lab — Canon Revision 30

Локальная компиляторная лаборатория поверх **read-only snapshots PRIME C217 + C220**. Исходный/установленный Prime не изменяется.

## Доказанный контур

```text
Analyzer Core                              7 / 7 = 100%
First compilable own-language MVP         10 / 10 = 100%
General-Purpose Core R1                    10 / 10 = 100%
```

Все `PROVED` относятся только к явно заявленным finite contracts. Это не claim полной production-готовности языка.

## GPC-01 — typed calls + modules — PROVED

Несколько функций, exact typed calls, `module/import/export`, private-by-default visibility, квалифицированные cross-module calls и linked C11 executable backend.

## GPC-02 — loops + block lifetimes — PROVED

Один primitive `while`, сравнения, lexical non-escaping block locals и loop-header SSA phi для carried outer state.

## GPC-03 — algebraic data + Option + match — PROVED

Один closed tagged-sum механизм для пользовательских ADT и отсутствия значения. `Option<T>` — это `none | some(T)`, без отдельного `null`-режима. `match` exhaustive, payload binding lexical, backend — by-value C11 tagged union.

## GPC-04 — constrained generics — PROVED

Анализатор выбрал минимальную модель: **inline capability constraint + inference из аргументов + monomorphization**.

```text
fn id<T: Value>(x: T) -> T {
    return x
}

fn same<T: Eq>(a: T, b: T) -> Bool {
    return a == b
}

fn orElse<T: Value>(v: Option<T>, fallback: T) -> T {
    match v {
        some(x) => { return x }
        none => { return fallback }
    }
}
```

В R1 есть четыре compile-time capability constraints: `Value`, `Eq`, `Order`, `Number`. Они задают допустимые операции, а не иерархию классов. Например `T: Value` не имеет права использовать `x + x`; для арифметики нужен `T: Number`.

Каждая реально использованная concrete-инстанциация превращается в обычную конкретную функцию. Runtime generic dictionaries, erased `Any`, hidden boxes и dynamic dispatch в доказанном subset отсутствуют.

Проверка GPC-04: **20** bounded inputs, **40** real compiled runs через два C toolchain, **0** AST/Semantic-IR/CFG/executable mismatches; создано **7** concrete specializations; **8** негативных generic-boundary случаев корректно отвергнуты; намеренная подмена specialization target обнаружена независимым AST oracle.

Честная граница: один type parameter на generic-функцию, concrete `T = Int|Bool`, generic `Option<T>` algorithms, pure/read-only CPU boundary. User-defined generic data, несколько type parameters, user-defined traits/constraints, associated types, higher-rank generics и generic `mut/take` пока не доказаны.

## GPC-05 — typed errors + deterministic cleanup — PROVED

Анализатор выбрал модель без отдельного exception runtime: `with throw E` остаётся typed effect, `throw e` понижается во внутренний `Outcome<Success,E>`, а вызывающая сторона обязана явно написать `attempt` и обработать `ok/err` уже существующим exhaustive `match`.

```text
fn checked(x: Int) -> Int with throw Fail {
    if x < 0 { throw Fail.negative() }
    return x + 1
}

r := attempt checked(x)
match r {
    ok(v) => { return v }
    err(e) => { return 0 }
}
```

В доказанном R1 backend не использует stack unwinding, `setjmp/longjmp` или скрытый exception runtime. Для owned locals вычисляется reverse lexical cleanup-план на `return`, `throw` и обычном выходе из scope; AST и Semantic IR независимо дают один и тот же порядок, и он сохраняется в backend artifact metadata. Custom destructors/Drop и реальные resource finalizers пока не доказаны.

Проверка GPC-05: **20** bounded inputs, **40** real compiled runs через два C toolchain, **0** четырёхсторонних mismatches; **8** отрицательных typed-error границ отвергнуты; deliberate error-tag corruption обнаружена независимым AST oracle.

## Следующий analyzer-selected gate

GPC-06 закрыт: explicit `spawn / await / cancel`, невыходящие task handles, копируемые read-only Int/Bool аргументы, typed-error transport через существующий Outcome и реальный C11 thread backend.

## GPC-07 — FFI + ABI + explicit scalar layout — PROVED

R1 добавляет явную границу `extern c fn ... = "symbol"` и требует `requires unsafe` в непосредственной вызывающей функции. Доказанный ABI намеренно узкий: `Int` передаётся/возвращается как signed C `int64_t` by value; generated C содержит явный prototype и `_Static_assert(sizeof(int64_t)==8)`. Два host toolchain подтвердили size/alignment на текущем target.

Проверка GPC-07: **20** bounded inputs, **40** real foreign-linked runs через clang и cc, **0** mismatches; **8** отрицательных FFI-boundary случаев отвергнуты; deliberate external-symbol corruption обнаружена native linker.

Pointers, structs/aggregate ABI, callbacks, varargs, header import и ownership transfer через FFI пока не доказаны.

## Canon

`CANON/` — переносимое состояние проекта между чатами. Значимая сессия заканчивается append-only revision, SHA-256 manifest, PRIME C217 canon-audit и новым архивом.


## GPC-08 — portable WebAssembly backend — PROVED

Анализатор выбрал независимый portable path: `CFG/SSA → LLVM IR → wasm32-unknown-unknown`, а не повторную компиляцию уже сгенерированного C11. R1 freestanding: host imports/WASI не требуются. Экспорт намеренно узкий — `own_entry: Int(...Int) -> Int`; Bool поддерживается внутри программы.

Проверка: **20 bounded source cases, 20 real Wasm runs + 20 native cross-backend runs, 0 mismatches**. Поддержаны арифметика/сравнения, ветвления, while+phi, calls/modules и monomorphized generics. FFI, async/threads, ADT/error runtime layout и общий Wasm ABI пока вне proof.

GPC-09 теперь отдельно доказывает небольшой собственный SSA-оптимизатор; GPC-08 по-прежнему остаётся независимым portable-backend proof на `-O0`. C220 выбирает **GPC-10 GPU / quantum runtime contracts** следующим.


## GPC-09 — optimizer + performance proofs — PROVED

C220 выбрал маленький проверяемый SSA-оптимизатор: constant propagation/folding, безопасные scalar identities и dead pure SSA elimination. Opaque calls/FFI/tasks/ADT runtime не пересекаются оптимизациями.

Свежий proof: 20 входов, 40 оптимизированных native-запусков, 0 расхождений; static scalar ops 20→6, deterministic dynamic scalar work 184→98, без регрессии на любом bounded input. Это не универсальный wall-clock процент.

Практический путь: `own-program-compile ... --optimize`. Следующий gate: **GPC-10 GPU / quantum runtime contracts**.

## Revision 20 — GPC-10 / General-Purpose Core R1 complete

GPC-10 proves a single explicit heterogeneous runtime contract shared by `gpu` and `quantum` domains. The contract reuses execution domain, capabilities, explicit capability transfer, ownership transfer and effects; hardware-specific execution stays behind replaceable adapters.

Finite evidence: 12 GPU scalar oracle cases, 8 exact one-qubit X/H/probability reference cases, explicit qubit no-clone + consume-on-measure checks, 8 negative boundary cases, and adapter-replaceability checks. This is **not** a physical GPU/QPU acceleration or hardware-equivalence claim.

General-Purpose Core R1 is now **10/10 = 100%**. C220 selects **value records + collections** as the next production-foundation direction. Production Core R2 has no readiness percentage until a finite gate set is frozen.

## Revision 21 — Production Core R2 / PCR2-01 — PROVED

C220 заморозил конечный Production Core R2 из 8 proof-gates, поэтому появился новый честный счётчик. Первый gate — value records + fixed inline arrays — закрыт C217.

Новый surface subset:

```text
record Pair {
    left: Int
    right: Int
}

fn pick(a: Array<Int, 3>, i: Int) -> Int {
    return a[i]
}
```

`record` имеет value semantics; `Array<T,N>` хранится inline и не создаёт скрытую heap allocation. Constant out-of-bounds index отвергается до codegen, dynamic index получает runtime bounds guard. Доказанный finite subset: record fields `Int|Bool` (1..8), arrays `Array<Int|Bool,N>` (1..16). 20 bounded cases × 2 native toolchain = 40 executable runs, 0 mismatches.

Production Core R2: **1/8 = 12.5%**. C220 выбирает **PCR2-02 slices + dynamic collections + allocator** следующим.

## Revision 22 — короткий цикл PCR2-02A
Доказан только owned `Vec<T>` + deterministic allocator/OOM/move/destroy. PCR2-02 остаётся OPEN; R2 остаётся 1/8 (12.5%). Следующий короткий цикл: borrowed `Slice<T>` и aliasing/invalidation.

## Revision 23 — короткий цикл PCR2-02B
Доказан borrowed `Slice<T>` поверх owned `Vec<T>`: many-read/one-mut alias law, запрет resize/move/destroy при живом borrow, zero-allocation view, checked range/index и use-after-release invalidation. PCR2-02 остаётся OPEN; R2 остаётся 1/8 = 12.5%. Следующий короткий цикл: PCR2-02C source syntax + end-to-end Vec/Slice.


## Revision 24 — короткий цикл PCR2-02C / PCR2-02 closed
Источник языка теперь реально поддерживает function-local `Vec<Int>`, `Slice<Int>` и `MutSlice<Int>` через `Vec(...)`, `push/pop/set/len`, `slice/sliceMut`, `release` и checked indexing. 20 bounded source cases × 2 native toolchains = 40 executions, 0 AST/Semantic IR/CFG/executable mismatches; 8 invalid borrow/source cases rejected. C217 proves both PCR2-02C and combined PCR2-02. Production Core R2: **2/8 = 25%**. C220 selects **PCR2-03 UTF-8 text + bytes** next; continue in short micro-cycles.

## Revision 25 — короткий цикл PCR2-03A

Доказан только семантический фундамент `Bytes`/UTF-8 `Text`. `Bytes` — произвольные октеты; `Text` — только валидный UTF-8. C220 выбрал явные `byteLen`, `scalarLen`, `byteAt(i)` и `scalarAt(i)` и отверг неоднозначный `Text[i]`. Проверка использует независимый строгий UTF-8 decoder: 9 валидных multilingual cases и 12 invalid sequences согласованы. PCR2-03 остаётся OPEN; Production Core R2 остаётся **2/8 = 25%**. Следующий короткий цикл: PCR2-03B source/end-to-end Bytes/Text.

## Revision 26 — короткий цикл PCR2-03B / PCR2-03 closed

Источник языка теперь реально поддерживает immutable `Text`/`Bytes`: строковый литерал даёт validated UTF-8 `Text`, `Bytes(...)` создаёт raw octets, byte/scalar access остаётся явным, `Text.toBytes()` сохраняет точные байты, а `Text.fromBytes(b)` возвращает `Option<Text>` после strict UTF-8 validation. На finite inline backend (`<=64` bytes) получено 20 source cases × 2 native toolchains = 40 executions, 0 AST/Semantic IR/CFG/executable mismatches; 8 invalid cases и runtime guards для scalar bounds/byte range проходят. PCR2-03 закрыт, Production Core R2: **3/8 = 37.5%**. C220 выбирает **PCR2-04 resource finalizers + I/O** следующим; продолжать короткими подциклами.

## Revision 27 — PCR2-04A

Короткий подэтап PCR2-04A **PROVED**: single-owner resource, ownership-attached lexical finalizer, reverse-order cleanup on normal/return/throw, move transfers exactly one finalizer obligation. 120 bounded transition traces, 0 mismatches. PCR2-04 remains open; R2 stays 3/8 = 37.5%. Next: PCR2-04B minimal File I/O + typed errors/effects.

## Revision 28 — короткий цикл PCR2-04B

Доказан минимальный `File` I/O contract без source-syntax: `File` остаётся single-owner ресурсом из PCR2-04A; операции требуют capability `filesystem`, effect `io` и typed `throw:FileError`. Recoverable external failures (`NOT_FOUND`, `PERMISSION_DENIED`, `INVALID_MODE`, `IO_FAILURE`) не прячутся в host exceptions; ownership misuse остаётся отдельной ownership-ошибкой. Confined real-host adapter подтвердил write/read/not-found. PCR2-04 остаётся OPEN; Production Core R2 остаётся **3/8 = 37.5%**. Следующий короткий цикл: PCR2-04C source/end-to-end resource I/O integration.


## Revision 29 — PCR2-04C / PCR2-04 closed

Own-language `File.openRead/openWrite`, `readAll/writeAll`, typed `Outcome<...,FileError>`, explicit `filesystem` + `io` + `throw:FileError` authority and automatic lexical native `fclose` are proved end-to-end. Five source families produce 10 native runs across two C toolchains with zero AST/Semantic IR/CFG/native mismatches; 8 negative authority/ownership cases are rejected. PCR2-04 closes and Production Core R2 advances to **4/8 = 50%**. Next short cycle: **PCR2-05A iterator semantic law + manual `next()`**, before any `for` syntax.


## Revision 30 — PCR2-05A iterator law — PROVED

C220 выбрал borrowed read-iterator с `Option`-результатом `next()` вместо sentinel/index/copy-iterator моделей. Активный iterator держит shared read borrow существующего `Vec`, поэтому owner write/resize/move/destroy блокируются; несколько read-iterator могут сосуществовать. Первый exhausted `next()` возвращает `none` и освобождает borrow, повторный exhausted `next()` остаётся `none`; ранний `release()` инвалидирует iterator. Независимый автомат проверил 340 коротких action traces без расхождений. PCR2-05 остаётся OPEN, Production Core R2 остаётся **4/8 = 50%**. C220 выбирает следующим коротким циклом **PCR2-05B `for` desugaring to `next()`**; algorithms остаются 05C.

## RECON REV31 (2026-12-12) — явное восстановление, НЕ оригинал REV31

Код PCR2-05B восстановлен из подтверждённого REV30. Введён `for item in namedVec` с `Vec<Int>` и проекцией в прежний `while`/`match`/`Option` через `iter_start/iter_next`. Проверены 10 целевых pytest, в том числе нативное C11-исполнение на Clang/cc. PCR2-05 остаётся открытым, счётчик R2 — 4/8. Читать `RECOVERY_PROVENANCE.md`. Исходные байты REV31–REV39 не восстановлены, совпадение с ними не заявляется.

## RECON REV32 — PCR2-05C (не оригинальная REV32)

Добавлены `xs.sum()` и `xs.count()` для локального именованного `Vec<Int>`. Операции доступны самостоятельной правой частью объявления/присваивания/return; они разворачиваются в существующий `for`/`Option.next`, новый backend не добавлен. Проверено 14 целевых pytest и 18 native C11 запусков Clang/cc на 9 примерах. Общий ограниченный PCR2-05 закрыт, R2 **5/8 = 62.5%**. Содержимое исходной исторической REV32–REV39 по-прежнему недоступно. Следующий шаг PCR2-06A.

## RECON REV33 — PCR2-06A (2026-12-13)

Восстановлен независимый локальный пакетный интерфейс `compiler_lab.package_build` и команда
`own-package-build`. Файл `prime-package.json` задаёт `schema`, `entry` и отображение `modules`.
Парсер проверяет объявления и импорты; граф зависимостей детерминирован; целый C11-бинарник и
его C-код кэшируются по SHA-256 вместе с отпечатком компилятора/окружения. Файл договора:
`PCR2_06A_LOCAL_PACKAGE_BUILD_RECOVERY_CONTRACT_R1.md`. В `examples/` есть минимальные
`prime_package_sample.json`, `prime_package_app.prime`, `prime_package_lib.prime`; пример запуска:
`python -m compiler_lab.cli own-package-build examples/prime_package_sample.json --exe /tmp/prime-sample.out`.

Текущий этап — только **06A**, дальше выборочная компиляция `.o` в 06B. Это не историческая REV33.

## R3-05A: точная математическая основа

`python3 prime.py research-math examples/r3_math/walsh.json` — точные целочисленные преобразования. `python3 prime.py research-math examples/r3_math/tetration.json` — совпадение суффиксов соседних степенных башен. Полный API и ограничения: `R3_05_EXACT_MATH_BASELINE_R1.md`. Это Python-инструмент поставки; `examples/r3_math/cube4.prime` — отдельный нативный модуль Prime. Специальные формулы исследований ещё не интегрированы.

## RECON REV48 — symbolic Pauli certificate

RECON REV48: R3-06A and parent R3-06 PROVED for exact host Pauli algebra and fixed BCC abstract class replay, 1,003,104 checks, exact operator multiset agreement, 4,352 matrix pairs, 80 adjoints, C220/C217 9/9; 17 targeted pytest PASS. R3-05B remains blocked on original math manuscripts. R3 5/6 finite; development 0.1.0rc2.dev6; no public publication.

R3-05B: obtain original punctured-hypercube and tetration stable-digit manuscripts, recover exact definitions, implement and independently validate explicit host/native scope; then prepare final release and author acceptance. R3-06 finite parent closed; general native bindings and full JW replay remain outside contract.

Read `R3_06_SYMBOLIC_PAULI_CLASS_CERTIFICATE_R1.md` and `PRIME_PUBLIC_RELEASE_DRAFT_REV48.md`.

`python prime.py research-pauli examples/r3_quantum/bcc594.json` — точный host-сертификат; физический QPU не используется.
