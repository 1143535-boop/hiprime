# GPC-08 Portable WebAssembly Backend R1

Status: **PROVED**

## Canonical decision

The portable backend is an independent path: `CFG/SSA -> LLVM IR -> wasm32-unknown-unknown`, not a recompilation of the generated C11 backend. The proved R1 module is freestanding and requires no host imports/WASI.

The exported boundary is intentionally tiny: `own_entry: Int(...Int) -> Int`. Bool is supported internally. The finite subset includes arithmetic/comparisons, branches, while/phi loops, internal calls/modules and monomorphized constrained generics.

## Proof boundary

- 20 bounded source cases.
- 20 real WebAssembly executions through Node's WebAssembly runtime.
- Native C backend results are compared against AST, Semantic IR, CFG and Wasm results.
- Host imports: none.
- Deliberate LLVM arithmetic corruption is detected by the independent source oracle.

Optimization is deliberately **not** part of this gate. R1 compiles Wasm at `-O0`; optimizer correctness/performance is GPC-09.

Not proved here: WASI/browser APIs, foreign imports, threads, ADT/error runtime layouts, pointers, or a general cross-host Wasm ABI.
