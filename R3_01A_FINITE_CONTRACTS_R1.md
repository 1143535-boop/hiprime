# Prime Verified Core R3 — R3-01A: finite function contracts

Status: finite contract PROVED; parent R3-01 remains OPEN.

## Compatibility

Prime already uses source-level `requires clock` for capability requirements. Its meaning is preserved; `with` (typed effects) and `on` (execution domains) are not modified. Mathematical `requires`/`ensures` live in an explicit JSON sidecar. A normal compile does not automatically verify or enforce this sidecar. Verification is a separate, opt-in command. No source grammar or existing backend is changed.

## Example

`examples/r3_contracts/clamp.prime` and `clamp.contract.json`:

```sh
python3 prime.py own-verify-contracts examples/r3_contracts/clamp.prime \
  --contract examples/r3_contracts/clamp.contract.json --out contracts-report.json
```

The contract schema is `prime.contracts.finite.v1`, with keys `entry`, `domains`, `requires`, `ensures`. `entry` names the canonical module.function. Every parameter has a finite domain; Int has inclusive min/max, Bool a nonempty list of distinct true/false values. Maximum Cartesian product: 4096 input tuples. Every `requires` clause must be true to admit an input. Every `ensures` clause must be true on an admitted input; postconditions can refer to the entry arguments and `result`. Empty preconditions mean true. At least one postcondition is required.

## Exact scope

Compiler-accepted pure CPU entry function, read-only scalar Int/Bool parameters, scalar result, no function calls, no loops, no effects, no capabilities, no FFI or dynamic allocation. Supported Semantic IR: scalar literals, bindings, assignment, arithmetic +,-,*, typed equality/order, if/else, return. All branches are checked for supported operations; all executed arithmetic must fit signed 64-bit Int. Predicates use the existing expression lexer/parser with a strict typed subset and no calls. No vacuous proof: at least one tuple must satisfy preconditions. No sampling. Each admitted tuple is executed through a restricted independent checked interpreter and compared with AST, Semantic IR and CFG execution. Results are type-sensitive. Undefined arithmetic, unsupported syntax, malformed sidecars, excessive domain or disagreement are BLOCKED; a false postcondition yields REFUTED with an exact argument/result witness. PROVED requires full enumeration and non-vacuity. Reports include source SHA-256, canonical JSON contract SHA-256, entry Semantic IR SHA-256 and normalized predicate IR with domain metadata. These hashes are identity checks, not signatures or proof terms. CLI exits 1 for REFUTED/BLOCKED, 0 for PROVED.

## Evidence and exclusions

`compiler_lab/r3_01a_validation.py` and `examples/r3_01a_validation_r1.json` replay 10 explicit C220/C217 evidence conditions. `tests/test_r3_finite_contracts.py` exercises positive, negative, malformed and native regression scenarios. The clamp example checks all 201 values in [-100,100]. Selected real C11 cases serve as regression tests, not a native preservation theorem. This is finite exhaustive satisfaction relative to the stated interpreter/compiler semantics, not AnTT-equivalent general theorem proving, a mechanized proof of the interpreter, inductive invariants, overflow proof outside the domain, a proof-carrying executable or an automatically enforced runtime check. R3-01 inline syntax and general contracts remain open. R3-02 general VC generation, R3-03 trusted proof kernel, R3-04 semantic-preservation proof, R3-05 research math libraries and R3-06 symbolic quantum algebra integration remain open.
