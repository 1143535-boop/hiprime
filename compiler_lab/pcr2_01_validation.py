from __future__ import annotations
from .invariants import require as _require

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
from typing import Any

from .own_language_program import (
    compile_own_program, run_program_case, available_program_compilers,
    compile_program_artifact,
)
from .post_mvp_planning import run_production_r2_roadmap_selection, run_pcr201_data_design_selection, run_after_pcr201_selection

CONTRACT = "PCR2-01_VALUE_RECORDS_FIXED_ARRAYS_R1"


def _load_reasoner():
    p=Path(__file__).resolve().parent/"vendor"/"c217_dependency_reasoner.py"
    spec=importlib.util.spec_from_file_location("prime_c217_pcr201",p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod.DependencyReasoner, hashlib.sha256(p.read_bytes()).hexdigest()


def _families() -> list[tuple[str,dict[str,str],str,list[dict[str,Any]]]]:
    return [
        ("record_value",{"app.lang":'''module app
record Pair {
 x: Int
 y: Int
}
fn score(p: Pair) -> Int { return p.x + p.y }
export fn main(x: Int) -> Int {
 p := Pair(x, 3)
 return score(p)
}
'''},"app.main",[{"x":-4},{"x":0},{"x":1},{"x":5},{"x":11}]),
        ("fixed_array_index",{"app.lang":'''module app
export fn main(i: Int) -> Int {
 a := [2, 3, 5, 7, 11]
 return a[i]
}
'''},"app.main",[{"i":0},{"i":1},{"i":2},{"i":3},{"i":4}]),
        ("record_bool",{"app.lang":'''module app
record Flagged {
 value: Int
 enabled: Bool
}
export fn main(x: Int) -> Int {
 p := Flagged(x, x > 0)
 if p.enabled { return p.value + 10 } else { return p.value - 10 }
}
'''},"app.main",[{"x":-8},{"x":-1},{"x":0},{"x":2},{"x":9}]),
        ("cross_module_array_param",{
            "data.lang":'''module data
export record Pair {
 left: Int
 right: Int
}
''',
            "app.lang":'''module app
import data
fn pick(a: Array<Int, 3>, i: Int) -> Int { return a[i] }
fn sum(p: data.Pair) -> Int { return p.left + p.right }
export fn main(x: Int) -> Int {
 p := data.Pair(x, x + 1)
 a := [x, x + 1, x + 2]
 return sum(p) + pick(a, 2)
}
'''},"app.main",[{"x":-2},{"x":0},{"x":1},{"x":5},{"x":9}]),
    ]


def run_pcr201_validation() -> dict[str,Any]:
    roadmap=run_production_r2_roadmap_selection(); design=run_pcr201_data_design_selection(); next_selection=run_after_pcr201_selection()
    compilers=available_program_compilers(2)
    rows=[]; mismatches=[]; reports=[]
    for fid,sources,entry,cases in _families():
        report=compile_own_program(sources,entry); reports.append((fid,report))
        if not report.accepted:
            mismatches.append({"family":fid,"kind":"compile_rejected","diagnostics":[d.code for d in report.diagnostics],"unsupported":report.unsupported}); continue
        for args in cases:
            semantic=None
            for compiler in compilers:
                row=run_program_case(report,args,compiler)
                rows.append({"family":fid,**row})
                if not row.get("ok"): mismatches.append({"family":fid,"args":args,"compiler":compiler,"row":row})
                semantic=row.get("ast") if semantic is None else semantic
                if row.get("ast") != semantic: mismatches.append({"family":fid,"kind":"cross_toolchain_source_drift","args":args})

    # Negative surface/type/layout boundaries.
    negative_sources=[
        ("empty_record",'''module app\nrecord Empty {}\nexport fn main(x:Int)->Int{return x}\n''',"PARSE_ERROR"),
        ("duplicate_field",'''module app\nrecord R { x:Int\n x:Int\n}\nexport fn main(x:Int)->Int{return x}\n''',"PARSE_ERROR"),
        ("ctor_arity",'''module app\nrecord R { x:Int\n y:Int\n}\nexport fn main(x:Int)->Int{ r:=R(x)\n return x }\n''',"RECORD_CONSTRUCTOR_ARITY_MISMATCH"),
        ("ctor_type",'''module app\nrecord R { x:Int\n ok:Bool\n}\nexport fn main(x:Int)->Int{ r:=R(x,x)\n return x }\n''',"RECORD_FIELD_TYPE_MISMATCH"),
        ("unknown_field",'''module app\nrecord R { x:Int\n}\nexport fn main(x:Int)->Int{ r:=R(x)\n return r.y }\n''',"UNKNOWN_RECORD_FIELD"),
        ("heterogeneous_array",'''module app\nexport fn main(x:Int)->Int{ a:=[x,true]\n return x }\n''',"ARRAY_ELEMENT_TYPE_MISMATCH"),
        ("empty_array",'''module app\nexport fn main(x:Int)->Int{ a:=[]\n return x }\n''',"EMPTY_ARRAY_NEEDS_CONTEXT"),
        ("static_oob",'''module app\nexport fn main(x:Int)->Int{ a:=[1,2,3]\n return a[3] }\n''',"STATIC_INDEX_OUT_OF_BOUNDS"),
        ("too_long",'''module app\nexport fn main(x:Int)->Int{ a:=[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17]\n return a[0] }\n''',"fixed_array_length"),
        ("record_nested_field",'''module app\nrecord R { a: Array<Int, 2>\n}\nexport fn main(x:Int)->Int{return x}\n''',"record_field_type"),
    ]
    negatives=[]; negative_ok=True
    for nid,src,expected in negative_sources:
        r=compile_own_program({"bad.lang":src},"app.main")
        codes=[d.code for d in r.diagnostics]+[u.get("kind","") for u in r.unsupported]
        ok=(not r.accepted and expected in codes); negative_ok &= ok
        negatives.append({"id":nid,"expected":expected,"codes":codes,"ok":ok})

    # Runtime bounds guard must reject a dynamic bad index in native code.
    bounds_src='''module app
export fn main(i:Int)->Int {
 a := [10,20,30]
 return a[i]
}
'''
    bounds_report=compile_own_program({"app.lang":bounds_src},"app.main")
    bounds_rows=[]; bounds_ok=bool(bounds_report.accepted and bounds_report.artifact and compilers)
    if bounds_ok:
        for compiler in compilers:
            with tempfile.TemporaryDirectory(prefix="pcr201_bounds_") as td:
                comp=compile_program_artifact(bounds_report.artifact,compiler,Path(td))
                if not comp.get("ok"):
                    bounds_ok=False; bounds_rows.append({"compiler":compiler,"compile":False}); continue
                p=subprocess.run([comp["exe"],"3"],capture_output=True,text=True,timeout=10)
                ok=p.returncode != 0 and "INDEX_ERROR" in p.stderr
                bounds_ok &= ok; bounds_rows.append({"compiler":compiler,"returncode":p.returncode,"stderr":p.stderr.strip(),"ok":ok})

    # Manifest proves value/inline representation and absence of hidden heap allocation in R1 codegen.
    layout_ok=True; layout_rows=[]; no_heap=True
    for fid,r in reports:
        if not r.accepted or r.artifact is None: layout_ok=False; continue
        tm=r.artifact.type_manifest
        recs=[(k,v) for k,v in tm.items() if v.get("kind")=="record"]
        arrays=[(k,v) for k,v in tm.items() if v.get("kind")=="array"]
        if fid in {"record_value","record_bool","cross_module_array_param"} and not recs: layout_ok=False
        if fid in {"fixed_array_index","cross_module_array_param"} and not arrays: layout_ok=False
        for k,v in recs:
            layout_ok &= bool(v.get("value_semantics")) and 1 <= len(v.get("fields",[])) <= 8
        for k,v in arrays:
            layout_ok &= bool(v.get("inline")) and bool(v.get("bounds_checked")) and 1 <= int(v.get("length",0)) <= 16
        src=r.artifact.source.lower(); no_heap &= all(x not in src for x in ("malloc(","calloc(","realloc("))
        layout_rows.append({"family":fid,"records":recs,"arrays":arrays})

    evidence={
        "e_pcr2_roadmap_frozen_by_c220": roadmap["selection_unique"] and roadmap["c220_quality_ok"] and len(roadmap["production_r2_gates"])==8,
        "e_pcr201_value_inline_design_selected": design["selection_unique"] and design["c220_quality_ok"],
        "e_pcr201_four_layer_semantic_equivalence": bool(compilers) and len(rows)==20*len(compilers) and not mismatches,
        "e_pcr201_negative_boundaries_enforced": negative_ok,
        "e_pcr201_runtime_bounds_guard": bounds_ok,
        "e_pcr201_layout_manifest_value_inline": layout_ok,
        "e_pcr201_no_hidden_heap_allocation": no_heap,
        "e_pcr201_next_gate_selected": next_selection["selection_unique"],
    }
    Reasoner,sha=_load_reasoner()
    nodes=[{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_gpc10_heterogeneous_runtime_contracts","kind":"evidence","state":"VALID"},
        {"id":"r_production_r2_roadmap_frozen","kind":"claim","deps":["r_gpc10_heterogeneous_runtime_contracts","e_pcr2_roadmap_frozen_by_c220"],"rule_valid":True},
        {"id":"r_pcr201_value_records_fixed_arrays","kind":"claim","deps":["r_production_r2_roadmap_frozen","e_pcr201_value_inline_design_selected","e_pcr201_four_layer_semantic_equivalence","e_pcr201_negative_boundaries_enforced","e_pcr201_runtime_bounds_guard","e_pcr201_layout_manifest_value_inline","e_pcr201_no_hidden_heap_allocation"],"rule_valid":True},
    ]
    rr=Reasoner(nodes); status=rr.status("r_pcr201_value_records_fixed_arrays")
    return {
        "schema":"PCR201_VALIDATION_R1","contract":CONTRACT,"authority_effect":"NONE",
        "claim_scope":"value-semantic nominal records with 1..8 Int|Bool fields; fixed inline homogeneous Array<Int|Bool,N> for 1<=N<=16; positional record construction, field read, array literal/index, runtime bounds trap and pass-by-value internal function boundaries. Excludes heap collections, slices, mutation through aggregate projections, nested aggregate fields, generic records, FFI record ABI and production allocator semantics.",
        "roadmap_selection":roadmap,"design_selection":design,"next_selection":next_selection,"c217_sha256":sha,
        "compiler_count":len(compilers),"compilers":compilers,"case_count":20,"execution_count":len(rows),"mismatches":mismatches,
        "negative_cases":negatives,"negative_cases_ok":negative_ok,"bounds_cases":bounds_rows,"bounds_ok":bounds_ok,
        "layout_rows":layout_rows,"layout_ok":layout_ok,"no_hidden_heap":no_heap,
        "evidence":evidence,"status":status,"blockers":rr.leaf_blockers("r_pcr201_value_records_fixed_arrays"),"witness":rr.witness_path("r_pcr201_value_records_fixed_arrays"),
        "proved":status=="PROVED" and all(evidence.values()),
    }


def main():
    print(json.dumps(run_pcr201_validation(),indent=2,sort_keys=True))

if __name__=="__main__": main()
