# PCR2-06F — opt-in local source/toolchain/backend lockfile (RECON REV38)

**Finite local contract PROVED; original historical REV38 is not recovered.**

## Usage

```sh
python -m compiler_lab.cli own-package-lock prime-package.json --compiler cc --lockfile prime.lock.json
python -m compiler_lab.cli own-package-build prime-package.json --compiler cc --exe app.out --incremental --lockfile prime.lock.json
python -m compiler_lab.cli own-package-build prime-package.json --compiler cc --exe app.out --lockfile prime.lock.json
```

The first command validates the local import DAG and writes a sorted, deterministic JSON record of the exact package-manifest SHA-256, source SHA-256s and relative paths, import graph/entry, resolved C11 compiler path/executable SHA-256/version/target/flags, Python backend SHA-256, Python version and host identity. Both build modes verify all fields before frontend compilation/cache reuse/linking. The lockfile itself is not a cryptographic signature. `--compiler` must be explicit when using `--lockfile`. Existing no-lock CLI/Python APIs and unpinned cache paths are preserved.

## Evidence and gate status

Six PCR2-06F targeted pytest and 34 combined PCR2-06A/B/C/D/E/F tests passed. C220 selects `H_LOCAL_SOURCE_DAG_TOOLCHAIN_BACKEND_LOCK`; C217 returns `PROVED` on finite same-host replay. Exact evidence is in `examples/pcr2_06f_recovery_evidence_r1.json`. The parent PCR2-06 is closed **for the declared finite local package contract**; Production Core R2 advances to 6/8 = 75%.

## Exclusions

This does **not** freeze external package registries, system libraries/headers, foreign linkers, OS state, compiler replacement between validation and execution, or guarantee byte-identical native binaries across platforms. The module-object emitter remains constrained to scalar Int/Bool/Void. Distributed cache, Windows/native object proof, broad ABI and cryptographically signed supply-chain attestation are not established. PCR2-07 diagnostic metadata and PCR2-08 platform hardening remain OPEN.
