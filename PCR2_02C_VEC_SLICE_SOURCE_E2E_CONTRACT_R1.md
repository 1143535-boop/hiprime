# PCR2-02C — Vec/Slice source + end-to-end contract R1

Status: **PROVED** on the finite executable subset. Authority effect: **NONE**.

## Surface

```text
mut v: Vec<Int> = Vec(x, x + 1)
v.push(x + 2)
s: Slice<Int> = v.slice(0, 2)
y: Int = s[0]
s.release()

m: MutSlice<Int> = v.sliceMut(0, 1)
m.set(0, 99)
m.release()
```

The surface is only a human-readable projection of PCR2-02A/02B. `Vec<T>` remains the single owner; `Slice<T>` is a shared read borrow; `MutSlice<T>` is an exclusive mutable borrow.

## Proven lowering

`source -> AST -> Typed Semantic IR -> CFG/SSA -> C11 -> native executable`

The validator executes 20 bounded source cases across two real host C toolchains (40 binaries) with zero AST/Semantic IR/CFG/executable mismatches. Eight invalid source programs are rejected, including mutation while borrowed, owner read during mutable slice, double release and use-after-release. A real out-of-bounds dynamic index reaches the native bounds guard and terminates with `INDEX_ERROR`.

## Memory model

Native `Vec<Int>` uses owned C11 heap storage with geometric growth and checked `realloc`; OOM is explicit. Slices are `{data,len}` views and allocate no storage. Native function exit frees function-local owned Vec storage.

## Deliberate boundaries

R1 proves function-local `Vec<Int>`, `Slice<Int>`, and `MutSlice<Int>`. Collection values in function signatures, general element types, nested-control-flow borrow lifetimes, automatic non-lexical borrow end, source-level allocator injection, and Wasm collection lowering remain future work.
