# Vendored read-only analyzer snapshot

`c217_dependency_reasoner.py` is a byte-for-byte local snapshot of the Prime C217 dependency reasoner used only inside Compiler Lab. It is copied into the transferable artifact so cross-chat work never needs to read or modify a Prime installation.

The canon/audit reports record its SHA-256. Updating this snapshot is an explicit canonical change, never an implicit sync.

`c220_poly_scientific_solver.py` is also a byte-for-byte local read-only snapshot from the same Prime starter. In Revision 8 it is used only as a bounded Pareto/hypothesis selector for explicit language-design candidate universes; its biomedical field names are mapped explicitly in `LANGUAGE_SEMANTIC_CONTRACT_R1.md`. It does not claim a global optimum or authority.
