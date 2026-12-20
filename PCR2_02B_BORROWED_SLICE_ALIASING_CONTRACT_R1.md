# PCR2-02B — Borrowed Slice + aliasing/invalidation R1

Status: **PROVED partial subgate**. This does **not** close PCR2-02.

Analyzer-selected law: `Slice<T>` is a zero-allocation non-owning view over the single-owner `Vec<T>` storage proved by PCR2-02A. Many `read` slices may coexist. A `mut` slice is exclusive. While any slice is live the owner cannot resize, move or destroy the Vec. A shared slice also blocks owner writes; a mutable slice blocks owner element access.

A slice has an explicit lexical release boundary. Use after `release` is invalid. Range creation and slice indexing are checked. Borrow creation does not allocate or change allocator accounting. The owner regains normal access only after all live views are released.

Deferred to PCR2-02C: source-language `Vec/Slice` syntax, borrow lifetime inference in the compiler frontend, Typed Semantic IR/CFG/native end-to-end lowering, and integration with function calls. Therefore Production Core R2 remains **1/8 = 12.5%** after this micro-revision.
