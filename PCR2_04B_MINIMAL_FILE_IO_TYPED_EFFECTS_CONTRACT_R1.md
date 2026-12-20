# PCR2-04B — minimal File I/O + typed effects

Status: **PROVED** (partial PCR2-04 subgate).

C220 selects an explicit boundary: `File` is a single-owner resource; file operations require capability `filesystem` and effect `io`, while recoverable external failures are represented through the typed `throw:FileError` contract. Ownership misuse is not collapsed into an I/O error.

The finite R1 model proves basic open-read/open-write/read-all/write-all semantics, typed `NOT_FOUND`, `PERMISSION_DENIED`, `INVALID_MODE`, generic `IO_FAILURE`, move of a live File handle, deterministic finalization, and explicit rejection when `filesystem`, `io`, or `throw:FileError` is missing.

A confined temporary-directory host adapter performs real filesystem write/read/not-found operations and agrees with the deterministic model. No source syntax, sockets, directories, seek/streaming, async I/O, portable path law, or Wasm filesystem ABI is claimed.

Next short cycle: **PCR2-04C source/end-to-end resource I/O integration**.
