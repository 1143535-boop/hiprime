# PCR2-07A — reconstructed structured compiler diagnostics

**Provenance:** new reconstruction based on verified RECON REV38; **not** historical REV39.

## Behavior

`python -m compiler_lab.cli own-diagnostics app.prime --entry app.main [--out report.json]`
prints a JSON report with `schema=PRIME_SOURCE_DIAGNOSTICS_R1`, `entry`, `accepted`, `diagnostics` and `unsupported`.
Each diagnostic contains unchanged `code`, `severity`, `message`, an optional `source`, `detail`, and an optional `span` (`line`, `column`, `end_line`, `end_column`). Lines and columns are 1-based Python-codepoint coordinates; end is exclusive.

Exact spans: lexer offending character/string opening quote; parser current token; missing import token sequence where uniquely identified; unresolved identifier only when a unique source token matches. **Ambiguous, type and other semantic errors are not assigned invented positions:** `span` is `null`. Some diagnostics may also have `source=null` when source ownership cannot be resolved.

## Backward compatibility

Legacy `compile_own_program`/`ProgramReport.to_dict` output is not changed. `LexError` retains the exact previous text and is a `ValueError` subclass, with a new `.span` property. `parse_own_syntax` and `parse_own_source` retain signatures and fields, with additive `FrontendDiagnostic.span` on lexical failures. No changes to AST, CFG, C11/Wasm compiler, object cache, FFI, or package build. No new syntax or policy block.

## Limits

This closes **only** the finite PCR2-07A evidence subgate; parent PCR2-07 remains OPEN. Not an LSP, source map for native/Wasm, debugger, full semantic expression span model, or proof of cross-platform behavior. The diagnostic command is read-only and intentionally returns JSON even on analyzed source errors.

Proof input: `tests/test_pcr2_07a_diagnostics_recovered.py`, `compiler_lab/pcr2_07a_validation.py`, `examples/pcr2_07a_recovery_evidence_r1.json`.
