# LANGUAGE_SEMANTIC_CONTRACT_R1

Revision 8 freezes the **semantic laws** of the future language before final surface syntax is chosen. The machine-readable authority is `LANGUAGE_SEMANTIC_CONTRACT_R1.json`.

## What “PROVED” means here

`PROVED` means the frozen R1 contract is internally consistent with the already verified Compiler Lab core, its required invariants pass deterministic checks, and each design decision survived a bounded PRIME C220 comparison inside an explicit candidate universe. It does **not** mean the language is globally optimal, standards-complete, or already implemented end-to-end.

## PRIME use

- C217 remains the dependency/proof reasoner.
- Revision 8 adds a byte-for-byte read-only snapshot of PRIME `C220` only for bounded hypothesis/Pareto selection.
- Prime source files are never modified.
- C220's original scientific rubric field names are mapped explicitly for language design:
  - `evidence_maturity` → compatibility with verified compiler-core evidence;
  - `translational_distance` → distance from the current proven semantic core (lower is better);
  - `falsifiability` → deterministic testability;
  - `toxicity_uncertainty` → hidden/unsafe semantic risk (lower is better);
  - `specificity` → precision/unambiguity;
  - `critical_unknowns` → unresolved semantic assumptions (lower is better).

C220's attack categories are likewise treated as fixed slots with explicit language-design meanings in `compiler_lab/language_design.py`. This is an adapter, not a claim that programming-language design is biomedical science.

## Frozen laws

### Values and types

- Static semantic types with local inference.
- Bindings are immutable by default.
- Value-first algebraic data: product + sum; identity/reference semantics are explicit.
- No ambient `null`: absence is `Option<T>`.
- No implicit semantic narrowing. Literal fitting is allowed only when exact and unambiguous.
- Public/module boundaries expose a canonical type + effect contract.

### Ownership

One semantic model:

- `read` — default, non-consuming access;
- `mut` — explicit exclusive mutation authority;
- `take` — explicit consuming ownership transfer.

Lifetimes should be inferred in ordinary code. A lifetime relation becomes surface-visible only if the compiler cannot prove it safely without additional information.

### Effects and capabilities

Functions are pure by default. Effects (`async`, `io`, `throw:E`, nondeterminism, later extensions) belong to callable semantics and propagate. Capabilities are **not effects**: they are authority requirements such as network/filesystem/unsafe/GPU/quantum access and may not be acquired or transferred silently.

### Errors

Recoverable failure is a typed `throw:E` effect carrying an ordinary typed error value. Handling the error removes that effect. There are no unchecked recoverable exceptions in safe R1 semantics. An unrecoverable trap is a separate invariant-failure path, not an alternative recoverable error channel.

### Concurrency

Concurrency is structured by default. `async` means possible suspension, not “create a thread”. Safe shared mutable state requires an isolated owner/region and explicit mutation authority. Detached lifetime, if added later, must be explicit rather than the default.

### Execution domains

`cpu`, `gpu`, and `quantum` are semantic execution domains. CPU is default. Cross-domain execution and capability transfer are explicit. Backends are replaceable and may not redefine source meaning.

### Generics

Generics are parametric and checked against explicit constraints. Arbitrary template code injection is not part of the semantic model. Specialization is an optimization and must preserve the generic program's observable semantics.

### Modules

Imports and exports are explicit; visibility is private by default; no implicit global namespace exists. Effectful module startup must appear as an explicit callable boundary instead of hidden cross-module initialization order.

## Bounded C220 decisions

Eight separate candidate universes are evaluated: values/types, ownership, effects/authority, errors, concurrency, execution domains, generics, and modules. Each universe has one selected non-dominated candidate in Revision 8. The exact hypotheses, rubric values, attack mapping and C220 output are stored in `examples/language_semantic_validation_r1.json`.

## Analyzer compatibility checks

The contract verifier additionally runs concrete existing engines to ensure the frozen laws are not merely prose:

- immutable mutation is rejected;
- `take` consumes and use-after-move is rejected;
- hidden IO is rejected from a pure caller;
- typed error handling eliminates a `throw:E` propagation;
- cross-domain capability transfer is mandatory;
- the same cross-domain call succeeds when transfer is explicit.

Generics/modules are frozen semantic requirements but are not claimed as implemented source-language subsystems yet.

## Next gate

`OWN_LANGUAGE_FRONTEND_R1`: choose a minimal grammar and build a real parser/frontend that lowers the new language source into the already verified semantic core. Syntax is now allowed to be designed, but only as a notation for this frozen contract.
