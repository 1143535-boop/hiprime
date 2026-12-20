# BACKEND_EQUIVALENCE_CONTRACT_R1

## Purpose

Prove a finite, executable lowering path from verified `CFG_SSA_SUBSET_R1` into a real host backend without claiming standards-complete native code generation.

## Contract

`PORTABLE_C_BACKEND_SUBSET_R1` accepts only a CFG that already passes `verify_cfg_ssa` and supports:

- types: `Int`, `Bool`, `Void`;
- SSA operations: `const`, `bind`, `assign`, `add`, `sub`, `mul`, `eq`, `phi`;
- control flow: `jump`, `branch`, `return`;
- acyclic CFG inherited from `CFG_SSA_SUBSET_R1`;
- function-level effect boundary preservation;
- exact backend annotation manifest for SSA `type`, `ownership`, `effects`, definition location and kind.

The generated artifact is C11. Validation compiles it using locally available real C toolchains and executes the resulting process.

## Observable semantics

For every declared validation input, all three observations must agree:

1. Typed Semantic IR interpreter result;
2. verified CFG/SSA interpreter result;
3. compiled C executable result.

The executable also emits the function effect boundary, which must equal the CFG function effect set. The backend artifact verifier separately requires exact parameter ABI metadata and SSA annotation metadata.

## Bounded integer rule

The proof inputs are deliberately bounded so no signed integer overflow occurs. This revision does **not** prove C signed-overflow equivalence or arbitrary-width integer semantics.

## Negative evidence

The validation must also show that:

- invalid CFG is refused before code generation;
- corrupted annotation metadata is detected;
- corrupted effect-boundary metadata is detected;
- a deliberately semantically corrupted generated C program is caught by differential execution.

## Explicitly outside R1

Loops, unwind/exception edges, memory SSA, optimizer correctness, external ABI compatibility, arbitrary integer overflow, GPU/NPU lowering, quantum lowering, and standards-complete source-language backend equivalence.
