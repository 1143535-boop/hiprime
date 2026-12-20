# PCR2-05A — iterator semantic law + manual `next()` — PROVED

This is a **partial** PCR2-05 gate. C220 selects `H_BORROWED_ITERATOR_OPTION_NEXT`.

## Canonical law

A read iterator is a temporary shared borrow over existing owned collection storage. `next()` returns an explicit Option-like value: `some(T)` while values remain and `none` at exhaustion. No sentinel value encodes exhaustion.

- active iterator: owner reads are allowed; owner writes/resize/move/destroy are blocked by the existing borrow law;
- multiple read iterators may coexist;
- the first exhausted `next()` releases the borrow; later `next()` remains `none`;
- explicit early `release()` ends the borrow and invalidates further `next()`;
- iterator creation adds no collection allocation.

The independent state-machine differential checks 340 bounded action traces with zero mismatches.

## Proof boundary

Only copyable `Int`/`Bool`-style read iteration is claimed. `for`, mutable iteration, lazy adapters, algorithms and source/native iterator syntax are outside 05A. C220 selects **PCR2-05B: `for` desugaring to this exact `next()` law** as the next short cycle.
