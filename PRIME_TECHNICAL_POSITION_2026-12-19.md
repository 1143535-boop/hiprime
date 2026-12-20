# Prime: technical position for an evidence-based publication

Date: 2026-12-19. Baseline: Prime 0.1.0rc1 / RECON REV42, immutable archive. Development snapshot: 0.1.0rc2.dev1 / RECON REV43, R3-01A. This is not a stable release or a claim of superiority over Rattle. No source code from Rattle has been imported.

## Problems addressed in Prime (finite contracts)

| Problem | Implemented solution | Evidence / boundary |
|---|---|---|
| Ambiguous names, unsafe mutation, move/borrow conflicts | Static name/type analysis, read/mut/take ownership and exclusive mutable borrow checks | `OWNERSHIP_CORE_CONTRACT_R1.md`, `TYPE_CONSTRAINT_CONTRACT_R1.md`; not Rust-equivalent complete lifetime semantics |
| Hidden effects / implicit authority | Fixed-point effect propagation; explicit `with` for async/io/throw/nondeterministic; `requires` for capabilities; `on` for domain | `EFFECT_CAPABILITY_CONTRACT_R1.md`, `OWN_LANGUAGE_FRONTEND_CONTRACT_R1.md`; finite effect/capability analysis, no effect polymorphism/full handler calculus |
| Incorrect code lowering | AST, Typed Semantic IR, CFG/SSA and C11 comparison; small checked SSA optimizer | `OWN_LANGUAGE_END_TO_END_CONTRACT_R1.md`, `GPC09_OPTIMIZER_PERFORMANCE_PROOFS_CONTRACT_R1.md`; bounded differential evidence, not universal compiler correctness |
| Collections, text, file resources and iteration | Value records, fixed arrays, Vec/slices, UTF-8/Bytes, deterministic finalization, typed file I/O, Vec<Int> for/sum/count | PCR2-01 through PCR2-05 contracts; restricted runtime/types and error model |
| Repeated whole-package compilation and stale dependencies | Local import DAG; object cache for scalar ABI, dependent invalidation, ABI manifests, cooperating writer exclusion | PCR2-06A/B/C/D; not arbitrary module layout or distributed cache |
| Unnoticed toolchain/source drift | Explicit native compiler pin; local source/toolchain/backend lockfile | PCR2-06E/F; not signed or hermetic cross-machine reproducibility |
| Difficult error localization | Stable diagnostic JSON and function/CFG-block C11 line map | PCR2-07A/B; no full DWARF/statement mapping |
| Malformed inputs / missing Wasm runtime helper | Bounded fuzz/hardening and native/Wasm fixture matrix | PCR2-08A; Linux GCC/Clang, freestanding wasm32 + Node; Windows/macOS not verified |
| Installation and reproducibility | Offline full-source isolated venv, launcher, manifest verification | RC1 finite installation test; system C toolchains/Node are external |
| Incorrect functional claims | New sidecar `requires`/`ensures` with exhaustive finite domain, non-vacuity, checked arithmetic, counterexamples and normalized obligations | R3-01A only, no general proof assistant or universal theorem |

## Rattle: published research and Prime's existing response

Primary source: https://github.com/anthropics/rattle (README, Overview, Security considerations and Open questions, consulted 2026-12-19). Rattle's AnTT contracts and verified backend go beyond Prime's current finite verification. Its README states that frontend source-to-MIR translation is trusted, the proofs end at an x86/Linux model, and the project is a research preview. We have not built Rattle or measured comparative performance.

| Open question in Rattle README | Prime existing design or implementation | What remains for Prime |
|---|---|---|
| Unified surface effect system | Typed effects, distinct capabilities and explicit domains already present in original frontend and effect core | Full polymorphic effects and handler calculus, stronger proof of effect soundness |
| Contract readability | Simple scalar expressions in a separate finite contract; existing capability `requires` unchanged | Inline compatible syntax, unbounded specifications, proof obligations and usable proof UX |
| Stack/heap overflow freedom | Deterministic allocator/OOM subset, parser recursion guard and R3-01A checked i64 arithmetic | Resource contracts, termination/resource bounds, machine stack/heap guarantees |
| Proving FFI | C FFI scalar ABI/layout and explicit unsafe capability boundary, ABI manifests | Cross-language semantic composition and proof of foreign code |
| More targets | Existing freestanding Wasm path independent of C11, finite native/Wasm fixture evidence | Broader Wasm feature set, Windows/macOS, hardware GPU/QPU; no universal verified portability |
| Toolchain/package management | Local DAG, incremental object cache, ABI, pinned compiler and lockfile, offline source installer | Registry, hermetic builds and signed provenance |
| Distributed verification, liveness/constant time, kernel development | No equivalent certified solution | Open, not claimed |

Prime's C217/C220 select design alternatives and check dependencies against finite evidence. They are not a general dependent-type proof assistant. Neither project is presented as proof of the other's origin or priority. The preserved local revision log begins 15 October 2026; this is a local record, not independently timestamped proof of authorship. The historical branch was reconstructed from verified REV30 where originals were inaccessible. The R3 additions here follow the previously proposed post-Rattle roadmap and are not represented as earlier work.

## Separate Hinkulov mathematical research directions

- Boolean/hypercube transforms and spectral algorithms, and tetration: planned checked libraries. Source definitions and proof boundaries must be recovered from the research artifacts before implementation. Do not equate cubical type theory with hypercube computation.
- 594-symbolic-qubit Pauli/BCC research: the user's supplied `HINKULOV_UNIFIED_PHYSICS_v1.19.pdf`, pages 6–7, describes 54 sites, 216 edges, 108 Gauss generators and 1,003,104 class-level commutation checks. This is a symbolic Pauli support calculation, not a physical 594-qubit QPU or complete original Hamiltonian replay. Rattle README does not claim this feature. Prime GPC-10 currently has scalar GPU and single-qubit reference adapters only. R3-06 is planned integration, not an installed multi-qubit backend.

## Remaining R3 gates

R3-01: finish compatible contracts; current 01A bounded sidecar only. R3-02: general VC generation from Semantic IR (start with exact scalar formulas and explicit overflow assumptions). R3-03: independent small proof checker with documented trusted base. R3-04: prove preservation for explicit lowering rules; do not generalize fixture comparisons. R3-05: research libraries with exact contracts/oracles, first recover source definitions. R3-06: integrate validated Pauli symbolic algebra and reproduce class-level certificate, then consider language bindings. All six parent gates remain open at REV43. R2 remains 8/8 in frozen finite scope.

## Suggested public statement (after further verification and author approval)

Prime is an independently developed programming-language research project combining typed effects, explicit capabilities, ownership and multi-target compilation with reproducible local toolchains. The release includes bounded correctness evidence and an auditable canonical development history. Its goals overlap with current formal-methods research, including Rattle, but the implementations and proof scope differ. Prime's current verification is finite and its hardware-quantum and research mathematics integrations are not complete. Public release, licensing and trusted time-stamping are separate author decisions.

## Update — RECON REV46 / 0.1.0rc2.dev4

R3-01/02/03 now support finite typed path contracts, source-bound obligations and an independent certificate checker; R3-04A adds exhaustive checked source-to-native translation validation for the stated scalar fragment. See `R3_04_FINITE_TRANSLATION_VALIDATION_R1.md`. This is not a universal formal proof of the compiler or GCC/Clang, and does not establish parity with AnTT. R3 finite gates 4/6; research math and 594-qubit integration remain open. No new comparative claims about Rattle are made.

## Update — RECON REV47 / 0.1.0rc2.dev5

Exact host arithmetic toolkit now provides Boolean Möbius/zeta/Walsh transforms, signed Banzhaf marginal, hypercube adjacency/Laplacian, deletion-neighbor queries, modular tetration and consecutive tower suffix matching. The Q4 module is actual Prime source with verified finite native evidence. See `R3_05_EXACT_MATH_BASELINE_R1.md`. Specific research manuscripts could not be recovered; do not claim their formula integration, general native BigInt, permanent suffix stabilization, deleted-cube spectral solution or superiority over Rattle. R3-05A PROVED bounded baseline, R3-05 parent OPEN, R3 4/6.

## RECON REV48 — symbolic Pauli certificate

RECON REV48: R3-06A and parent R3-06 PROVED for exact host Pauli algebra and fixed BCC abstract class replay, 1,003,104 checks, exact operator multiset agreement, 4,352 matrix pairs, 80 adjoints, C220/C217 9/9; 17 targeted pytest PASS. R3-05B remains blocked on original math manuscripts. R3 5/6 finite; development 0.1.0rc2.dev6; no public publication.

R3-05B: obtain original punctured-hypercube and tetration stable-digit manuscripts, recover exact definitions, implement and independently validate explicit host/native scope; then prepare final release and author acceptance. R3-06 finite parent closed; general native bindings and full JW replay remain outside contract.

Read `R3_06_SYMBOLIC_PAULI_CLASS_CERTIFICATE_R1.md` and `PRIME_PUBLIC_RELEASE_DRAFT_REV48.md`.
