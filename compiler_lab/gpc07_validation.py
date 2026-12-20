from __future__ import annotations
from .invariants import require as _require

import importlib.util
from pathlib import Path
from typing import Any
import re
import subprocess
import tempfile

from .post_mvp_planning import run_gpc07_ffi_design_selection, run_after_gpc07_selection
from .own_language_program import compile_own_program, available_program_compilers
from .cfg_ssa import verify_cfg_ssa

CONTRACT="GPC-07_FFI_ABI_LAYOUT_R1"

FOREIGN_C=r'''
#include <stdint.h>
int64_t ffi_add_i64(int64_t a, int64_t b) { return a + b; }
int64_t ffi_mix_i64(int64_t x) { return x * INT64_C(3) - INT64_C(4); }
int64_t ffi_abs_i64(int64_t x) { return x < 0 ? -x : x; }
int64_t ffi_pair_i64(int64_t a, int64_t b) { return a * INT64_C(10) + b; }
'''

FIXTURES=[
    {
        "id":"direct_add",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
extern c fn cadd(a:Int, b:Int)->Int = "ffi_add_i64"
export fn main(x:Int)->Int requires unsafe {
  return cadd(x, 7)
}
'''},
        "inputs":[{"x":x} for x in (-9,-1,0,4,21)],
        "expected":lambda a:a["x"]+7,
        "symbols":["ffi_add_i64"],
    },
    {
        "id":"cross_module_ffi",
        "entry":"app.main",
        "sources":{
            "ffi.lang":'''module ffi
export extern c fn mix(x:Int)->Int = "ffi_mix_i64"
''',
            "app.lang":'''module app
import ffi
export fn main(x:Int)->Int requires unsafe {
  return ffi.mix(x) + 2
}
''',
        },
        "inputs":[{"x":x} for x in (-5,-2,0,3,10)],
        "expected":lambda a:(a["x"]*3-4)+2,
        "symbols":["ffi_mix_i64"],
    },
    {
        "id":"two_foreign_calls",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
extern c fn absv(x:Int)->Int = "ffi_abs_i64"
extern c fn add(a:Int,b:Int)->Int = "ffi_add_i64"
export fn main(x:Int)->Int requires unsafe {
  y := absv(x)
  return add(y, 5)
}
'''},
        "inputs":[{"x":x} for x in (-12,-1,0,6,17)],
        "expected":lambda a:abs(a["x"])+5,
        "symbols":["ffi_abs_i64","ffi_add_i64"],
    },
    {
        "id":"argument_order",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
extern c fn pair(a:Int,b:Int)->Int = "ffi_pair_i64"
export fn main(x:Int)->Int requires unsafe {
  return pair(x, x + 1)
}
'''},
        "inputs":[{"x":x} for x in (-3,-1,0,2,8)],
        "expected":lambda a:a["x"]*10+(a["x"]+1),
        "symbols":["ffi_pair_i64"],
    },
]

NEGATIVE=[
    ("missing_unsafe", {"app.lang":'''module app
extern c fn cadd(a:Int,b:Int)->Int = "ffi_add_i64"
export fn main(x:Int)->Int { return cadd(x,1) }
'''}, "FFI_REQUIRES_UNSAFE"),
    ("unsupported_abi", {"app.lang":'''module app
extern system fn cadd(a:Int,b:Int)->Int = "ffi_add_i64"
export fn main(x:Int)->Int { return x }
'''}, "PARSE_ERROR"),
    ("bool_ffi_type", {"app.lang":'''module app
extern c fn flag(x:Bool)->Int = "ffi_flag"
export fn main(x:Int)->Int requires unsafe { return x }
'''}, "ffi_abi_type"),
    ("mut_ffi_param", {"app.lang":'''module app
extern c fn cadd(mut a:Int,b:Int)->Int = "ffi_add_i64"
export fn main(x:Int)->Int requires unsafe { return cadd(x,1) }
'''}, "ffi_ownership_mode"),
    ("generic_extern", {"app.lang":'''module app
extern c fn ident<T:Value>(x:T)->T = "ffi_ident"
export fn main(x:Int)->Int requires unsafe { return x }
'''}, "generic_extern"),
    ("invalid_symbol", {"app.lang":'''module app
extern c fn cadd(a:Int,b:Int)->Int = "bad-symbol"
export fn main(x:Int)->Int requires unsafe { return x }
'''}, "INVALID_EXTERN_SYMBOL"),
    ("attempt_extern", {"app.lang":'''module app
extern c fn cadd(a:Int,b:Int)->Int = "ffi_add_i64"
export fn main(x:Int)->Int requires unsafe {
  y := attempt cadd(x,1)
  return y
}
'''}, "FFI_ATTEMPT_UNSUPPORTED"),
    ("extern_entry", {"app.lang":'''module app
export extern c fn main(x:Int)->Int = "ffi_mix_i64"
'''}, "extern_entry"),
]


def _load_reasoner():
    p=Path(__file__).resolve().parent/"vendor"/"c217_dependency_reasoner.py"
    spec=importlib.util.spec_from_file_location("prime_c217_gpc07",p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod.DependencyReasoner


def _compile_with_foreign(report, compiler: str, foreign_c: str, *, mutate_symbol: bool=False) -> dict[str,Any]:
    if not report.accepted or report.artifact is None:
        return {"ok":False,"error":"report_not_accepted"}
    with tempfile.TemporaryDirectory(prefix="gpc07_") as td:
        td=Path(td)
        source=report.artifact.source
        if mutate_symbol:
            syms=[v["symbol"] for v in report.ffi_manifest.get("extern_functions",{}).values()]
            if syms:
                source=source.replace(syms[0],syms[0]+"__BROKEN")
        (td/"program.c").write_text(source,encoding="utf-8")
        (td/"foreign.c").write_text(foreign_c,encoding="utf-8")
        exe=td/"program.out"
        p=subprocess.run([compiler,"-std=c11","-O0","-Wall","-Wextra",str(td/"program.c"),str(td/"foreign.c"),"-o",str(exe)],capture_output=True,text=True,timeout=30)
        if p.returncode!=0:
            return {"ok":False,"compile_failed":True,"returncode":p.returncode,"stderr":p.stderr}
        return {"ok":True,"exe_bytes":exe.read_bytes(),"compiler":compiler}


def _run_compiled_bytes(blob: bytes, args: list[str]) -> dict[str,Any]:
    with tempfile.TemporaryDirectory(prefix="gpc07_run_") as td:
        exe=Path(td)/"program.out"; exe.write_bytes(blob); exe.chmod(0o755)
        p=subprocess.run([str(exe),*args],capture_output=True,text=True,timeout=10)
        result=None; seen=False
        for row in p.stdout.splitlines():
            if row.startswith("RESULT:I:"):
                result=int(row[9:]); seen=True
        return {"ok":p.returncode==0 and seen,"result":result,"stdout":p.stdout,"stderr":p.stderr}


def _layout_probe(compiler: str) -> dict[str,Any]:
    src=r'''#include <stdint.h>
#include <stdio.h>
int main(void) {
  printf("SIZE:%zu ALIGN:%zu SIGNED:%d\n", sizeof(int64_t), _Alignof(int64_t), ((int64_t)-1 < 0) ? 1 : 0);
  return 0;
}
'''
    with tempfile.TemporaryDirectory(prefix="gpc07_layout_") as td:
        td=Path(td); c=td/"probe.c"; exe=td/"probe.out"; c.write_text(src,encoding="utf-8")
        p=subprocess.run([compiler,"-std=c11",str(c),"-o",str(exe)],capture_output=True,text=True,timeout=30)
        if p.returncode!=0: return {"ok":False,"stderr":p.stderr}
        q=subprocess.run([str(exe)],capture_output=True,text=True,timeout=10)
        m=re.search(r"SIZE:(\d+) ALIGN:(\d+) SIGNED:(\d+)",q.stdout)
        if not m: return {"ok":False,"stdout":q.stdout}
        return {"ok":q.returncode==0,"size":int(m.group(1)),"align":int(m.group(2)),"signed":m.group(3)=="1"}


def run_gpc07_validation() -> dict[str,Any]:
    design=run_gpc07_ffi_design_selection()
    next_selection=run_after_gpc07_selection()
    compilers=available_program_compilers(2)
    rows=[]; cases=0; compiled=0; mismatches=[]; all_accept=True; cfg_ok=True
    manifests_ok=True; symbols_ok=True; unsafe_boundary=True
    reports={}
    for fx in FIXTURES:
        r=compile_own_program(fx["sources"],fx["entry"]); reports[fx["id"]]=r
        all_accept &= r.accepted
        cfg_ok &= all(verify_cfg_ssa(fn)["accepted"] for fn in r.cfg_functions.values())
        if r.accepted and r.artifact is not None:
            am=r.artifact.abi_manifest
            manifests_ok &= am.get("abi")=="c" and am.get("scalar_layout",{}).get("Int",{}).get("bits")==64
            emitted=r.artifact.source
            symbols_ok &= all((f"extern int64_t {s}(" in emitted and f"{s}(" in emitted) for s in fx["symbols"])
            for caller,callees in r.call_graph.items():
                if any(r.artifact.signature_manifest.get(c,{}).get("extern_abi") for c in callees):
                    unsafe_boundary &= "unsafe" in r.artifact.signature_manifest[caller].get("capabilities",[])
            for args in fx["inputs"]:
                cases += 1
                expected=fx["expected"](args)
                for c in compilers:
                    built=_compile_with_foreign(r,c,FOREIGN_C)
                    compiled += 1
                    if not built.get("ok"):
                        mismatches.append({"fixture":fx["id"],"args":args,"compiler":c,"detail":built}); continue
                    ef=r.cfg_functions[r.entry]
                    argv=[str(args[ef.values[v].source_name]) for v in ef.params]
                    observed=_run_compiled_bytes(built["exe_bytes"],argv)
                    if not observed.get("ok") or observed.get("result") != expected:
                        mismatches.append({"fixture":fx["id"],"args":args,"compiler":c,"expected":expected,"observed":observed})
        rows.append({"id":fx["id"],"accepted":r.accepted,"diagnostics":[d.code for d in r.diagnostics],"unsupported":[x.get("kind") for x in r.unsupported]})

    negatives=[]; negative_ok=True
    for nid,sources,expected in NEGATIVE:
        r=compile_own_program(sources,"app.main")
        codes=[d.code for d in r.diagnostics]; unsupported=[x.get("kind") for x in r.unsupported]
        ok=(not r.accepted) and (expected in codes or expected in unsupported)
        negative_ok &= ok
        negatives.append({"id":nid,"ok":ok,"expected":expected,"codes":codes,"unsupported":unsupported})

    layouts=[_layout_probe(c) for c in compilers]
    layout_ok=(len(layouts)>=2 and all(x.get("ok") and x.get("size")==8 and x.get("signed") for x in layouts)
               and len({x.get("align") for x in layouts})==1)

    missing_symbol_detected=False
    base=reports.get("direct_add")
    if base and base.accepted and compilers:
        bad=_compile_with_foreign(base,compilers[0],FOREIGN_C,mutate_symbol=True)
        missing_symbol_detected=(not bad.get("ok")) and bad.get("compile_failed") is True

    evidence={
        "e_gpc07_c220_explicit_ffi_selected":design["selection_unique"] and design["c220_quality_ok"],
        "e_extern_c_source_frontend_and_manifest":all_accept and manifests_ok and symbols_ok,
        "e_explicit_unsafe_authority_boundary":unsafe_boundary and negative_ok,
        "e_exact_width_int64_layout_cross_toolchain":layout_ok,
        "e_ffi_cfg_verification":cfg_ok,
        "e_native_foreign_link_and_execution":cases==20 and len(compilers)>=2 and compiled==cases*len(compilers) and not mismatches,
        "e_negative_ffi_boundaries":negative_ok,
        "e_foreign_symbol_corruption_detected_by_linker":missing_symbol_detected,
        "e_next_gate_selected_by_analyzer":next_selection["selection_unique"],
    }
    Reasoner=_load_reasoner()
    nodes=[{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_gpc01_typed_calls_modules","kind":"evidence","state":"VALID"},
        {"id":"r_gpc03_algebraic_data_option_match","kind":"evidence","state":"VALID"},
        {"id":"r_gpc07_ffi_abi_layout","kind":"claim","deps":["r_gpc01_typed_calls_modules","r_gpc03_algebraic_data_option_match",*evidence.keys()],"rule_valid":True},
    ]
    rr=Reasoner(nodes); status=rr.status("r_gpc07_ffi_abi_layout")
    return {
        "contract":CONTRACT,
        "scope":"finite explicit C-ABI FFI subset: source-level extern c symbol declarations, exact-width signed Int/int64_t scalar by-value parameters/results, direct caller-side requires unsafe authority, native link against external C object; no pointers, structs, callbacks, varargs, ownership transfer, C header import, or cross-platform aggregate-layout claim",
        "design_selection":design,
        "next_selection":next_selection,
        "compilers":compilers,
        "fixtures":rows,
        "negative":negatives,
        "layout_probes":layouts,
        "cases":cases,
        "compiled_executions":compiled,
        "mismatches":mismatches,
        "mutation":{"missing_symbol_detected":missing_symbol_detected},
        "evidence":evidence,
        "claim_status":status,
        "blockers":rr.leaf_blockers("r_gpc07_ffi_abi_layout"),
        "witness":rr.witness_path("r_gpc07_ffi_abi_layout"),
    }
