# Prime R3-04A — finite translation validation

This gate checks a concrete compilation for every input admitted by a finite R3-01/02 sidecar contract. It does not prove a universal source-to-machine lowering theorem, verify the parser, or verify GCC/Clang. R3-04 is completed only in this finite extensional-equivalence scope; general mechanized lowering theorems remain open.

## Mechanically checked statement

For the supplied source S and contract C, let D be the declared Cartesian domain (at most 4096 tuples) and A the subset satisfying all independently evaluated preconditions. On PROVED, A is nonempty and the standalone R3-03 checker accepts the source-bound finite certificate. For every a in A, the separately evaluated checked source AST returns a typed scalar satisfying all postconditions, the exact corresponding certificate row returns that same scalar, and the AST, Semantic IR, CFG and actual native executable return the same typed result. All native calls must finish with exit status zero, empty stderr and exactly the expected output, with no reported UBSan error. Every admitted tuple is executed; there is no sampling. The theorem about this finite relation follows from complete enumeration under the stated execution and parser assumptions. No claim is made for inputs outside A.

The new source evaluator does not call the VC evaluator, proof kernel evaluator, Semantic IR interpreter or original AST interpreter. It reparses the source and predicate expressions through the existing trusted frontend; it checks scalar types and signed Int64 arithmetic itself. The existing domain enumerator and regenerated plan binding are reused. The proof checker remains unchanged. The native input/output driver uses the actual C11 artifact, compiled once into a temporary directory with `-std=c11 -O0 -fsanitize=undefined -fno-sanitize-recover=all`. No caller-supplied executable is accepted. Reports bind the source map, contract, plan, certificate, emitted C, compiler executable and generated binary via SHA-256. A native replay has a 60-second cumulative execution budget and a 10-second per-call cap; compilation has a 30-second timeout. Missing toolchain, failed compilation, drift, timeout, divergence or malformed certificates block acceptance. Reports are replayable by rerunning the command, not signed proof objects or evidence of hermetic compiler dependencies.

## CLI

```sh
python3 prime.py own-verify-translation examples/r3_contracts/clamp.prime \
  --contract examples/r3_contracts/clamp.contract.json --compiler gcc --out translation.json
```

Optional `--certificate` accepts a previously produced R3-03 certificate, which is checked against the regenerated plan before native execution. Keep the same source-map keys. Exit 0 means the finite check passed, exit 1 means blocked. Existing compiler commands retain their behavior. The compiler option must refer to a trusted local executable. The API is intended for trusted local source development, not as a sandbox for running hostile programs. The emitted binary and temporary files are not retained; hashes identify the checked artifacts.

## Evidence and limits

`tests/test_r3_translation_validation.py` checks GCC/Clang on 201 admitted inputs each, nested branches and assignment, preconditions, Bool and nullary functions, bad certificates, source drift, unavailable toolchain, overflow, vacuity, false postconditions and injected CFG/native/certificate errors (including an actual UBSan failure). `compiler_lab/r3_04_validation.py` and `examples/r3_04_validation_r1.json` record 11 C220/C217 evidence conditions and 417 successful native invocations in that evidence run. The verified fragment is pure acyclic CPU scalar functions without calls; external parser, host Python, compiler/linker/runtime and operating system remain trusted. UBSan is an additional runtime check, not a proof of absence of all undefined behavior. No general theorem about arbitrary lowering rules, effects, resources, loops, FFI, optimized code, Wasm, or machine semantics is claimed. Next: recover exact hypercube and tetration research definitions before R3-05 implementation, then R3-06 symbolic Pauli algebra.
