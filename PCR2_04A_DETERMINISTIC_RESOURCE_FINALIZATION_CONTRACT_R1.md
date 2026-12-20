# PCR2-04A — deterministic resource finalization

Status: **PROVED** (partial PCR2-04 subgate).

C220 selects **ownership-attached lexical finalization**. A live owned resource has one finalizer obligation. Scope exit (`normal`, `return`, `throw`) finalizes still-owned resources in reverse lexical/acquisition order. `move` transfers that obligation; stale or finalized handles are invalid.

Proof boundary: generic in-memory resource handles only. No file/socket API, OS I/O, async I/O, source syntax, or failing user-defined destructor is claimed here.

Evidence: 120 bounded transition traces against an independent state oracle with 0 mismatches; explicit normal/return/throw reverse-order checks; exactly-once finalization after ownership transfer; stale/double-finalize rejection.

Next short cycle: **PCR2-04B minimal File I/O + typed errors/effects**.
