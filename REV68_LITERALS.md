# REV68 literal audit

Native and LLVM emitters reject out-of-range signed Int64 literals. Parser preserves the signed minimum as a constant; other unary subtraction unchanged. Launcher revision corrected from stale 66. 30 targeted tests and 2 WASM regression tests passed. WASM overflow, Python arithmetic and SSA remain open. No full regression or clean install.
