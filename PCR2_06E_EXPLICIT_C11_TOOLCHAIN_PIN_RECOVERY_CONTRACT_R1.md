# PCR2-06E: explicit native C11 toolchain pin (RECON REV37)

**Status: finite local PROVED**, not the missing historical revision 37.

## Commands

```sh
python -m compiler_lab.cli own-toolchain-pin --compiler cc --pin compiler-pin.json
python -m compiler_lab.cli own-package-build prime-package.json --exe app.out --incremental --compiler cc --toolchain-pin compiler-pin.json
```

The first command atomically saves a canonical JSON profile of the resolved host
C compiler binary path and SHA-256, full `--version` output, `-dumpmachine`,
host platform/machine, and the actual C11 module-object compilation flags.
The second command checks the complete profile **before** semantic compilation,
cached object reuse or native linking. Drift/missing/malformed profile fails
with a structured error; existing executable and incremental snapshot remain.
Explicit `--compiler` is mandatory when pinning; the old package builder and
unpinned incremental compiler are unchanged. The optional Python keyword
`toolchain_pin` defaults to `None`.

Tests: 5 new native checks, 28 combined 06A/B/C/D/E tests PASS. Vendored
read-only C220 selects binary/version/target pin, C217 proves finite local
evidence; see `examples/pcr2_06e_recovery_evidence_r1.json`.

## Limitations

This is a user-controlled local identity profile, not a cryptographic signature
or a hermetic compiler. It does not prevent toolchain replacement **after** the
identity check, prove cross-platform binary equivalence, freeze external
linker/system headers/libraries, or certify Windows/network filesystem
behavior. The separate 06F local lockfile contract remains open. Production
Core R2 remains 5/8; parent PCR2-06 remains OPEN.
