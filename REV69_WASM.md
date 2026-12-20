# REV69 WASM audit

Checked signed add/sub/mul using LLVM overflow intrinsics and trap. Exact decimal string transport to Node BigInt; reject out-of-range arguments. Existing __multi3 fallback now covers O0 as well as O2. Mutation test targets checked operation call. 22 targeted tests passed. Python semantics and SSA pending; no full regression or clean install.
