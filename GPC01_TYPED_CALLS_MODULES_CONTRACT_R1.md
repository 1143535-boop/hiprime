# GPC-01 — Typed Calls + Explicit Modules R1

Status: **PROVED on the finite R1 contract**.

This is the first analyzer-selected post-MVP gate toward a general-purpose core. PRIME C220 is used only as a bounded Pareto selector under an explicit mapping to four project goals: simplicity, understandability, speed, and universality. PRIME C217 proves the dependency/evidence gate. Neither solver has authority over the project and no global-optimum claim is made.

## Human-facing law

- A file declares a module: `module math`.
- Cross-module use is explicit: `import math` then `math.inc(x)`.
- Imported names are **not** silently injected into the local namespace.
- Functions are private by default; only `export fn` is callable from another module.
- Same-module calls may use the short name: `helper(x)`.
- R1 call resolution is exact and non-overloaded.

Example:

```text
// math.lang
module math
export fn inc(x: Int) -> Int { return x + 1 }

// app.lang
module app
import math
export fn main(x: Int) -> Int { return math.inc(x) * 2 }
```

## Proved finite execution subset

- `Int | Bool | Void` ABI types;
- pure synchronous `cpu` functions;
- exact argument count and type equality;
- read-only interprocedural parameters;
- acyclic call graph;
- multi-function programs across one or more explicitly imported modules;
- cross-module private/export enforcement;
- call expressions lowered into Typed Semantic IR and CFG/SSA `call` instructions;
- all linked functions emitted into one portable C11 translation unit for the R1 proof backend.

## Explicitly deferred

- recursive/cyclic call graphs;
- interprocedural `mut` / `take` transfer and flow-sensitive ownership joins;
- effectful/capability/device calls;
- overloads and generic instantiation;
- re-exports, aliases, package discovery, dynamic linking;
- function values/closures and virtual/member dispatch.

Unsupported cases must be rejected or marked unsupported; they cannot count as successful compilation.

## Evidence

- bounded C220 selection chooses `H_TYPED_CALLS_MODULES` as the unique next-feature survivor;
- 4 valid multi-function/module fixtures;
- 20 bounded source input cases;
- 2 real host C toolchains;
- 40 compiled executable runs;
- four-way AST / Semantic IR / CFG / executable equivalence with 0 mismatches;
- 8 negative module/call boundary cases;
- deliberate linked Semantic IR call-target corruption detected by an independent source AST oracle;
- C217: `r_gpc01_typed_calls_modules = PROVED`.
