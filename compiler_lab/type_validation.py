from __future__ import annotations
from dataclasses import asdict, dataclass
from .typecheck import check_types
from .reference import validate_source, reference_session


@dataclass(frozen=True)
class TypeFixture:
    id: str
    language: str
    source: str
    expected_reference_accept: bool
    expected_lab_accept: bool
    check: str
    selected_param: str | None = None


FIXTURES = [
    TypeFixture("swift_literal_ok","swift",'let x: Int = 1\n',True,True,"accept"),
    TypeFixture("swift_literal_bad","swift",'let x: Int = "no"\n',False,False,"mismatch"),
    TypeFixture("swift_overload_int","swift",'func pick(_ x: Int) -> Int { return x }\nfunc pick(_ x: String) -> String { return x }\nlet y = pick(1)\n',True,True,"selected","Int"),
    TypeFixture("swift_call_bad","swift",'func inc(_ x: Int) -> Int { return x }\nlet y = inc("no")\n',False,False,"no_match"),
    TypeFixture("swift_return_bad","swift",'func bad() -> Int { return "x" }\n',False,False,"return_mismatch"),

    TypeFixture("cpp_literal_ok","cpp",'int x = 1;\n',True,True,"accept"),
    TypeFixture("cpp_literal_bad","cpp",'int x = "no";\n',False,False,"mismatch"),
    TypeFixture("cpp_overload_int","cpp",'int pick(int x){return x;}\ndouble pick(double x){return x;}\nint main(){ return pick(1); }\n',True,True,"selected","Int"),
    TypeFixture("cpp_call_bad","cpp",'int inc(int x){return x;}\nint main(){ return inc("no"); }\n',False,False,"no_match"),
    TypeFixture("cpp_return_bad","cpp",'int bad(){ return "x"; }\n',False,False,"return_mismatch"),

    TypeFixture("go_literal_ok","go",'package p\nvar x int = 1\n',True,True,"accept"),
    TypeFixture("go_literal_bad","go",'package p\nvar x int = "no"\n',False,False,"mismatch"),
    TypeFixture("go_call_ok","go",'package p\nfunc inc(x int) int { return x }\nvar y int = inc(1)\n',True,True,"selected","Int"),
    TypeFixture("go_call_bad","go",'package p\nfunc inc(x int) int { return x }\nvar y int = inc("no")\n',False,False,"no_match"),
    TypeFixture("go_return_bad","go",'package p\nfunc bad() int { return "x" }\n',False,False,"return_mismatch"),

    TypeFixture("ts_literal_ok","typescript",'const x: number = 1;\n',True,True,"accept"),
    TypeFixture("ts_literal_bad","typescript",'const x: number = "no";\n',False,False,"mismatch"),
    TypeFixture("ts_call_ok","typescript",'function inc(x: number): number { return x; }\nconst y: number = inc(1);\n',True,True,"selected","Number"),
    TypeFixture("ts_call_bad","typescript",'function inc(x: number): number { return x; }\nconst y: number = inc("no");\n',False,False,"no_match"),
    TypeFixture("ts_overload_number","typescript",'declare function pick(x: number): number;\ndeclare function pick(x: string): string;\nconst y: number = pick(1);\n',True,True,"selected","Number"),
    TypeFixture("ts_return_bad","typescript",'function bad(): number { return "x"; }\n',False,False,"return_mismatch"),
]


def _semantic_check(report, f: TypeFixture) -> tuple[bool, dict]:
    errors=[d for d in report.diagnostics if d.severity=="error"]
    if f.check=="accept":
        return report.accepted, {"errors":[d.code for d in errors]}
    if f.check=="mismatch":
        hits=[d for d in errors if d.code=="TYPE_MISMATCH"]
        return bool(hits) and not report.accepted, {"type_mismatch":len(hits)}
    if f.check=="no_match":
        hits=[d for d in errors if d.code=="NO_MATCHING_OVERLOAD"]
        return bool(hits) and not report.accepted, {"no_match":len(hits)}
    if f.check=="return_mismatch":
        hits=[d for d in errors if d.code=="RETURN_TYPE_MISMATCH"]
        return bool(hits) and not report.accepted, {"return_mismatch":len(hits)}
    if f.check=="selected":
        calls=[c for c in report.calls if c.status=="SELECTED"]
        if not calls: return False,{"selected":0}
        selected=calls[-1]
        ranked=next((x for x in selected.ranked if x.get("symbol")==selected.selected_symbol),{})
        params=ranked.get("params",[])
        ok=report.accepted and (f.selected_param is None or (params and params[0]==f.selected_param))
        return ok,{"selected":selected.selected_symbol,"params":params,"argument_types":selected.argument_types}
    return False,{"unknown":f.check}


@reference_session()
def run_type_validation() -> dict:
    rows=[]; semantic_ok=True; differential_ok=True; available=0
    for f in FIXTURES:
        rep=check_types(f.source,f.language,f.id)
        sem,detail=_semantic_check(rep,f)
        ref=validate_source(f.source,f.language,f.id)
        diff=False
        if ref.available:
            available+=1
            diff=(ref.accepted==f.expected_reference_accept==rep.accepted)
        semantic_ok &= sem and (rep.accepted==f.expected_lab_accept)
        differential_ok &= diff
        rows.append({"fixture":asdict(f),"semantic_ok":sem,"semantic_detail":detail,"lab":rep.to_dict(),"reference":ref.to_dict(),"differential_ok":diff})
    return {
        "schema":"TYPE_CONSTRAINT_VALIDATION_R1",
        "supported_subset":["swift","cpp","go","typescript"],
        "semantic_contract":{
            "primitive_annotations":True,
            "literal_constraints":True,
            "simple_variable_initializers":True,
            "function_call_constraints":True,
            "finite_overload_ranking":True,
            "type_directed_overload_selection":True,
            "simple_return_constraints":True,
            "generics":False,
            "protocols_concepts_interfaces":False,
            "full_language_coercion_rules":False,
            "member_lookup":False,
            "cross_module_types":False,
        },
        "reference_available_fixtures":available,
        "semantic_ok":semantic_ok,
        "differential_ok":differential_ok,
        "proved":semantic_ok and differential_ok and available==len(FIXTURES),
        "rows":rows,
        "authority_effect":"NONE",
    }
