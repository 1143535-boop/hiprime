# PCR2-03B — Bytes / UTF-8 Text source + end-to-end contract R1

Status: **PROVED** on the declared finite subset. Together with PCR2-03A this closes **PCR2-03**.

## Surface

```text
t: Text = "A🙂"
b: Bytes = Bytes(65, 240, 159, 153, 130)

n: Int = t.scalarLen()
cp: Int = t.scalarAt(1)
raw: Bytes = t.toBytes()
checked: Option<Text> = Text.fromBytes(raw)
```

`Text[i]` remains intentionally undefined. Byte indexing and Unicode-scalar indexing are separate operations. `Text.fromBytes` is explicit and returns `Option<Text>`; invalid UTF-8 cannot silently inhabit `Text`.

## Finite executable representation

The R1 proof uses immutable inline `Text`/`Bytes` values bounded to 64 bytes. This is an implementation bound for the finite proof, **not** a permanent language maximum. No heap allocation, normalization, grapheme segmentation, concatenation, formatting or I/O is claimed here.

## Evidence

Four source families are checked across five bounded inputs and two native C toolchains: **20 semantic cases / 40 executable runs / 0 mismatches** across AST, Typed Semantic IR, CFG/SSA and native executable. Eight ambiguity/type/capacity failures are rejected. Native dynamic guards independently detect scalar out-of-range and byte values outside `0..255`.

PCR2-03A independently proved the UTF-8 validity/indexing laws; PCR2-03B proves their source/backend integration. C217 therefore proves the combined `r_pcr203_utf8_text_bytes`. C220 selects **PCR2-04 resource finalizers + I/O** next.
