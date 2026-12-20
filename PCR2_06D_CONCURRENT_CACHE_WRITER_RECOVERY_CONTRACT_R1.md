# PCR2-06D — exclusive cache writer, checked native snapshot

**Status:** POSIX-host finite reconstructed subgate `PROVED` by two-process replay and local C220/C217. The historical REV36 source has not been recovered; this is a fresh reconstruction from RECON REV35. Parent PCR2-06 stays OPEN, R2 stays **5/8**.

## Implementation

`compiler_lab.module_objects.build_local_package_incremental` keeps its public signature and CLI from PCR2-06B/C. A private `_cache_writer_lock(base)` creates a **persistent lock-file identity** at `<cache_dir>/.prime-incremental.lock` and acquires an OS advisory exclusive lock before reading prior source snapshot, checking/reusing/building `.o`, linking, publishing the new executable, publishing the snapshot and optional ABI outputs. No object/snapshot writer can enter that region concurrently when using the same function and cache root. It polls for 30 seconds; lock contention beyond that returns structured `{"ok":false,"error":"cache_lock_timeout"}`. OS kernel releases the lock when the process exits (including crash), without deleting lock file. POSIX uses `flock(LOCK_EX|LOCK_NB)`; an `msvcrt.locking` branch is implemented for Windows but **not validated on Windows**.

The previous `--incremental` opt-in remains required. Legacy `own-package-build` and `own-program-compile` do **not** participate in this cache lock; they use independent cache/build paths. The old SHA-256 object validation, signature baseline check, native entry wrapper, and atomic per-file `_publish` remain intact. Lock correctness assumes all competing writers use this implementation and the same resolved cache directory; uncooperative writers, network-filesystem lock semantics, symlink attacks, and cross-machine locking are outside the contract. Multi-file publication still is not one atomic filesystem transaction; on unexpected I/O failure an executable may have been published before later sidecars.

## Bounded verification

- 2 new dedicated pytest PASS: two real Python processes race on one cache, only one rebuilds and the other reuses, both agree on keys and final snapshot + native result; a separate process holds the lock, triggers structured short-timeout error, then dies and the next build succeeds.
- 6 PCR2-06C and 9 PCR2-06B targeted regressions PASS together (17/17 scoped tests). Prior 06A and canonical integrity will be verified at packaging.
- Local read-only C220 selected `H_OS_LOCK_HELD_THROUGH_SNAPSHOT`; local C217 returned `PROVED` on five finite POSIX replay observations. See `examples/pcr2_06d_recovery_evidence_r1.json`.

## Still open

PCR2-06E/06F compiler/toolchain pinning and wider reproducibility; independent Windows tests, network filesystem locking, multi-process updates from disjoint cache roots to the same executable, a transactional multi-file publication protocol, broad non-scalar ABI; full PCR2-06 proof. No public API or upstream source was removed.
