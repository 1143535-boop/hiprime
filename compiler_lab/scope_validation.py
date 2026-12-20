from __future__ import annotations
from dataclasses import asdict, dataclass
from .scope import build_scope_graph
from .reference import validate_source, reference_session

@dataclass(frozen=True)
class ScopeFixture:
    id: str
    language: str
    source: str
    expected_reference_accept: bool
    check: str

FIXTURES=[
 ScopeFixture("swift_shadow","swift","let x = 1\nfunc f() {\n  let x = 2\n  print(x)\n}\n",True,"shadow"),
 ScopeFixture("swift_unresolved","swift","func f() {\n  print(missing)\n}\n",False,"unresolved"),
 ScopeFixture("swift_overload","swift","func pick(_ x: Int) -> Int { x }\nfunc pick(_ x: String) -> String { x }\nlet y = pick(1)\n",True,"overload"),
 ScopeFixture("swift_import","swift","import Foundation\nlet x = 1\n",True,"import"),
 ScopeFixture("cpp_shadow","cpp","int x=1;\nint f(){ int x=2; return x; }\n",True,"shadow"),
 ScopeFixture("cpp_unresolved","cpp","int f(){ return missing; }\n",False,"unresolved"),
 ScopeFixture("cpp_overload","cpp","int pick(int x){return x;}\ndouble pick(double x){return x;}\nint main(){return pick(1);}\n",True,"overload"),
 ScopeFixture("go_shadow","go","package p\nvar x int = 1\nfunc f(){ var x int = 2; println(x) }\n",True,"shadow"),
 ScopeFixture("go_unresolved","go","package p\nfunc f(){ println(missing) }\n",False,"unresolved"),
 ScopeFixture("ts_shadow","typescript","const x:number=1; function f(){ const x:number=2; console.log(x); }\n",True,"shadow"),
 ScopeFixture("ts_unresolved","typescript","function f(){ return missing; }\n",False,"unresolved"),
]


def _semantic_check(graph, check: str) -> tuple[bool, dict]:
    syms={s.id:s for s in graph.symbols}; refs={r.id:r for r in graph.references}
    if check=="unresolved":
        hits=[r for r in graph.resolutions if r.status=="UNRESOLVED" and refs[r.reference_id].name=="missing"]
        return bool(hits), {"unresolved_missing":len(hits)}
    if check=="overload":
        hits=[r for r in graph.resolutions if refs[r.reference_id].name=="pick" and r.status=="OVERLOAD_SET" and len(r.candidates)>=2]
        return bool(hits), {"overload_refs":len(hits),"candidate_counts":[len(x.candidates) for x in hits]}
    if check=="import":
        hits=[s for s in graph.symbols if s.kind=="import"]
        return bool(hits), {"imports":[s.name for s in hits]}
    if check=="shadow":
        xs=[s for s in graph.symbols if s.name=="x" and s.kind in {"variable","parameter"}]
        xrefs=[r for r in graph.references if r.name=="x"]
        resolved=[]
        for ref in xrefs:
            rr=next((z for z in graph.resolutions if z.reference_id==ref.id and z.status=="RESOLVED"),None)
            if rr: resolved.append((ref,syms[rr.candidates[0]]))
        inner=[pair for pair in resolved if pair[1].scope_id==pair[0].scope_id]
        return len(xs)>=2 and bool(inner), {"x_symbols":len(xs),"inner_resolutions":len(inner)}
    return False,{"unknown_check":check}


@reference_session()
def run_scope_validation() -> dict:
    rows=[]
    semantic_ok=True; differential_ok=True; available=0
    for f in FIXTURES:
        g=build_scope_graph(f.source,f.language,f.id)
        sem,detail=_semantic_check(g,f.check)
        ref=validate_source(f.source,f.language,f.id)
        if ref.available:
            available+=1
            diff=(ref.accepted==f.expected_reference_accept)
        else:
            diff=False
        semantic_ok &= sem
        differential_ok &= diff
        rows.append({"fixture":asdict(f),"semantic_ok":sem,"semantic_detail":detail,"reference":ref.to_dict(),"differential_ok":diff})
    return {"schema":"SCOPE_GRAPH_VALIDATION_R1","supported_subset":["swift","cpp","go","typescript"],"semantic_contract":{"nested_lexical_scopes":True,"shadowing":True,"imports_as_dependency_symbols":True,"overload_sets_name_level_only":True,"unresolved_names":True,"overload_argument_selection":False,"cross_module_export_lookup":False},"reference_available_fixtures":available,"semantic_ok":semantic_ok,"differential_ok":differential_ok,"proved":semantic_ok and differential_ok and available==len(FIXTURES),"rows":rows,"authority_effect":"NONE"}
