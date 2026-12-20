# PCR2-04C — source → native File I/O integration

Status: **PROVED**. This closes the combined **PCR2-04 resource finalizers + I/O** gate.

The source language exposes only the already-proved PCR2-04A/B laws: `File.openRead/openWrite`, `readAll/writeAll`, explicit capability `filesystem`, effects `io` + `throw:FileError`, typed `Outcome<...,FileError>`, single-owner function-local `File`, and automatic lexical finalization. There is no second manual-close lifetime law.

Generated native C uses explicit `fclose` on every proved lexical exit. Missing files remain a typed `FileError.notFound` path. Direct File copying, unsupported File signatures, wrong argument types, missing authority/effects and unknown File methods are rejected before native execution.

Finite proof: **5 source scenario families, 10 native runs across two C toolchains, zero AST/Semantic IR/CFG/native mismatches, 8 negative source cases, and deliberate File-lowering corruption detected by the independent source oracle.**

This does **not** claim directories, seek/streaming, sockets, async I/O, cross-function File ownership transfer, Wasm filesystem access, or universal path semantics.

Next short cycle: **PCR2-05A iterator semantic law + explicit/manual `next()` before adding `for` syntax**.
