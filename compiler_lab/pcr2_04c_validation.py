from __future__ import annotations
from .invariants import require as _require

import copy
import hashlib
import importlib.util
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .own_language_program import (
    available_program_compilers,
    compile_own_program,
    compile_program_artifact,
    eval_ast_program,
    eval_cfg_program,
    eval_semantic_program,
)

CONTRACT = "PCR2-04C_FILE_SOURCE_NATIVE_E2E_R1"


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
    return {"id":hid,"support":support,"attack_checks":{x:("HIT" if x in hits else "CLEAR") for x in attacks},"dependency_root":"e_pcr204b","evidence_maturity":em,"translational_distance":td,"falsifiability":fals,"toxicity_uncertainty":risk,"specificity":lev,"critical_unknowns":unk}


def _write_source(path: str, data: bytes) -> str:
    items=", ".join(str(x) for x in data)
    return f'''module app
export fn main() -> Int with io, throw FileError requires filesystem {{
    opened := File.openWrite("{path}")
    match opened {{
        ok(f) => {{
            wrote := f.writeAll(Bytes({items}))
            match wrote {{
                ok(n) => {{ return n }}
                err(e) => {{ return -10 }}
            }}
        }}
        err(e) => {{ return -20 }}
    }}
}}
'''


def _read_source(path: str, index: int = 0) -> str:
    return f'''module app
export fn main() -> Int with io, throw FileError requires filesystem {{
    opened := File.openRead("{path}")
    match opened {{
        ok(f) => {{
            got := f.readAll()
            match got {{
                ok(b) => {{ return b.byteAt({index}) }}
                err(e) => {{ return -10 }}
            }}
        }}
        err(e) => {{ return -20 }}
    }}
}}
'''


def _payload(v: Any) -> Any:
    if isinstance(v, dict) and v.get("variant") == "ok":
        return v.get("payload")
    return v


def _native(report, compiler: str, initial: dict[str, bytes]) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="pcr204c_") as td:
        root=Path(td)
        for name,data in initial.items():
            (root/name).write_bytes(data)
        comp=compile_program_artifact(report.artifact,compiler,root)
        if not comp["ok"]:
            return {"ok":False,"stage":"compile","stderr":comp["stderr"]}
        p=subprocess.run([comp["exe"]],cwd=root,text=True,capture_output=True,timeout=10)
        result=None
        for row in p.stdout.splitlines():
            if row.startswith("RESULT:I:"):
                result=int(row[9:])
        files={x.name:x.read_bytes() for x in root.iterdir() if x.is_file() and x.name not in {"program.c","program.out"}}
        return {"ok":p.returncode==0 and result is not None,"result":result,"files":files,"stdout":p.stdout,"stderr":p.stderr,"c":Path(comp["src"]).read_text(encoding="utf-8")}


def _negative_sources() -> dict[str,str]:
    base_body='''{
    opened := File.openRead("x.bin")
    match opened {
        ok(f) => { return 1 }
        err(e) => { return 0 }
    }
}'''
    return {
        "missing_capability": "module app\nexport fn main() -> Int with io, throw FileError " + base_body,
        "missing_io": "module app\nexport fn main() -> Int with throw FileError requires filesystem " + base_body,
        "missing_throw": "module app\nexport fn main() -> Int with io requires filesystem " + base_body,
        "path_type": '''module app
export fn main() -> Int with io, throw FileError requires filesystem {
    x := File.openRead(1)
    return 0
}
''',
        "file_copy": '''module app
export fn main() -> Int with io, throw FileError requires filesystem {
    opened := File.openRead("x.bin")
    match opened {
        ok(f) => { g: File = f; return 1 }
        err(e) => { return 0 }
    }
}
''',
        "wrong_write_type": '''module app
export fn main() -> Int with io, throw FileError requires filesystem {
    opened := File.openWrite("x.bin")
    match opened {
        ok(f) => { r := f.writeAll(7); return 1 }
        err(e) => { return 0 }
    }
}
''',
        "unknown_method": '''module app
export fn main() -> Int with io, throw FileError requires filesystem {
    opened := File.openRead("x.bin")
    match opened {
        ok(f) => { r := f.seek(1); return 1 }
        err(e) => { return 0 }
    }
}
''',
        "file_signature": '''module app
fn bad(f: File) -> Int { return 1 }
export fn main() -> Int { return 0 }
''',
    }


def run() -> dict[str, Any]:
    c220,c220sha=_load("c220_poly_scientific_solver.py")
    universe={"schema":"PCR204C_SOURCE_FILE_DESIGN_C220_R1","hypotheses":[
        _h("H_TYPED_FILE_BUILTINS_LEXICAL_FINALIZER",5,(5,1,5,0,5,1)),
        _h("H_MANUAL_CLOSE_FILE_API",3,(4,2,4,2,3,2),("replication_failure",)),
        _h("H_RAW_FD_SOURCE_API",2,(3,3,5,4,2,3),("toxicity_or_safety","translation_failure")),
        _h("H_GC_FILE_OBJECT_SOURCE_API",2,(3,3,3,3,3,4),("evidence_quality","alternative_mechanism")),
    ],"experiments":[],"dependency_nodes":[{"id":"e_pcr204b","kind":"evidence","state":"VALID"}]}
    sel=c220.solve(universe,Path(".")); survivors=[k for k,v in sel["status_by_hypothesis"].items() if v=="SURVIVES"]
    selection_ok=survivors==["H_TYPED_FILE_BUILTINS_LEXICAL_FINALIZER"]

    cases=[]; compilers=available_program_compilers(2)
    scenarios=[
        ("write_abc",_write_source("a.bin",b"ABC"),{},3,{"a.bin":b"ABC"},1),
        ("write_binary",_write_source("b.bin",bytes([0,255,42])),{},3,{"b.bin":bytes([0,255,42])},1),
        ("read_abc",_read_source("a.bin",1),{"a.bin":b"ABC"},66,{"a.bin":b"ABC"},1),
        ("read_binary",_read_source("b.bin",1),{"b.bin":bytes([0,255,42])},255,{"b.bin":bytes([0,255,42])},1),
        ("missing",_read_source("missing.bin",0),{},-20,{},0),
    ]
    all_layers=True; native_runs=0; explicit_native_finalize=True
    for name,src,initial,expected,expected_files,expected_finalizers in scenarios:
        report=compile_own_program({"app.lang":src},"app.main")
        if not report.accepted:
            cases.append({"name":name,"accepted":False,"diagnostics":[d.code for d in report.diagnostics],"unsupported":report.unsupported}); all_layers=False; continue
        states=[]; vals=[]
        for evaluator in (eval_ast_program,eval_semantic_program,eval_cfg_program):
            st={"files":dict(initial),"finalizations":0}; v=evaluator(report,{},st); vals.append(_payload(v)); states.append(st)
        cfg_finalize=sum(1 for fn in report.cfg_functions.values() for b in fn.blocks for i in b.instructions if i.op=="file_finalize")
        layer_ok=vals==[expected,expected,expected] and all(st["files"]==expected_files and st["finalizations"]==expected_finalizers for st in states)
        native=[]
        for cc in compilers:
            n=_native(report,cc,initial); native_runs+=1
            n_ok=n.get("ok") and n.get("result")==expected and n.get("files")==expected_files
            explicit_native_finalize = explicit_native_finalize and ("fclose(" in n.get("c","")) if expected_finalizers else explicit_native_finalize
            native.append({"compiler":cc,"ok":bool(n_ok),"result":n.get("result"),"files":{k:list(v) for k,v in n.get("files",{}).items()}})
            layer_ok=layer_ok and bool(n_ok)
        cases.append({"name":name,"accepted":True,"values":vals,"finalizations":[x["finalizations"] for x in states],"cfg_file_finalize_ops":cfg_finalize,"native":native,"ok":layer_ok})
        all_layers=all_layers and layer_ok

    negatives={}
    for name,src in _negative_sources().items():
        r=compile_own_program({"bad.lang":src},"app.main")
        negatives[name]=not r.accepted
    negatives_ok=all(negatives.values())

    # Independent source oracle catches a deliberately corrupted CFG operation.
    corr_report=compile_own_program({"app.lang":_write_source("c.bin",b"XYZ")},"app.main")
    ast_state={"files":{},"finalizations":0}; ast_v=_payload(eval_ast_program(corr_report,{},ast_state))
    corrupted=copy.deepcopy(corr_report); changed=False
    for fn in corrupted.cfg_functions.values():
        for b in fn.blocks:
            for ins in b.instructions:
                if ins.op=="file_open_write": ins.op="file_open_read"; changed=True; break
            if changed: break
        if changed: break
    cfg_state={"files":{},"finalizations":0}; bad_v=_payload(eval_cfg_program(corrupted,{},cfg_state))
    corruption_detected=changed and ast_v != bad_v

    evidence={
        "e_design_selected":selection_ok,
        "e_source_file_surface_and_typed_outcomes":all_layers,
        "e_source_authority_and_single_owner_rules_enforced":negatives_ok,
        "e_ast_semantic_cfg_native_equivalence":all_layers and native_runs==len(scenarios)*len(compilers),
        "e_lexical_file_finalizer_reaches_cfg_and_native":all_layers and explicit_native_finalize and all((c.get("cfg_file_finalize_ops",0)>=1) for c in cases if c.get("name")!="missing"),
        "e_missing_file_is_typed_not_found_path":next(c for c in cases if c.get("name")=="missing").get("ok",False),
        "e_corrupted_file_lowering_detected":corruption_detected,
    }
    c217,c217sha=_load("c217_dependency_reasoner.py"); R=c217.DependencyReasoner
    nodes=[{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_pcr204a","kind":"evidence","state":"VALID"},
        {"id":"r_pcr204b","kind":"evidence","state":"VALID"},
        {"id":"r_pcr204c_source_native_file_io","kind":"claim","deps":["r_pcr204a","r_pcr204b",*evidence.keys()],"rule_valid":True},
        {"id":"r_pcr204_resource_finalizers_io","kind":"claim","deps":["r_pcr204a","r_pcr204b","r_pcr204c_source_native_file_io"],"rule_valid":True},
    ]
    rr=R(nodes); status=rr.status("r_pcr204c_source_native_file_io"); combined=rr.status("r_pcr204_resource_finalizers_io")

    # Short C220 choice among the now-available R2 gates.
    next_u={"schema":"POST_PCR204_NEXT_C220_R1","hypotheses":[
        _h("H_ITERATORS_FOR_COLLECTION_ALGORITHMS",5,(5,1,5,0,5,1)),
        _h("H_PACKAGE_BUILD_INCREMENTAL",4,(4,2,4,0,4,2)),
        _h("H_DIAGNOSTICS_TOOLING_NOW",3,(3,3,4,0,4,3),("translation_failure",)),
        _h("H_HARDENING_NOW",2,(3,4,5,1,3,4),("evidence_quality",)),
    ],"experiments":[],"dependency_nodes":[{"id":"e_pcr204b","kind":"evidence","state":"VALID"},{"id":"e_pcr204","kind":"evidence","state":"VALID"}]}
    nsel=c220.solve(next_u,Path(".")); ns=[k for k,v in nsel["status_by_hypothesis"].items() if v=="SURVIVES"]

    return {
        "schema":"PCR204C_VALIDATION_R1","contract":CONTRACT,"authority_effect":"NONE",
        "scope":"PCR2-04C finite source/native integration: File.openRead/openWrite, readAll/writeAll, Outcome<...,FileError>, explicit filesystem+io+throw:FileError authority, function-local single-owner File, automatic lexical fclose on all proven exits, bounded Bytes<=64 and host C11 stdio. No directories, seek, streaming, sockets, async I/O, File transfer across functions, Wasm filesystem or cross-platform path semantics.",
        "selected":survivors[0] if len(survivors)==1 else None,"selection_unique":selection_ok,"status_by_hypothesis":sel["status_by_hypothesis"],
        "compilers":compilers,"cases":cases,"native_runs":native_runs,"negative_cases":negatives,"corruption_detected":corruption_detected,
        "evidence":evidence,"status":status,"combined_status":combined,"blockers":rr.leaf_blockers("r_pcr204_resource_finalizers_io"),
        "proved":status=="PROVED" and combined=="PROVED" and all(evidence.values()),
        "c220_sha256":c220sha,"c217_sha256":c217sha,
        "next_selected":ns[0] if len(ns)==1 else None,"next_selection_unique":ns==["H_ITERATORS_FOR_COLLECTION_ALGORITHMS"],
        "next_microcycle":"PCR2-05A iterator semantic law + manual next() before adding for syntax",
    }


def main():
    print(json.dumps(run(),indent=2,sort_keys=True,ensure_ascii=False))

if __name__=="__main__": main()
