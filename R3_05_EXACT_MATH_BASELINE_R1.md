# R3-05A — exact arithmetic baseline (RECON REV47)

Status: finite baseline PROVED, parent R3-05 OPEN. Neither unpublished formula recovery nor language-level arbitrary precision is claimed. The supplied release research audit of 2026-12-12 identifies Boolean cube transforms, punctured hypercube spectra and stable tetration digits as separate research directions. The original hypercube and stable-digit manuscripts could not be recovered in this session: public URLs did not open, and the accessible file search returned other papers. This implementation uses standard definitions below, not reconstructed research-specific formulas or claims of novelty. Research audit is a locator, not a proof.

## Host API

`compiler_lab.research_math` is dependency-free Python host tooling; it does not change Prime's Int64 or compiler semantics. `prime research-math REQUEST.json [--out REPORT.json]` reads a strict JSON object with exactly the documented fields. The complete package is copied by the existing manifest-based installer. Invalid request returns `ok:false`, nonzero CLI status. Input size <= 262144 bytes; duplicate keys rejected. Integers must not be booleans. Output transform integers are exact Python integers serialized as JSON integer literals; clients using IEEE-754 JSON number parsing must use an integer-preserving parser. Tetration residues are zero-padded decimal strings and fractional Banzhaf values are numerator/denominator objects.

- `{"op":"mobius","values":[0,1,1,2]}`. Vectors are in bitmask order, size 2^n, 0<=n<=12, each input an integer of absolute value <=10^18. Output may exceed Int64 or the input coefficient limit. Zeta and Möbius: sums over subsets with respective sign 1 and (-1)^(|S|-|T|). `zeta` is Möbius inverse where the intermediate input satisfies the input contract.
- `walsh`: unnormalized Walsh-Hadamard transform W(s)=sum_x (-1)^popcount(s&x) f(x). W(W(f))=2^n f where intermediate values are admitted. `banzhaf`: signed uniform average marginal f(x+i)-f(x) over absent bit i, not normalized voting-power shares. Exact `Fraction` via -2 W(2^i)/2^n.
- `adjacency`: sum over n one-bit flips. `laplacian`: n*f-A*f. Full-cube characters have eigenvalues n-2*popcount(s) for adjacency. `{"op":"neighbors","dimension":4,"vertex":0,"deleted":[1,2]}` returns remaining neighbors in bit order; deleted vertices must be unique, source vertex must remain. This is graph traversal only, not a spectral solver for deleted vertices or a secular-equation implementation.
- `{"op":"tetration_mod10","base":3,"height":100,"digits":64}`. T_0=1, T_(h+1)=a^T_h, base 2..10^9, height 0..10^9, digits 1..64. Modular recursion over totients of 10^d; capped tower exponent avoids constructing the large tower. Chain has only prime factors 2 and 5, eventually modulus 1. For e>=phi(m), replacing e by e mod phi(m)+phi(m) preserves a^e mod m: on unit prime-power components use Euler, and on nonunit components both exponents are >= the prime-power exponent (phi(m) >= that exponent), hence both powers vanish. On e<phi(m) the exponent is exact. This handles non-coprime bases, not only units. No continuous tetration.
- `matching_suffix` has same fields, height <=10^9-1. Compare T_h and T_(h+1) residues modulo 10^d, count common suffix digits. `at_least:true` means all requested digits match, not that exactly d digits match, nor proof of stabilization for all future heights. No research-specific growth-rate formula claimed.

## Prime source API (native)

`examples/r3_math/cube4.prime` is a real Prime module; exports `distance(x:Int,y:Int)->Int`, `walsh_sign(x:Int,y:Int)->Int`. Valid Q4 vertex IDs 0..15. Hamming distance returns 0..4, invalid returns -1; Walsh sign returns +/-1, invalid returns 0. No new syntax or FFI. Compile and execute:

```sh
python3 prime.py own-program-compile examples/r3_math/cube4.prime --entry cube4.distance --exe /tmp/prime-cube4
/tmp/prime-cube4 5 10
python3 prime.py research-math examples/r3_math/tetration.json
```

Full vector transforms and tetration are host APIs only at REV47; no claim that arbitrary precision or these functions are built into Prime source syntax. Native Q4 is deliberately small given the current scalar source semantics.

## Reproduction and limits

`python -m compiler_lab.r3_05_validation`: direct subset sums, explicit Walsh signs and direct marginals, direct graph edges, spectral character identity, prime-power Carmichael + CRT oracle distinct from totient lifting, directly materialized small towers and direct string suffix checks, native Prime functions on all 256 valid input pairs plus 68 invalid pairs per function. 112 vector cases, 127 spectral characters, 31 punctured neighbor cases, 540 CRT tower comparisons, 87 direct tower comparisons, 90 suffix cases, 648 native invocations, 10 rejected invalid API cases. `pytest -q tests/test_r3_research_math.py` checks integration, boundaries and CLI. C220 selects bounded exact implementation, C217 checks evidence dependencies; neither is an independent general mathematical theorem prover.

Remaining R3-05: recover actual manuscript definitions, then validate any specific deleted-cube secular equations and stable-digit formulas with their original hypotheses. Native general mathematical library and BigInt remain distinct integration work. R3-06 remains open. No public release or license change.
