# OWNERSHIP_CORE_SUBSET_R1

## Purpose

A finite deterministic ownership contract placed after the verified type layer. It defines the canonical semantic laws that future language adapters must lower into, instead of copying the accidental ownership rules of any one existing language.

## Canonical operations

- `read x` — non-consuming observation.
- `borrow_read x as r` — shared borrow; multiple shared borrows may coexist.
- `borrow_mut x as m` — exclusive mutable borrow; requires a mutable binding.
- `mutate x` — direct mutation of an unborrowed mutable binding, or mutation through its active exclusive borrow.
- `take x` — transfers ownership and changes the binding state to `MOVED`.
- `reinit x` — restores a moved mutable binding to `AVAILABLE` and increments its generation.
- `end_borrow r` — ends a lexical borrow.
- `escape_borrow r` — rejected unless the borrow is explicitly marked escapable by a later lifetime-capable layer.

## R1 invariants

1. A moved value cannot be read, mutated, borrowed, or taken again until legal reinitialization.
2. Shared read borrows may overlap each other.
3. An exclusive mutable borrow may not overlap any other borrow of the same owner.
4. A direct mutation may not occur while any borrow is active.
5. A take may not occur while any borrow is active.
6. Immutable bindings cannot be directly mutated, mutably borrowed, or reinitialized.
7. Non-escapable borrows cannot escape their owner lifetime.

## Proof strategy

The transition engine is tested in three independent ways:

- named semantic fixtures for each invariant;
- bounded differential enumeration against a separately implemented finite-state oracle for every operation sequence of length 0..4 over one owner in both mutable and immutable modes;
- comparable `swiftc` accept/reject probes for mutation and `inout` permission rules.

The Swift adapter also smoke-tests lowering of `borrowing`, `inout`, and `consuming`/`consume` surface intent into canonical `read | mut | take` events.

## Explicit non-claims

R1 does **not** claim standards-complete Swift, Rust, C++, Go, or TypeScript ownership/lifetime equivalence. In particular:

- no branch-sensitive move analysis;
- no partial/field moves;
- no closure capture lifetimes;
- no user-defined copyability inference;
- no ARC/destructor ordering model;
- no C++ post-`std::move` semantic equivalence;
- no claim that local `swiftc` independently proves canonical `take` use-after-move behavior.

Those are later contracts. Unsupported source-language ownership forms must remain explicit debt rather than silently passing.
