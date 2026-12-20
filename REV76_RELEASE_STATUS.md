# REV76 — local audit candidate (2026-12-20)

Input: PRIME_REV76_MULTI_WORKING.zip, 487 entries, ZIP CRC valid. Embedded REV75 manifest omitted the new test and had a changed collection module. No source files missing against that manifest.

Changes: preserve uploaded multi-argument implementation; dispatch nested multi-argument calls under unary wrappers without imposing Int on the wrapper result. Update canonical state, launcher and stale top-level revision/next-blocker pointers. No backend or vendor analyzer changes.

Evidence: 46 targeted tests passed (PCR2-05, REV74–76); native clang and cc, plus AST/Semantic IR/CFG. Initial working-tree full run: 380 passed, two failed (canonical manifest and clean install) because the REV75 manifest was stale. The targeted suite was rerun after the code fix. This initial run is not an exact final archive full-suite replay.

Limits: scalar integer prefix only, general effectful call ordering and arbitrary expression contexts not certified. Ordinary calls with filesystem effects are outside the current runtime call boundary. Public distribution, production signing, author-side acceptance, and exact final full-suite replay remain open. Historical release evidence is not evidence for the entire current revision.

After canonicalization: 4/4 canonical and clean-install regression tests passed; C217 canonical audit 5/5 PROVED (structural/transfer scope only). See examples/rev76_release_regression.xml.
