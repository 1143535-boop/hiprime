# REV63 continuation: R2 toolchain observation

`compiler_lab.toolchain_profile.native_toolchain_profile(compiler)` returns an
opt-in JSON-compatible observation. Save it in a trusted location and pass it to
`verify_native_toolchain_profile(compiler, captured)` for fresh comparison.
R1 and the ordinary CLI/cache mode remain unchanged. The opt-in --verify-cache mode reports R2 for whole-program and incremental builds. R2 records selected driver
queries, resolved file hashes and selected environment variables. Unresolved
queries are explicit. Coverage is always PARTIAL: headers, transitive libraries,
plugins and alternative driver selections are not verified. A matching profile
is not an authenticity guarantee or a hermetic build. No automatic enforcement.

Closure: 26 targeted tests passed, including combined CLI flags. R2 remains partial.
