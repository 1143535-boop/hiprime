# Prime RC1 clean-install contract (post-R2)

RECON REV42 derives from the exact checked RECON REV41 archive. No language compiler, analyzer, backend, existing test or source API has been rewritten for packaging. `prime.py` delegates to the original CLI; only `--version` is new. Release version `0.1.0rc1` is a local release identifier, not a registry publication.

## Finite acceptance

`install_prime.py` installs all canonical manifest entries plus the manifest and audit into a new prefix outside the project. It checks SHA-256, creates a stdlib venv with no pip and uses a POSIX shell launcher with isolated Python. No package fetching or system-wide changes are required. The installer refuses an existing prefix and a tampered distribution. Installation is not relocatable after creation; the source archive is portable. The manifest is integrity evidence, not a signature or protection against a maliciously rewritten manifest.

`release_rc1_validation.py` uses a temporary prefix with spaces, a fresh venv and separate workspace, a poisoned PYTHONPATH, and real tools. It checks CLI version/help; two native C11 compilers and `Vec.sum()`; cold/warm scalar-object package build with lockfile and drift rejection preserving output; diagnostics, C11 debug map and real wasm32/Node execution. Checks and measured environment are recorded in `examples/release_rc1_clean_install_evidence_r1.json`. The local C220 selects among the explicitly bounded design hypotheses; C217 evaluates the recorded boolean evidence, not universal program correctness.

Reproduce from unpacked source: `python3 release_rc1_validation.py`. See `RELEASE_RC1_RU.md` for end-user instructions. Pytest wrapper: `tests/test_release_rc1.py`.

## Exclusions

Not a new OS/container from scratch; this is a fresh Python venv and isolated work directory on existing Linux x86_64. Host Python 3.13, C compiler, Clang+wasm-ld and Node are prerequisites. No Windows/macOS support certification, wheel/PyPI package, signed release, externally verified author priority, public release, complete syntax or hardware backend guarantee. R2 remains 8/8 finite, unchanged. Public publication/licensing and author-side independent acceptance are separate work.
