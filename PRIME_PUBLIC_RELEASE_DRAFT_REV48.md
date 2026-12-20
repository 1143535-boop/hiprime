# Prime — development release notes (draft, REV48)

**Not published; not a final RC2.** Prime 0.1.0rc2.dev6 is a local development snapshot derived from RECON REV47. Verified Core R3: 5/6 finite gates. R3-05B remains open. RC1 REV42 remains an immutable separate local release candidate.

Prime combines a compact typed language, explicit ownership/effects/capabilities, C11 and a restricted freestanding Wasm backend, local package DAG/cache/ABI/lockfile, and source-bound finite verification. The new research tools include exact host Boolean cube and modular tetration operations plus exact symbolic Pauli operations. The BCC certificate matches all 9,288 abstract representatives and checks 1,003,104 term-generator pairs on 594 symbolic qubits. It is not a hardware quantum run, an original full Hamiltonian replay, a theorem about physical reality, or a universally verified compiler. General lowering proofs, arbitrary-precision native bindings, manuscript-specific mathematics and broader platform acceptance are not established.

## Reproduction

```sh
python prime.py --version
python prime.py research-math examples/r3_math/walsh.json
python prime.py research-pauli examples/r3_quantum/bcc594.json
python -m compiler_lab.r3_06_validation
python install_prime.py --prefix /absolute/new/prime-dev6
```

See the canonical manifest, R3 contracts, local analyzer reports, revision history and installer instructions. Installation requires a new POSIX target path; the verified platform scope is Linux x86_64, native C11 and selected Wasm fixtures with external compilers/Node. No license selected; no repository/DOI/public timestamp asserted. Draft for author review: acquire the two original math papers, finish R3-05B and its evidence, run final release checks, select license and public distribution terms, confirm author-side install, and publish the exact approved archive and SHA. No current external comparison or priority claim is made.
