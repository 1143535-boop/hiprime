# PCR2-03A — Bytes / UTF-8 Text value + indexing contract R1

Status: **PROVED** on the declared finite semantic subgate. This does **not** close PCR2-03 and does not change the Production Core R2 counter.

## Analyzer-selected law

C220 selects `H_BYTES_INDEX_TEXT_EXPLICIT_SCALAR_AT`.

- `Bytes` is raw immutable octets (`0..255`) and may contain any byte sequence.
- `Text` is immutable **validated UTF-8**. Invalid UTF-8 cannot inhabit `Text`.
- `Bytes.byteAt(i)` is checked byte indexing.
- `Text.byteLen` reports encoded byte length.
- `Text.scalarLen` reports Unicode scalar count.
- `Text.scalarAt(i)` is checked scalar indexing and returns the Unicode scalar value.
- `Text[i]` is intentionally **not** defined in this subgate: one operator must not hide whether an index means byte offset or Unicode scalar position.
- `Bytes -> Text` validates strictly; `Text -> Bytes` round-trips the exact UTF-8 encoding.

Example semantic separation for `A🙂`:

```text
byteLen   = 5
scalarLen = 2
byteAt(1)   = 0xF0       // first byte of emoji encoding
scalarAt(1) = U+1F642    // whole Unicode scalar 🙂
```

## Evidence

The implementation is checked against a separate bounded strict UTF-8 decoder. Nine valid multilingual strings agree on scalar sequence, byte length, scalar length and round-trip bytes. Twelve invalid sequences (bad lead/continuation, overlong forms, surrogate encoding, >U+10FFFF and truncations) are rejected by both models. Bounds checks for bytes and scalars are deterministic.

## Explicitly deferred

No source-language `Bytes/Text` syntax yet; no grapheme-cluster indexing; no normalization; no mutation/concatenation/formatting/search/I/O. C220 selects **PCR2-03B source/end-to-end Bytes/Text integration** as the next short cycle.
