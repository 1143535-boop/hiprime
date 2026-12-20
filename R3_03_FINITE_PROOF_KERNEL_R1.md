# Prime R3-03A — independent finite proof certificate replay

## Scope

The new checker `compiler_lab/proof_kernel.py` is a standalone Python standard-library module. It imports no compiler, verification-condition generator, certificate producer, C217 or C220. It proves a **finite typed path plan relative to an externally trusted plan SHA-256**, not an arbitrary source program, an unbounded theorem or a native executable. This is exhaustive certificate replay, not an interactive proof assistant, dependent type theory, SMT or induction. The ordinary compiler and existing R3-01/02 interfaces remain unchanged.

## Proof format and rules

The JSON object `prime.proof.finite.v1` has exactly `schema`, `plan` (a `prime.contracts.paths.v1` object) and `rows`. Each row has exactly `args`, `path` and `result`. The order is Cartesian enumeration in parameter-list order; Int ranges are inclusive, Bool order follows the supplied list. Only tuples satisfying all preconditions have rows. There is exactly one row per admitted tuple. The kernel recomputes all values independently, rejects unknown operations, undefined slots, duplicate slots, inconsistent types, wrong obligation tags, invalid guards, invalid return or predicate ordering, reachable fallthrough, multiple or absent matching paths, false postconditions and nonvacuous-coverage violations. Boolean values are not Int values. Signed Int64 addition, subtraction and multiplication are defined only within bounds. A mismatched guard stops replay on that path. All predicates on an executed path are checked, including arithmetic in later clauses even if an earlier clause is false. Every row must match the recomputed arguments, path and result exactly, without extra fields, omissions, duplication or reordering. The checker returns PROVED only on complete nonempty replay; rejection is BLOCKED, not a proof of the negation.

Bounds: at most 128 parameters, 4096 Cartesian cases, 256 paths, 32768 total steps, 4000000 step-count times domain-size work, 16 MiB per JSON file read. Duplicate JSON keys and nonfinite constants are rejected. These are stated API bounds, not a general resource-exhaustion proof. Programmatic object APIs do not impose the file-size bound. Only pure CPU scalar Int/Bool functions of the existing acyclic R3 fragment are supported through the source adapter. No cycles, calls, effects, capabilities, FFI, general heap programs or native preservation theorem.

## Trust boundary

The certificate producer (`compiler_lab/proof_certificates.py`) is untrusted with respect to replay. It uses the existing R3-02 verifier and evaluator to produce rows. The source adapter regenerates the plan with the existing frontend and VC generator and passes its digest to the independent kernel. For standalone replay the caller must obtain this digest from a separately trusted source. A digest copied from an untrusted certificate does not authenticate the intended program or contract. The trust base for plan-level acceptance consists of the checker, its Python runtime/stdlib and a trusted plan digest. Source-level interpretation additionally trusts the frontend and plan generator. R3-04 remains open to address the translation gap. C220 chooses a bounded design and C217 records explicitly supplied evidence; neither is used as the independent proof checker. Their PROVED label is finite evidence status, not a formal proof of kernel soundness.

## Usage

From the project root:

```sh
python3 prime.py own-proof examples/r3_contracts/clamp.prime \
  --contract examples/r3_contracts/clamp.contract.json --out proof-report.json
python3 -c 'import json; r=json.load(open("proof-report.json")); json.dump(r["certificate"],open("certificate.json","w"),indent=2)'
python3 prime.py own-proof examples/r3_contracts/clamp.prime \
  --contract examples/r3_contracts/clamp.contract.json --certificate certificate.json
```

The first command produces a report with `certificate` and `plan_sha256` on success; the last regenerates the trusted plan from the source and sidecar, then verifies the supplied certificate. Use the same source-map keys; different file names require regeneration. Exit 0 means PROVED; rejection exits 1. To run the standalone checker on a certificate after independently obtaining the expected plan digest:

```sh
python3 -I compiler_lab/proof_kernel.py certificate.json \
  --trusted-plan-sha256 "$TRUSTED_PLAN_SHA256"
```

## Evidence

`tests/test_r3_proof_kernel.py` covers independent execution, exact certificate row validation, trusted-plan/source/contract binding, malformed structure, Bool and nullary inputs, false postconditions, overflow and vacuity. `compiler_lab/r3_03_validation.py` and `examples/r3_03_validation_r1.json` record 10 finite C220/C217 evidence conditions, including 201-input standalone replay. R3-03 closes only in the specified finite scope. R3-04/05/06 and public publication remain open.
