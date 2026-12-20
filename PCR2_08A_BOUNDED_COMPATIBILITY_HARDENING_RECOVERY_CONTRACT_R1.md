# PCR2-08A — finite compatibility and hardening (RECON REV41)

Status: **PROVED** for the frozen bounded native/Wasm contract, not all inputs or all operating systems.

## Reproducible checks

- 160 seeded source mutations plus 6 explicit controls; deterministic structured diagnostics, no execution of fuzzed programs. Deep nesting is returned as `PARSE_ERROR` with unknown span instead of uncaught `RecursionError`.
- 18 invalid manifest/lock payloads x 2 package builders = 36 rejections; previous executable bytes preserved. Includes invalid UTF-8/JSON, deep JSON, huge integer, embedded NUL path, oversized lockfile.
- 4 frozen GPC08 programs x 5 inputs; independent integer oracles, AST/semantic/CFG agreement, GCC and Clang C11 (40 executions), actual wasm32 in Node at O0/O2 (40 executions). No host imports.
- The optimized loop exposed a missing `__multi3` linker symbol. The fallback is compiled as a separate freestanding O0 object only when that O2 link error appears. Unsigned limbs compute the product modulo 2^128 without using a 128-bit multiplication. Independent Python oracle: 64 boundary operand pairs and 32 seeded pairs, both limbs (192 Wasm invocations), no mismatch.
- 20 targeted pytest passed, including original frontend, GPC08, lockfile and diagnostics regression tests. Read-only local C220/C217 evidence is recorded in the JSON file.

## Replay

From the extracted project root, with Python, GCC, Clang+wasm-ld, Node and pytest:

```sh
python -m compiler_lab.pcr2_08a_validation
python -m pytest -q tests/test_pcr2_08a_compatibility_recovered.py tests/test_gpc08_wasm_backend.py tests/test_pcr2_06f_package_lock_recovered.py tests/test_pcr2_07a_diagnostics_recovered.py tests/test_own_language_frontend_r1.py
```

## Scope

Linux x86_64 GCC 14.2 and Clang 17 native C11, freestanding wasm32-unknown-unknown Clang 17 O0/O2 in Node 22.16, frozen scalar fixtures only; bounded seeded malformed-source/JSON tests and specific __multi3 helper. No Windows/macOS, unrestricted fuzz proof, arbitrary resource limits, full Wasm language, all optimized runtime helpers, or commercial-release claim.

The 8/8 R2 count covers the finite roadmap, not a fully portable distribution or unrestricted semantic proof. The next step is release-candidate packaging and a clean-install smoke test.
