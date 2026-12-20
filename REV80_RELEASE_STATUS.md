# REV80 — ordered scalar effects and local collection operands

Base: exact PRIME_REV79_CANON_LOCAL.zip. Implementation is in `compiler_lab/pcr2_05c_collection_algorithms.py`.

- Recognize scalar-producing local Vec.pop/len, slice len, named collection indexing, and Bytes/Text scalar reads as operands. Preserve the source order when materializing a prefix before a collection reduction, including a mutating pop.
- Lower collection reductions in the index of a named Vec/Slice/fixed Array; in scalar arguments of supported local methods (push, set, slice, sliceMut, byteAt, scalarAt); and in the supported standalone mutation statements. The receiver is never copied or moved to a temporary. Inferred scalar declaration types are propagated to subsequent expansion. The existing semantic checks still validate all actual types, receiver mutability, borrow state, and bounds.
- No changes to the interpreter, native backend, mathematical libraries, or vendored analyzer. No interprocedural mut/take, aggregate ownership transfer, arbitrary effectful function calls, or generic-body expansion are claimed. Existing invalid-program diagnostic ordering can differ due to newly materialized scalar operands.

Evidence: 105 targeted/adjacent regression tests passed, including 23 new fixtures (local mutation and read order, three ownership rejections, first trap order, application inputs). See `examples/rev80_targeted.xml`. Valid executions were checked against AST, Semantic IR, CFG and available C11 compilers. New application `examples/rev80_apps/inventory.prime` was compiled through the public CLI and run with 0, 2 and 9; results 28, 48, 118, respectively. See `examples/rev80_apps/cli_evidence.json`.

The full exact REV80 suite remains open; earlier complete REV77 result is historical. General effect/affine arguments, interprocedural ownership transfer, full final regression, production signing, licensing and publication remain open. No missing chat-only changes are claimed recovered.
