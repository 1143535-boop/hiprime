from __future__ import annotations
from .invariants import require as _require

import importlib.util
from copy import deepcopy
from pathlib import Path
from typing import Any

from .post_mvp_planning import run_gpc06_concurrency_design_selection, run_after_gpc06_selection
from .own_language_program import (
    compile_own_program, run_program_case, available_program_compilers,
    eval_ast_program, eval_cfg_program,
)
from .cfg_ssa import verify_cfg_ssa

CONTRACT="GPC-06_STRUCTURED_CONCURRENCY_R1"

FIXTURES=[
    {
        "id":"parallel_pair",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
fn twice(x:Int)->Int with async { return x * 2 }
fn plus(x:Int)->Int with async { return x + 3 }
export fn main(x:Int)->Int {
  a := spawn twice(x)
  b := spawn plus(x)
  y := await a
  z := await b
  return y + z
}
'''},
        "inputs":[{"x":x} for x in (-4,-1,0,3,9)],
    },
    {
        "id":"cross_module_tasks",
        "entry":"app.main",
        "sources":{
            "math.lang":'''module math
export fn square(x:Int)->Int with async { return x * x }
export fn inc(x:Int)->Int with async { return x + 1 }
''',
            "app.lang":'''module app
import math
export fn main(x:Int)->Int {
  a := spawn math.square(x)
  b := spawn math.inc(x)
  p := await a
  q := await b
  return p + q
}
''',
        },
        "inputs":[{"x":x} for x in (-3,-1,0,2,6)],
    },
    {
        "id":"async_typed_error",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
type Fail { negative(Int); zero }
fn checked(x:Int)->Int with async, throw Fail {
  if x < 0 { throw Fail.negative(0 - x) }
  if x == 0 { throw Fail.zero() }
  return x + 10
}
export fn main(x:Int)->Int {
  t := spawn checked(x)
  r := await t
  match r {
    ok(v) => { return v }
    err(e) => {
      match e {
        negative(code) => { return code }
        zero => { return 100 }
      }
    }
  }
}
'''},
        "inputs":[{"x":x} for x in (-7,-2,0,1,8)],
    },
    {
        "id":"explicit_cancel_and_join",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
fn discarded(x:Int)->Int with async { return x * x }
fn kept(x:Int)->Int with async { return x + 5 }
export fn main(x:Int)->Int {
  dropme := spawn discarded(x)
  keep := spawn kept(x)
  cancel dropme
  y := await keep
  return y
}
'''},
        "inputs":[{"x":x} for x in (-5,-1,0,4,11)],
    },
]

NEGATIVE=[
    ("spawn_non_async", {"app.lang":'''module app
fn f(x:Int)->Int { return x }
export fn main(x:Int)->Int { t:=spawn f(x); y:=await t; return y }
'''}, "SPAWN_NON_ASYNC"),
    ("direct_async_call", {"app.lang":'''module app
fn f(x:Int)->Int with async { return x }
export fn main(x:Int)->Int { return f(x) }
'''}, "ASYNC_CALL_REQUIRES_SPAWN"),
    ("await_non_task", {"app.lang":'''module app
export fn main(x:Int)->Int { y:=await x; return y }
'''}, "AWAIT_NON_TASK"),
    ("double_await", {"app.lang":'''module app
fn f(x:Int)->Int with async { return x }
export fn main(x:Int)->Int { t:=spawn f(x); a:=await t; b:=await t; return a+b }
'''}, "TASK_ALREADY_RESOLVED"),
    ("unresolved_task", {"app.lang":'''module app
fn f(x:Int)->Int with async { return x }
export fn main(x:Int)->Int { t:=spawn f(x); x2:=x+1; return x2 }
'''}, "TASKS_PENDING_ACROSS_CONTROL_FLOW"),
    ("cancel_non_task", {"app.lang":'''module app
export fn main(x:Int)->Int { cancel x; return x }
'''}, "CANCEL_NON_TASK"),
    ("await_after_cancel", {"app.lang":'''module app
fn f(x:Int)->Int with async { return x }
export fn main(x:Int)->Int { t:=spawn f(x); cancel t; y:=await t; return y }
'''}, "TASK_ALREADY_RESOLVED"),
    ("async_mut_param", {"app.lang":'''module app
fn f(mut x:Int)->Int with async { return x }
export fn main(x:Int)->Int { t:=spawn f(x); y:=await t; return y }
'''}, "async_ownership_mode"),
    ("nested_spawn", {"app.lang":'''module app
fn f(x:Int)->Int with async { return x+1 }
export fn main(x:Int)->Int {
  if x > 0 { t:=spawn f(x); y:=await t; return y } else { return x }
}
'''}, "nested_task_control"),
    ("pending_across_branch", {"app.lang":'''module app
fn f(x:Int)->Int with async { return x+1 }
export fn main(x:Int)->Int {
  t:=spawn f(x)
  if x>0 { return x } else { return 0 }
  y:=await t
  return y
}
'''}, "TASKS_PENDING_ACROSS_CONTROL_FLOW"),
]


def _load_reasoner():
    p=Path(__file__).resolve().parent/"vendor"/"c217_dependency_reasoner.py"
    spec=importlib.util.spec_from_file_location("prime_c217_gpc06",p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod.DependencyReasoner


def _mutate_spawn_target(report) -> dict[str,Any]:
    mutated=deepcopy(report)
    fn=mutated.cfg_functions.get("app.main")
    if fn is None: return {"changed":False,"report":mutated}
    spawns=[ins for b in fn.blocks for ins in b.instructions if ins.op=="spawn"]
    if len(spawns)<2: return {"changed":False,"report":mutated}
    before=str(spawns[0].literal); after=str(spawns[1].literal); spawns[0].literal=after
    return {"changed":before!=after,"before":before,"after":after,"report":mutated}


def run_gpc06_validation() -> dict[str,Any]:
    design=run_gpc06_concurrency_design_selection(); next_selection=run_after_gpc06_selection()
    compilers=available_program_compilers(2)
    rows=[]; cases=0; compiled=0; mismatches=[]; all_accept=True; cfg_ok=True
    reports={}; spawn_ops=await_ops=cancel_ops=0; native_threads=True; parallel_shape=False
    isolation=True; typed_error_task=False; cancellation_case=False
    for fx in FIXTURES:
        r=compile_own_program(fx["sources"],fx["entry"]); reports[fx["id"]]=r; all_accept &= r.accepted
        for fn in r.cfg_functions.values():
            cfg_ok &= verify_cfg_ssa(fn)["accepted"]
            ops=[ins.op for b in fn.blocks for ins in b.instructions]
            spawn_ops += ops.count("spawn"); await_ops += ops.count("await"); cancel_ops += ops.count("task_cancel")
        if r.artifact:
            src=r.artifact.source
            native_threads &= all(x in src for x in ("#include <threads.h>","thrd_create","thrd_join"))
            isolation &= "mtx_" not in src and not any(x in src for x in ("pthread_mutex","pthread_rwlock","pthread_cond","pthread_spin","pthread_barrier"))  # REV89: macOS shim uses pthread_create/join only; locking stays forbidden
        if fx["id"]=="parallel_pair" and r.accepted:
            main=r.cfg_functions["app.main"]
            linear=[ins.op for b in main.blocks for ins in b.instructions]
            try:
                first_await=linear.index("await")
                parallel_shape=sum(1 for x in linear[:first_await] if x=="spawn")>=2
            except ValueError:
                parallel_shape=False
        if fx["id"]=="async_typed_error" and r.accepted:
            typed_error_task=any(ins.op=="spawn" for b in r.cfg_functions["app.main"].blocks for ins in b.instructions) and any(v.get("typed_error_outcome") for v in r.artifact.type_manifest.values())
        if fx["id"]=="explicit_cancel_and_join" and r.accepted:
            cancellation_case=any(ins.op=="task_cancel" for b in r.cfg_functions["app.main"].blocks for ins in b.instructions)
        if r.accepted:
            for args in fx["inputs"]:
                cases+=1
                for c in compilers:
                    compiled+=1; one=run_program_case(r,args,c)
                    if not one["ok"]: mismatches.append({"fixture":fx["id"],"args":args,"detail":one})
        rows.append({"id":fx["id"],"accepted":r.accepted,"diagnostics":[d.code for d in r.diagnostics],"unsupported":[x.get("kind") for x in r.unsupported]})

    negatives=[]; negative_ok=True
    for nid,sources,expected in NEGATIVE:
        r=compile_own_program(sources,"app.main")
        codes=[d.code for d in r.diagnostics]; unsupported=[x.get("kind") for x in r.unsupported]
        ok=(not r.accepted) and (expected in codes or expected in unsupported)
        negative_ok &= ok
        negatives.append({"id":nid,"ok":ok,"expected":expected,"codes":codes,"unsupported":unsupported})

    mutation={"ok":False}
    base=reports.get("parallel_pair")
    if base and base.accepted:
        args={"x":4}; source=eval_ast_program(base,args); m=_mutate_spawn_target(base)
        if m["changed"]:
            try:
                cfg=eval_cfg_program(m["report"],args)
                mutation={"ok":cfg!=source,"source":source,"mutated_cfg":cfg,"before":m["before"],"after":m["after"]}
            except Exception as exc:
                mutation={"ok":True,"source":source,"mutated_cfg_error":repr(exc),"before":m["before"],"after":m["after"]}

    evidence={
        "e_gpc06_c220_lexical_tasks_selected": design["selection_unique"] and design["c220_quality_ok"],
        "e_native_c11_thread_backend": all_accept and native_threads and spawn_ops>=7 and await_ops>=6,
        "e_parallel_spawn_before_join_shape": parallel_shape,
        "e_task_ownership_isolated_by_copy": all_accept and isolation,
        "e_task_handles_non_escaping_and_exactly_resolved": negative_ok,
        "e_async_typed_error_composes_with_outcome": typed_error_task,
        "e_explicit_cancel_closes_child_scope": cancellation_case and cancel_ops>=1,
        "e_structured_concurrency_cfg_verification": cfg_ok,
        "e_four_way_concurrency_equivalence": cases==20 and len(compilers)>=2 and compiled==cases*len(compilers) and not mismatches,
        "e_negative_concurrency_boundaries": negative_ok,
        "e_independent_spawn_target_corruption_detected": mutation.get("ok") is True,
        "e_next_gate_selected_by_analyzer": next_selection["selection_unique"],
    }
    Reasoner=_load_reasoner()
    nodes=[{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_gpc01_typed_calls_modules","kind":"evidence","state":"VALID"},
        {"id":"r_gpc05_typed_errors_cleanup","kind":"evidence","state":"VALID"},
        {"id":"r_gpc06_structured_concurrency","kind":"claim","deps":["r_gpc01_typed_calls_modules","r_gpc05_typed_errors_cleanup",*evidence.keys()],"rule_valid":True},
    ]
    rr=Reasoner(nodes); status=rr.status("r_gpc06_structured_concurrency")
    return {
        "contract":CONTRACT,
        "scope":"finite structured-concurrency subset: explicit spawn/await/cancel, synchronous process entry, pure CPU async workers, read-only primitive copied arguments, Int|Bool success values, optional single typed error, linear top-level task lifecycle; cancel guarantees scope closure/result discard but not preemptive interruption",
        "design_selection":design,
        "next_selection":next_selection,
        "compilers":compilers,
        "fixtures":rows,
        "negative":negatives,
        "cases":cases,"compiled_executions":compiled,"mismatches":mismatches,
        "spawn_ops":spawn_ops,"await_ops":await_ops,"cancel_ops":cancel_ops,
        "mutation":mutation,"evidence":evidence,
        "claim_status":status,"blockers":rr.leaf_blockers("r_gpc06_structured_concurrency"),"witness":rr.witness_path("r_gpc06_structured_concurrency"),
    }
