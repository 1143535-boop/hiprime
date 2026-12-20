# GPC-02 — Loops + Block Lifetimes R1

Status: **PROVED on the finite R1 contract**.

## Analyzer-selected surface

C220 compares several primitive-loop designs under the project rubric (simplicity, understandability, speed, universality). The unique bounded survivor is a single primitive:

```text
while condition {
    ...
}
```

`for` is deliberately deferred. Without a frozen iterator/generic contract, making `for` primitive would either duplicate iteration semantics or create temporary rules that later need breaking changes.

R1 also adds ordinary comparisons: `==`, `!=`, `<`, `<=`, `>`, `>=`.

## Lifetime law

A binding declared inside `{ ... }` exists only inside that lexical block. It may be used by later statements in the same block, but it does not enter the outer environment. R1 rejects shadowing of an already-visible binding rather than hiding it implicitly.

```text
mut total: Int = 0
mut i: Int = 0
while i < n {
    twice: Int = i * 2
    total = total + twice
    i = i + 1
}
// twice is not visible here
```

## Compiler law

For every outer value assigned by a loop, lowering creates a loop-header SSA `phi` carrying the value from the preheader and from the backedge. Type, ownership and effect annotations must be identical and preserved. Loop-local bindings never appear in the loop exit environment.

This gives a deterministic basis for later flow-sensitive `mut/take` ownership joins without exposing SSA concepts to the programmer.

## Proved finite execution subset

- pure synchronous host-CPU `Int | Bool | Void`;
- `while` with Bool condition;
- arithmetic and comparison expressions;
- nested `if` inside loops;
- block-local declarations in branches and loop bodies;
- loop-carried mutation of outer bindings;
- existing GPC-01 exact typed read-only calls and explicit modules;
- lowering through Semantic IR → CFG/SSA → linked C11 executable.

## Explicitly deferred

- `for`, ranges and iterator protocols;
- `break` / `continue`;
- proof of termination;
- interprocedural `mut/take` transfer;
- partial/field moves and richer lifetime regions;
- exception/unwind loop edges;
- optimizer loop transformations.

## Evidence

- C220 uniquely selects `H_WHILE_PRIMITIVE` for GPC-02;
- 4 valid loop/lifetime fixtures;
- 20 bounded source input cases;
- 2 real host C toolchains;
- 40 compiled executable runs;
- AST / Semantic IR / CFG / executable equivalence with 0 mismatches;
- 6 negative loop/lifetime boundaries rejected;
- deliberate corruption of a loop-carried `sum` phi detected against the independent source AST oracle;
- C217: `r_gpc02_loops_block_lifetimes = PROVED`;
- after GPC-02, C220 uniquely selects **GPC-03: algebraic data + Option + match** as the next feasible gate.
