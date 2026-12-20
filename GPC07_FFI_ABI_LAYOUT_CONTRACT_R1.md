# GPC-07 — FFI + ABI + explicit scalar layout R1

Status: **PROVED on the finite GPC-07 R1 subset**.

## Selected law

The language exposes foreign C calls through one explicit boundary:

```text
extern c fn cadd(a: Int, b: Int) -> Int = "ffi_add_i64"

export fn main(x: Int) -> Int requires unsafe {
    return cadd(x, 7)
}
```

`extern c` declares the ABI and exact external symbol. Calling it requires the already-existing `unsafe` capability at the direct caller. The declaration itself does not silently import authority.

## Proved ABI subset

R1 proves one stable scalar boundary:

- language `Int` ↔ C `int64_t`;
- signed 64-bit value representation;
- pass/return by value;
- generated C emits `_Static_assert(sizeof(int64_t) == 8, ...)`;
- target alignment is recorded as `_Alignof(int64_t)` and independently probed for both host toolchains.

This is intentionally **not** a claim that arbitrary C structs have a universal layout.

## Lowering

```text
own source extern declaration
        ↓
typed extern signature + symbol manifest
        ↓
ordinary typed call in Semantic IR / CFG
        ↓
C prototype: extern int64_t symbol(int64_t, ...)
        ↓
native linker resolves foreign object
```

No dynamic FFI dispatcher, reflection table, header parser or hidden boxing is required.

## Safety boundary

A direct foreign call without `requires unsafe` is rejected deterministically. The proved R1 boundary also rejects:

- non-C ABIs;
- Bool/aggregate/pointer ABI types;
- `mut`/`take` FFI parameters;
- generic extern declarations;
- invalid external symbol names;
- `attempt` over extern calls;
- an extern function as process entry.

## Evidence

- C220 uniquely selects explicit `extern c` + exact scalar ABI + `unsafe` over implicit header import, automatic coercion and dynamic universal FFI.
- 4 valid program families.
- 20 bounded input cases.
- 2 independent host C toolchains (`clang`, `cc`).
- 40 native foreign-linked executable runs.
- 0 result mismatches.
- both toolchains report `sizeof(int64_t) = 8`, signed, and the same target alignment;
- 8 negative boundary cases reject;
- deliberate foreign-symbol corruption is detected by the native linker.
- C217 proves `r_gpc07_ffi_abi_layout`.

## Practical build path

The public program builder can pass explicit foreign C/object inputs to the host linker:

```text
python -m compiler_lab.cli own-program-compile app.lang --entry app.main --exe app.out --link foreign.c
```

A Revision 17 regression build linked a real `foreign.c`; running the generated executable with input `5` produced `RESULT:I:12`.

## Explicit non-goals

Pointers, borrowed references, aggregate/record layout, unions, callbacks, varargs, C header ingestion, ownership transfer across FFI, exception/async crossing the C boundary and cross-target aggregate ABI are deferred.

The purpose of R1 is to freeze the boundary law before widening it.
