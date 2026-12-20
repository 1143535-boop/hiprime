# EFFECT_CAPABILITY_SUBSET_R1

Детерминированный effect/capability core для Compiler Lab.

## Проверяемые законы

- Effects распространяются по call graph до фиксированной точки, включая рекурсивные циклы.
- `async` требует явного `await` на вызове и остаётся эффектом вызывающей функции.
- `throw:E` требует `try` либо явного handler; необработанный throw распространяется дальше. `throw:*` покрывает конкретные error effects.
- `io` и `nondeterministic` распространяются как обычные typed effects.
- `unsafe` и другие authority-права представлены capabilities, а не неявными глобальными режимами.
- Capability не распространяется молча: вызывающая сторона должна уже иметь право или получить явный локальный grant.
- Переход между execution domains `cpu | gpu | quantum` требует явного `transfer`.
- Capability при cross-domain вызове также должна быть явно указана в `transfer_capabilities`.
- Скрытый effect в теле callee не исчезает из анализа из-за неверной декларации: propagation использует union declared+inferred requirements.

## Что R1 не утверждает

- flow-sensitive `do/catch`/handlers;
- effect polymorphism и higher-order effect rows;
- error subtyping/union normalization;
- стандарто-полную async/error/unsafe семантику Swift/Rust/C++/Go/TypeScript/Python;
- scheduler/runtime semantics;
- физическую эквивалентность GPU/quantum backend.

## Evidence

- 22 детерминированных semantic fixtures;
- независимая truth-table/oracle матрица: 40 случаев, 0 расхождений;
- 6 Swift async/throws fixtures: source adapter == `swiftc` accept/reject;
- 4 дополнительных reference fixtures для contextual `await` в TypeScript/Python.

`e_effect_checker=VALID` относится только к этому контракту.
