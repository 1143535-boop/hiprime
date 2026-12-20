# CFG_SSA_SUBSET_R1

## Purpose

Deterministically lower a finite **Typed Semantic IR** body subset into a verified control-flow graph in SSA form. This is an internal compiler contract, not a standards-complete source-language frontend.

## Supported structured Semantic IR

- typed parameters;
- typed constants and variable references;
- `add | sub | mul | eq` expressions;
- `let` and reassignment of already-defined bindings;
- structured `if/else`;
- `return`;
- explicit `type`, `ownership`, and `effects` annotations on produced values.

## Required CFG/SSA invariants

- every reachable basic block has exactly one terminator in the model (`jump | branch | return`);
- every SSA value has one definition;
- non-phi uses are dominated by their definitions and same-block uses occur after definition;
- branch joins create phi values when reaching versions differ;
- a phi has exactly one incoming value for every CFG predecessor;
- each phi incoming definition dominates the corresponding predecessor edge;
- branch condition is `Bool`;
- return type is preserved;
- `type`, `ownership`, and `effects` metadata survive lowering and are independently checked by the verifier.

## Evidence R1

- deterministic lowering fixtures including straight-line, arithmetic, branch and nested branch programs;
- independent dominance oracle based on intersection of all simple entry-to-block paths;
- dual interpreters: structured Semantic IR and generated CFG/SSA are compared on bounded inputs;
- mutation tests deliberately corrupt phi predecessors, block terminators and semantic annotations; verifier must reject all mutations.

## Explicit exclusions

R1 does **not** prove loops, loop-header phi construction, exception/unwind CFG edges, memory SSA, closure CFGs, async state-machine lowering, source-level standards completeness, optimizer correctness, or backend equivalence.
