# PCR2-01 — Value records + fixed inline arrays

Status: **PROVED** on the declared finite subset.

## Source model

```text
record Pair {
    left: Int
    right: Int
}

fn pick(a: Array<Int, 3>, i: Int) -> Int {
    return a[i]
}

fn main(x: Int) -> Int {
    p := Pair(x, x + 1)
    a := [x, x + 1, x + 2]
    return p.left + pick(a, 2)
}
```

Records are values, not hidden references. PCR2-01 proves 1–8 `Int|Bool` fields. Fixed arrays are homogeneous inline `Array<Int|Bool,N>` with `1 <= N <= 16`. Array indexing is bounds-checked; constant out-of-range indices are rejected before codegen and dynamic out-of-range indices trap deterministically at runtime.

The native C11 backend emits structs and inline array storage. The proof source contains no `malloc/calloc/realloc`; heap allocation belongs to PCR2-02. Aggregate FFI ABI, nested aggregate fields, generic records, projection mutation and dynamic arrays are outside PCR2-01.

Evidence: 20 bounded source cases × 2 real native toolchains = 40 executions, zero semantic mismatches across AST → Semantic IR → CFG/SSA → executable; 10 negative boundary tests; explicit runtime bounds-failure test; C217 status `PROVED`.
