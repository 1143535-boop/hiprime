# GPC-10 — Unified heterogeneous runtime contract — R1

Status: **PROVED**. Authority effect: **NONE**.

## Chosen model

C220 selects **one explicit heterogeneous execution boundary** instead of separate GPU/quantum surface languages, implicit auto-offload, or opaque dynamic device magic.

The boundary packet carries exactly the concepts already present in the language semantic core:

```text
domain
capability
capability transfer
ownership transfer
effects
operation + typed payload
```

R1 domains are `gpu` and `quantum`. The canonical authority names are `gpu-access` and `quantum-access`. A cross-domain request is rejected unless the caller both owns and explicitly transfers the target-domain capability.

## GPU reference contract

The finite GPU reference adapter proves three scalar operations (`int.add`, `int.mul`, `int.max`) over transferred `Int` values. This is a deterministic contract/reference adapter, **not** a physical GPU acceleration claim.

Evidence: **12 cases, 0 mismatches** against an independent scalar oracle.

## Quantum reference contract

The finite quantum adapter is an exact deterministic one-qubit reference model. It covers basis allocation, `X`, `H`, exact rational probability observation, and basis-state measurement. Qubit handles are linear resources:

- no clone/copy operation;
- quantum operations require `take` ownership transfer;
- basis measurement consumes the live handle;
- use-after-measure is rejected.

Evidence: **8 exact circuit cases, 0 mismatches**, plus explicit no-clone and consume-on-measure checks.

This does **not** claim physical QPU equivalence, noise modeling, multi-qubit entanglement, stochastic superposition measurement, hardware calibration, or vendor runtime support.

## Replaceability

The same validated GPU request envelope was executed through two independent adapter implementations with identical observable results on 4 bounded cases. Device-specific execution therefore sits behind the contract rather than changing source-language semantics.

## Negative boundaries

R1 explicitly rejects missing capability, missing capability transfer, unknown domains, unsupported transfer modes/effects, ABI mismatch, unknown operations, and non-linear quantum transfer.

## General-Purpose Core result

Closing GPC-10 completes **General-Purpose Core R1: 10/10 = 100%**. This still does not mean production-language completeness.

C220's next bounded direction after GPC-10 is **value records + collections**. A new R2 percentage is intentionally not assigned until a finite Production Core R2 gate set is separately frozen.
