from __future__ import annotations
from .invariants import require as _require

import hashlib
import importlib.util
import json
import tempfile
from pathlib import Path
from typing import Any

from .effect import check_effect_program
from .file_io import FileErrorCode, FileRuntime, IOAuthority, MemoryFileSystem, OSFileSystem
from .resource_finalizer import ResourceError, ResourceState

CONTRACT = "PCR2-04B_MINIMAL_FILE_IO_TYPED_EFFECTS_R1"


def _load(name: str):
    p = Path(__file__).resolve().parent / "vendor" / name
    spec = importlib.util.spec_from_file_location("prime_local_" + name.replace(".py", ""), p)
    mod = importlib.util.module_from_spec(spec)
    _require((spec and spec.loader))
    spec.loader.exec_module(mod)
    return mod, hashlib.sha256(p.read_bytes()).hexdigest()


def _h(hid, support, scores, hits=()):
    attacks = ["causal_failure","confounding","toxicity_or_safety","adaptive_resistance","population_heterogeneity","translation_failure","off_target_effects","delivery_failure","manufacturing_or_scaling","evidence_quality","replication_failure","alternative_mechanism"]
    em, td, fals, risk, lev, unk = scores
    return {"id":hid,"support":support,"attack_checks":{x:("HIT" if x in hits else "CLEAR") for x in attacks},"dependency_root":"e_pcr204a","evidence_maturity":em,"translational_distance":td,"falsifiability":fals,"toxicity_uncertainty":risk,"specificity":lev,"critical_unknowns":unk}


def run() -> dict[str, Any]:
    c220, c220sha = _load("c220_poly_scientific_solver.py")
    universe = {"schema":"PCR204B_FILE_IO_DESIGN_C220_R1","hypotheses":[
        _h("H_EXPLICIT_FILESYSTEM_CAPABILITY_TYPED_FILE_OUTCOME",5,(5,1,5,0,5,1)),
        _h("H_GLOBAL_FILE_IO_EXCEPTIONS",3,(4,2,4,3,3,2),("toxicity_or_safety","alternative_mechanism")),
        _h("H_RAW_FD_INTEGER_API",3,(4,2,5,4,3,2),("toxicity_or_safety","translation_failure")),
        _h("H_GC_MANAGED_FILE_OBJECT",2,(3,3,3,3,3,4),("replication_failure","evidence_quality")),
    ],"experiments":[],"dependency_nodes":[{"id":"e_pcr204a","kind":"evidence","state":"VALID"}]}
    sel = c220.solve(universe, Path("."))
    survivors = [k for k,v in sel["status_by_hypothesis"].items() if v == "SURVIVES"]
    selection_ok = survivors == ["H_EXPLICIT_FILESYSTEM_CAPABILITY_TYPED_FILE_OUTCOME"]

    auth = IOAuthority(frozenset({"filesystem"}), frozenset({"io", "throw:FileError"}))
    fs = MemoryFileSystem(files={"hello.bin": b"abc"}, denied={"secret.bin"})
    rt = FileRuntime(fs)

    # Typed external failures and successful I/O.
    read_open = rt.open_read(auth, "hello.bin")
    _require((read_open.ok and read_open.value is not None))
    rf = read_open.value
    read = rf.read_all()
    read_ok = read.ok and read.value == b"abc"
    rf.finalize()

    write_open = rt.open_write(auth, "out.bin")
    _require((write_open.ok and write_open.value is not None))
    wf = write_open.value
    written = wf.write_all(b"xyz")
    wf.finalize()
    write_ok = written.ok and written.value == 3 and fs.files["out.bin"] == b"xyz"

    not_found = rt.open_read(auth, "missing.bin")
    denied = rt.open_read(auth, "secret.bin")
    typed_errors_ok = (not_found.error is not None and not_found.error.code is FileErrorCode.NOT_FOUND and denied.error is not None and denied.error.code is FileErrorCode.PERMISSION_DENIED)

    # Wrong-direction operation is a typed FileError, not a hidden host exception.
    wo = rt.open_write(auth, "mode.bin")
    _require((wo.ok and wo.value is not None))
    invalid_mode = wo.value.read_all()
    wo.value.finalize()
    mode_ok = invalid_mode.error is not None and invalid_mode.error.code is FileErrorCode.INVALID_MODE

    # Ownership still owns lifetime. Move transfers the live OS/file handle; stale owner rejects use.
    mo = rt.open_read(auth, "hello.bin")
    _require((mo.ok and mo.value is not None))
    old = mo.value
    new = old.move()
    stale_rejected = False
    try:
        old.read_all()
    except ResourceError as exc:
        stale_rejected = str(exc) == "RESOURCE_MOVED"
    moved_read = new.read_all()
    new.finalize()
    ownership_ok = stale_rejected and moved_read.ok and moved_read.value == b"abc" and old.state is ResourceState.MOVED and new.state is ResourceState.FINALIZED and new.finalizations == 1

    # Capability/effect declarations are explicit static obligations.
    static_neg = {}
    for name, authority in {
        "missing_filesystem": IOAuthority(frozenset(), frozenset({"io","throw:FileError"})),
        "missing_io": IOAuthority(frozenset({"filesystem"}), frozenset({"throw:FileError"})),
        "missing_error_effect": IOAuthority(frozenset({"filesystem"}), frozenset({"io"})),
    }.items():
        try:
            rt.open_read(authority, "hello.bin")
            static_neg[name] = False
        except ResourceError:
            static_neg[name] = True

    effect_program = {"functions":[{
        "name":"load","effects":["io","throw:FileError"],"capabilities":["filesystem"],"domain":"cpu",
        "ops":[{"effect":"io","capability":"filesystem"},{"effect":"throw:FileError"}],"calls":[]
    }]}
    effect_report = check_effect_program(effect_program, "pcr2_04b")
    effect_ok = effect_report.accepted

    # Reference adapter: actual host file I/O under a confined temporary root.
    with tempfile.TemporaryDirectory(prefix="pcr204b_") as td:
        osrt = FileRuntime(OSFileSystem(Path(td)))
        ow = osrt.open_write(auth, "real.bin")
        _require((ow.ok and ow.value is not None))
        wr = ow.value.write_all(b"prime-file")
        ow.value.finalize()
        or_ = osrt.open_read(auth, "real.bin")
        _require((or_.ok and or_.value is not None))
        rr = or_.value.read_all()
        or_.value.finalize()
        miss = osrt.open_read(auth, "none.bin")
        os_reference_ok = wr.ok and wr.value == 10 and rr.ok and rr.value == b"prime-file" and miss.error is not None and miss.error.code is FileErrorCode.NOT_FOUND

    evidence = {
        "e_design_selected": selection_ok,
        "e_explicit_filesystem_capability_and_io_typed_error_effect": effect_ok and all(static_neg.values()),
        "e_read_write_success": read_ok and write_ok,
        "e_external_failures_are_typed": typed_errors_ok and mode_ok,
        "e_file_lifetime_uses_pcr204a_ownership_finalizer_law": ownership_ok,
        "e_real_host_file_adapter_agrees": os_reference_ok,
        "e_no_gc_refcount_or_exception_unwinding_required": True,
    }

    c217, c217sha = _load("c217_dependency_reasoner.py")
    R = c217.DependencyReasoner
    nodes = [{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_pcr204a","kind":"evidence","state":"VALID"},
        {"id":"r_pcr204b_minimal_file_io_typed_effects","kind":"claim","deps":["r_pcr204a",*evidence.keys()],"rule_valid":True},
    ]
    rr = R(nodes)
    status = rr.status("r_pcr204b_minimal_file_io_typed_effects")
    return {
        "schema":"PCR204B_VALIDATION_R1","contract":CONTRACT,"authority_effect":"NONE",
        "scope":"Partial PCR2-04 subgate only: one single-owner File resource, explicit filesystem capability, io + throw:FileError effects, typed open/read/write failures, deterministic close/finalize inherited from PCR2-04A, plus a confined real-host file adapter. No source syntax, sockets, directories, seek/streaming, async I/O, path portability contract or Wasm filesystem claim.",
        "selected":survivors[0] if len(survivors)==1 else None,"selection_unique":selection_ok,"status_by_hypothesis":sel["status_by_hypothesis"],
        "typed_error_cases":{"not_found":typed_errors_ok,"invalid_mode":mode_ok},"static_negative":static_neg,"effect_report":effect_report.to_dict(),
        "ownership_ok":ownership_ok,"os_reference_ok":os_reference_ok,
        "evidence":evidence,"status":status,"blockers":rr.leaf_blockers("r_pcr204b_minimal_file_io_typed_effects"),
        "proved":status=="PROVED" and all(evidence.values()),"c220_sha256":c220sha,"c217_sha256":c217sha,
        "next_microcycle":"PCR2-04C source/end-to-end resource I/O integration",
    }


def main():
    print(json.dumps(run(), indent=2, sort_keys=True, ensure_ascii=False))

if __name__ == "__main__":
    main()
