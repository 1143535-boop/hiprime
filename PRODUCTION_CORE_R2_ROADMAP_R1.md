# Production Core R2 — finite analyzer-defined roadmap

C220 selected the balanced value-first roadmap under simplicity, understandability, speed and universality. This is a finite production-foundation roadmap, not a claim that language evolution ends at R2.

1. **PCR2-01 — value records + fixed arrays — PROVED.**
2. **PCR2-02 — slices + dynamic collections + allocator — PROVED.**
3. **PCR2-03 — UTF-8 text + bytes — PROVED.**
4. **PCR2-04 — deterministic resource finalizers + I/O — PROVED.** 04A proves exactly-once lexical finalization; 04B proves the owned File/capability/effect/typed-error model; 04C proves source → IR → CFG → native File I/O with automatic `fclose`.
5. **PCR2-05 — iterators + `for` + collection algorithms — PROVED (finite reconstruction).** 05A iterator law/manual `next()` is PROVED; 05B `for` reconstructed and validated from verified REV30 (not the original historical REV31); 05C `sum()`/`count()` reconstructed and validated through the identical iterator law; historical REV32 bytes remain unavailable. `for` must be syntax sugar over the same iterator contract, not a second loop semantics.
6. **PCR2-06 — package/build + incremental compilation — PROVED (finite reconstruction).**
7. **PCR2-07 — diagnostics/debug metadata/tooling — PROVED (finite reconstruction).**
8. **PCR2-08 — cross-platform hardening/fuzzing/compatibility — PROVED (bounded native/Wasm contract).**

Current counter: **8 / 8 = 100% of finite R2 gates**.

Next short cycle: **release candidate packaging and clean-install verification (post-R2)**.

## RECON revision 33 (2026-12-13)

PCR2-06A local package manifest/graph + deterministic whole-program cache proved in finite reconstructed contract. PCR2-06 remains OPEN (object-level incremental compilation, ABI handling and concurrent writes not done). Counter 5/8 = 62.5%. Next 06B. The historical REV33 is unavailable.

## RECON revision 35 (2026-12-13)

PCR2-06A/B/C finite reconstructed subgates PROVED. C11 scalar public ABI headers/JSON and optional exact-signature baseline checking are verified by 21 targeted pytest and local C220/C217 replay. Parent PCR2-06 still OPEN, R2 5/8. Next 06D concurrent cache writer exclusion. Older original REV35 bytes unavailable.

## RECON revision 36 (2026-12-13)

Finite POSIX cooperating writer lock 06D proved via cross-process native execution and read-only analyzer C220/C217; 06A/B/C continue proved on reconstructed branch. Parent 06 OPEN, R2 5/8. Next 06E pinned compiler identity.


## RECON revision 41 (2026-12-18)

RECON REV41: finite PCR2-08A native/Wasm compatibility and bounded malformed-input validation; fixed parser recursion overflow, malformed manifest/lock JSON and optimized Wasm __multi3 link failure. 166 source scenarios, 36 malformed rejections, 80 backend executions, 96 helper pairs; 20 targeted pytest PASS, C220/C217 PROVED. R2 8/8 finite, release candidate remains OPEN.

Linux x86_64 GCC 14.2 and Clang 17 native C11, freestanding wasm32-unknown-unknown Clang 17 O0/O2 in Node 22.16, frozen scalar fixtures only; bounded seeded malformed-source/JSON tests and specific __multi3 helper. No Windows/macOS, unrestricted fuzz proof, arbitrary resource limits, full Wasm language, all optimized runtime helpers, or commercial-release claim.
