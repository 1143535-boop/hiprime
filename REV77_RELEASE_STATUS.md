# REV77 — local release candidate (2026-12-20)

Input: canonical PRIME_REV76_CANON_LOCAL.zip. Changes confined to collection argument lowering, signed Int64 reference evaluation, release metadata and added applications/tests. Native C11 and Wasm emitters, mathematical libraries and vendor analyzers are unchanged.

- Multiple-argument lowering now handles known Int/Bool scalar prefixes, including pure concrete local scalar calls and nested collection calls. Existing type/borrow checking is authoritative. Imported/generic/effectful/affine argument prefixes are not generalized.
- AST, Semantic IR and CFG evaluators (linked and standalone) now trap add/sub/mul overflow with OverflowError(INT64_OVERFLOW), matching native C11 trap boundaries. Previously Python arbitrary precision concealed failure ordering. The mathematical host libraries are not restricted to Int64. Out-of-range Python API arguments and universal backend equivalence are not certified.
- Two complete Prime CLI applications under examples/rev77_apps: inventory aggregation with lexical borrowing and mutation; distinguishable first-failure order (bounds vs overflow). CLI builds and five actual process invocations recorded in cli_evidence.json.
- Targeted suite: 49 passed, see examples/rev77_targeted_regression.xml. Independent expected values and C11 execution complement the shared Python overflow helper. No general effect-order proof is claimed.
- Full final archive regression is to be recorded in the accompanying external validation report (avoids self-referential archive evidence). Public release, licensing, production signing, author acceptance, broader platform and effect/ownership coverage remain open.
