# PCR2-02A — Owned Vec + allocator contract R1

Status: **PROVED partial subgate**. This does **not** close PCR2-02.

Analyzer-selected law: one owned growable `Vec<T>` storage model with geometric capacity growth, checked indexing, explicit `take` move, deterministic destroy/free, and allocator-budget OOM with rollback. No GC and no reference counting are part of the contract.

Finite proof scope: `Vec<Int>`-style element semantics, capacity sequence `0→4→8→…`, `push/pop/get/set`, single-owner move, exact destruction and deterministic allocator accounting. Failed growth leaves the previous allocation and contents valid.

Deferred to PCR2-02B: borrowed `Slice<T>`, shared/exclusive borrow conflicts, resize-vs-slice invalidation, source-language `Vec/Slice` syntax and end-to-end native lowering. Therefore Production Core R2 remains **1/8 = 12.5%** after this micro-revision.
