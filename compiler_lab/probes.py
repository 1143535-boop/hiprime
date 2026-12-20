from __future__ import annotations
from dataclasses import asdict, dataclass
from .reference import validate_source, reference_session

@dataclass(frozen=True)
class Probe:
    id: str
    source: str
    meaning: str

PROBES={
"swift":[
 Probe("mutable_reassign","var x: Int = 1\nx = 2\n","mutable binding can be reassigned"),
 Probe("immutable_reassign","let x: Int = 1\nx = 2\n","immutable binding rejects reassignment"),
 Probe("type_mismatch","let x: Int = \"text\"\n","static type mismatch is rejected"),
 Probe("generic_identity","func id<T>(_ x: T) -> T { x }\nlet y = id(1)\n","parametric generic function compiles"),
 Probe("async_surface","func f() async -> Int { 1 }\n","async function compiles")],
"cpp":[
 Probe("mutable_reassign","int main(){ int x=1; x=2; return x; }","mutable binding can be reassigned"),
 Probe("immutable_reassign","int main(){ const int x=1; x=2; return x; }","const binding rejects reassignment"),
 Probe("type_mismatch","int main(){ int x = \"text\"; return x; }","static type mismatch is rejected"),
 Probe("generic_identity","template<class T> T id(T x){return x;} int main(){return id(1);}","template generic compiles")],
"go":[
 Probe("mutable_reassign","package p\nfunc f(){ var x int=1; x=2; _=x }\n","mutable binding can be reassigned"),
 Probe("immutable_reassign","package p\nfunc f(){ const x int=1; x=2; _=x }\n","const binding rejects reassignment"),
 Probe("type_mismatch","package p\nvar x int = \"text\"\n","static type mismatch is rejected"),
 Probe("generic_identity","package p\nfunc id[T any](x T) T { return x }\nvar y=id(1)\n","generic function compiles")],
"kotlin":[
 Probe("mutable_reassign","fun f(){ var x:Int=1; x=2; println(x) }","mutable binding can be reassigned"),
 Probe("immutable_reassign","fun f(){ val x:Int=1; x=2; println(x) }","val binding rejects reassignment"),
 Probe("type_mismatch","val x:Int = \"text\"\n","static type mismatch is rejected"),
 Probe("generic_identity","fun <T> id(x:T):T=x\nval y=id(1)\n","generic function compiles")],
"typescript":[
 Probe("mutable_reassign","let x:number=1; x=2;","mutable binding can be reassigned"),
 Probe("immutable_reassign","const x:number=1; x=2;","const binding rejects reassignment"),
 Probe("type_mismatch","const x:number = \"text\";","static type mismatch is rejected"),
 Probe("generic_identity","function id<T>(x:T):T{return x}; const y=id(1);","generic function compiles"),
 Probe("async_surface","async function f():Promise<number>{return 1}","async function compiles")],
"python":[
 Probe("mutable_reassign","x: int = 1\nx = 2\n","ordinary binding can be reassigned"),
 Probe("immutable_reassign","x: int = 1\nx = 2\n","syntax compiler does not enforce immutability"),
 Probe("type_mismatch","x: int = 'text'\n","runtime language compiler accepts annotation mismatch"),
 Probe("generic_identity","from typing import TypeVar\nT=TypeVar('T')\ndef ident(x:T)->T: return x\ny=ident(1)\n","typing generic syntax compiles"),
 Probe("async_surface","async def f()->int:\n    return 1\n","async function compiles")]
}

@reference_session()
def run_probes(languages=None):
    languages=languages or list(PROBES)
    out={}
    for lang in languages:
        rows=[]
        for p in PROBES.get(lang,[]):
            r=validate_source(p.source,lang,p.id)
            rows.append({"probe":asdict(p),"reference":r.to_dict()})
        out[lang]=rows
    return {"schema":"COMPILER_LAB_REFERENCE_PROBES_R1","languages":out,"authority_effect":"NONE"}

def infer_facts(report):
    facts={}
    for lang,rows in report["languages"].items():
        m={r["probe"]["id"]:r["reference"]["accepted"] for r in rows if r["reference"]["available"]}
        facts[lang]={
          "reference_available": bool(m),
          "mutable_reassign_compiles": m.get("mutable_reassign"),
          "immutability_enforced_by_compiler": (m.get("immutable_reassign") is False) if m.get("immutable_reassign") is not None else None,
          "annotation_or_static_type_mismatch_rejected": (m.get("type_mismatch") is False) if m.get("type_mismatch") is not None else None,
          "generic_probe_compiles": m.get("generic_identity"),
          "async_probe_compiles": m.get("async_surface")
        }
    return facts
