# Prime R3-01B / R3-02: compatible finite contract API and typed path obligations

## Scope and compatibility

The existing `prime.contracts.finite.v1` sidecar and `own-verify-contracts` command are unchanged. Source-level capability `requires` is not repurposed. R3-01 closes for this opt-in **sidecar API**, not inline mathematical syntax. R3-02 closes for the explicit finite pure CPU scalar fragment of R3-01A, not arbitrary program verification. No compiler lowering, runtime enforcement, native or Wasm backend is changed.

New API in `compiler_lab.verification_conditions`:

- `build_verification_plan(sources, contract)` generates a source-bound `prime.contracts.paths.v1` plan; invalid/unsupported inputs raise errors.
- `verify_verification_plan(sources, contract, supplied_plan=None)` regenerates the plan, optionally checks exact canonical JSON SHA-256 identity of a supplied plan, replays it and returns `prime.contracts.paths.report.v1`. Invalid/unsupported inputs return BLOCKED. Plan generation alone is not a proof.
- `verify_plan_files(files, contract_file, plan_file=None)` is the file-oriented entry point. Duplicate JSON object keys are rejected.

```sh
python3 prime.py own-verify-vc examples/r3_contracts/clamp.prime \
  --contract examples/r3_contracts/clamp.contract.json --out vc-report.json
python3 -c 'import json; r=json.load(open("vc-report.json")); json.dump(r["plan"],open("vc-plan.json","w"),indent=2)'
python3 prime.py own-verify-vc examples/r3_contracts/clamp.prime \
  --contract examples/r3_contracts/clamp.contract.json --plan vc-plan.json
```

The CLI exits 0 only for PROVED; REFUTED/BLOCKED exit 1. `--plan` takes the plan object, not the whole report. Exact source-map keys (including file names passed to CLI), source contents, canonical sidecar and entry Semantic IR are bound into the plan. Relocation under different source-map keys requires regeneration. Hash identity is not authentication.

## Typed verification obligations

The generator type-checks all supported statements/expressions using the existing scalar contract frontend. It enumerates structural control-flow paths, including unreachable paths, and builds SSA-like evaluation slots specific to each path. Each assignment replaces the binding's slot; lexical branch locals are discarded at the join and changes to outer locals survive. Early returns terminate a path. Preconditions are evaluated in the original argument environment, postconditions in that environment extended by the returned scalar (`result`).

Each `evaluate` step declares result type and operation; `+,-,*` carry explicit `defined_i64` obligations. A `guard` declares the required Boolean value for a branch. `return` declares a defined typed result; `requires` and `ensures` identify each predicate. A structural fallthrough is represented by `missing_return` and cannot verify on an admitted execution. Every admitted tuple must reach exactly one matching return path, and every executed arithmetic operation must be defined. All precondition clauses are evaluated for each tuple; all postcondition clauses are evaluated on a matching return path. False clauses do not conceal undefined arithmetic in other clauses. Arithmetic after a mismatched guard is not evaluated. For a finite domain D, the checked statement is: for each x in D, all preconditions are defined; if all are true, exactly one path returns a defined typed value and all postconditions are defined and true. At least one x must be admitted.

Replay uses a separate typed-slot evaluator, compares the exact result for every reached return with the existing checked Semantic IR interpreter, and checks aggregate result/status/counterexample agreement with the REV43 finite checker (which also compares AST, Semantic IR and CFG). This shares the compiler and scalar frontend; it is **not** an independently trusted proof kernel. A supplied plan is never executed directly; it must match regeneration and the regenerated plan is replayed. A false postcondition yields REFUTED with arguments/result/failed indexes, overflow and unsupported constructs yield BLOCKED with diagnostic. No native preservation theorem is claimed.

## Explicit bounds

Int/Bool read parameters, Int/Bool result, pure CPU, no calls/loops/effects/capabilities/FFI/allocation. Predicates and domain limitations remain as in R3-01A (4096 tuples, up to 32 clauses each, max 4096 characters per predicate). At most 256 structural paths, 32768 total serialized steps, and 4000000 step-count times domain-size work budget; excess is BLOCKED. Repeated shared prefixes may be evaluated on several paths; `overflow_checks` counts replay evaluations, not unique program operations. No symbolic SMT solving, unrestricted domain, inductive invariant, inline syntax, external proof certificate, or general correctness claim. These limits are verification limits only; normal compilation is unaffected.

## Evidence

`tests/test_r3_verification_conditions.py` exercises branching, mutation, exact results, pre/post definedness, overflow boundaries, source/contract/plan tampering, malformed plans and CLI compatibility, plus injected incorrect arithmetic. `compiler_lab/r3_02_validation.py` and `examples/r3_02_validation_r1.json` record 14 explicit C220/C217 evidence conditions. The 22-case nested-path example covers three paths (5,6,11 cases). The existing clamp sidecar checks 201 tuples. `R3-03` remains open: design and independently replay a proof language with a documented trusted base. R3-04 through R3-06 remain open.
