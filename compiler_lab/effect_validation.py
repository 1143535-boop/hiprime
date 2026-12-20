from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import product
from typing import Any

from .effect import check_effect_program
from .effect_adapter import check_source_effects
from .reference import validate_source, reference_session


@dataclass(frozen=True)
class EffectFixture:
    id: str
    program: dict[str, Any]
    expect_accept: bool
    expect_code: str | None = None


def _fn(name, effects=(), capabilities=(), domain="cpu", ops=(), calls=()):
    return {"name":name,"effects":list(effects),"capabilities":list(capabilities),"domain":domain,"ops":list(ops),"calls":list(calls)}


EVENT_FIXTURES = [
    EffectFixture("pure_ok",{"functions":[_fn("f")]},True),
    EffectFixture("direct_io_declared",{"functions":[_fn("f",("io",),ops=({"effect":"io"},))]},True),
    EffectFixture("direct_io_missing",{"functions":[_fn("f",ops=({"effect":"io"},))]},False,"MISSING_EFFECT_DECL"),
    EffectFixture("io_propagates",{"functions":[_fn("leaf",("io",),ops=({"effect":"io"},)),_fn("top",("io",),calls=({"callee":"leaf"},))]},True),
    EffectFixture("io_transitive_missing",{"functions":[_fn("leaf",("io",),ops=({"effect":"io"},)),_fn("mid",("io",),calls=({"callee":"leaf"},)),_fn("top",calls=({"callee":"mid"},))]},False,"MISSING_EFFECT_DECL"),
    EffectFixture("async_await_ok",{"functions":[_fn("leaf",("async",),ops=({"effect":"async"},)),_fn("top",("async",),calls=({"callee":"leaf","markers":["await"]},))]},True),
    EffectFixture("async_missing_await",{"functions":[_fn("leaf",("async",),ops=({"effect":"async"},)),_fn("top",("async",),calls=({"callee":"leaf"},))]},False,"MISSING_AWAIT"),
    EffectFixture("async_caller_not_async",{"functions":[_fn("leaf",("async",),ops=({"effect":"async"},)),_fn("top",calls=({"callee":"leaf","markers":["await"]},))]},False,"MISSING_EFFECT_DECL"),
    EffectFixture("throw_propagates",{"functions":[_fn("leaf",("throw:E",),ops=({"effect":"throw:E"},)),_fn("top",("throw:E",),calls=({"callee":"leaf","markers":["try"]},))]},True),
    EffectFixture("throw_missing_try",{"functions":[_fn("leaf",("throw:E",),ops=({"effect":"throw:E"},)),_fn("top",("throw:E",),calls=({"callee":"leaf"},))]},False,"MISSING_TRY"),
    EffectFixture("throw_handled",{"functions":[_fn("leaf",("throw:E",),ops=({"effect":"throw:E"},)),_fn("top",calls=({"callee":"leaf","handles":["throw:E"]},))]},True),
    EffectFixture("throw_wildcard_decl",{"functions":[_fn("leaf",("throw:E",),ops=({"effect":"throw:E"},)),_fn("top",("throw:*",),calls=({"callee":"leaf","markers":["try"]},))]},True),
    EffectFixture("unsafe_local_grant",{"functions":[_fn("f",ops=({"capability":"unsafe","grants":["unsafe"]},))]},True),
    EffectFixture("unsafe_missing",{"functions":[_fn("f",ops=({"capability":"unsafe"},))]},False,"MISSING_CAPABILITY"),
    EffectFixture("callee_capability_from_signature",{"functions":[_fn("leaf",capabilities=("unsafe",)),_fn("top",capabilities=("unsafe",),calls=({"callee":"leaf"},))]},True),
    EffectFixture("callee_capability_missing",{"functions":[_fn("leaf",capabilities=("unsafe",)),_fn("top",calls=({"callee":"leaf"},))]},False,"MISSING_CAPABILITY"),
    EffectFixture("domain_transfer_ok",{"functions":[_fn("kernel",domain="gpu"),_fn("top",calls=({"callee":"kernel","transfer":"gpu"},))]},True),
    EffectFixture("domain_transfer_missing",{"functions":[_fn("kernel",domain="gpu"),_fn("top",calls=({"callee":"kernel"},))]},False,"MISSING_DOMAIN_TRANSFER"),
    EffectFixture("domain_transfer_wrong",{"functions":[_fn("kernel",domain="gpu"),_fn("top",calls=({"callee":"kernel","transfer":"quantum"},))]},False,"WRONG_DOMAIN_TRANSFER"),
    EffectFixture("cross_domain_cap_transfer_ok",{"functions":[_fn("q",capabilities=("quantum-access",),domain="quantum"),_fn("top",capabilities=("quantum-access",),calls=({"callee":"q","transfer":"quantum","transfer_capabilities":["quantum-access"]},))]},True),
    EffectFixture("cross_domain_cap_not_transferred",{"functions":[_fn("q",capabilities=("quantum-access",),domain="quantum"),_fn("top",capabilities=("quantum-access",),calls=({"callee":"q","transfer":"quantum"},))]},False,"CAPABILITY_NOT_TRANSFERRED"),
    EffectFixture("recursive_fixed_point",{"functions":[_fn("a",("io",),calls=({"callee":"b"},)),_fn("b",("io",),ops=({"effect":"io"},),calls=({"callee":"a"},))]},True),
]


def _oracle(effect: str, caller_declared: bool, marker: bool, handled: bool) -> bool:
    if effect == "none": return True
    if effect == "io": return caller_declared
    if effect == "async": return marker and caller_declared
    if effect == "throw:E": return handled or (marker and caller_declared)
    raise AssertionError(effect)


def _oracle_matrix() -> dict[str, Any]:
    checked=0; mismatches=[]
    for effect,decl,marker,handled in product(("none","io","async","throw:E"),(False,True),(False,True),(False,True)):
        leaf_effects=() if effect=="none" else (effect,)
        leaf_ops=() if effect=="none" else ({"effect":effect},)
        top_effects=leaf_effects if decl else ()
        call={"callee":"leaf"}
        if marker:
            call["markers"]=["await" if effect=="async" else "try"]
        if handled and effect=="throw:E": call["handles"]=["throw:E"]
        p={"functions":[_fn("leaf",leaf_effects,ops=leaf_ops),_fn("top",top_effects,calls=(call,))]}
        rep=check_effect_program(p,"oracle")
        expected=_oracle(effect,decl,marker,handled)
        checked+=1
        if rep.accepted != expected:
            mismatches.append({"effect":effect,"declared":decl,"marker":marker,"handled":handled,"expected":expected,"actual":rep.accepted,"codes":[d.code for d in rep.diagnostics]})
    # Independent authority/domain truth table.
    for has_cap, transferred, boundary in product((False,True),(False,True),(False,True)):
        call={"callee":"q"}
        if boundary: call["transfer"]="quantum"
        if transferred: call["transfer_capabilities"]=["quantum-access"]
        p={"functions":[_fn("q",capabilities=("quantum-access",),domain="quantum"),_fn("top",capabilities=("quantum-access",) if has_cap else (),calls=(call,))]}
        rep=check_effect_program(p,"oracle-domain")
        expected=has_cap and transferred and boundary
        checked+=1
        if rep.accepted != expected:
            mismatches.append({"domain_case":[has_cap,transferred,boundary],"expected":expected,"actual":rep.accepted,"codes":[d.code for d in rep.diagnostics]})
    return {"checked":checked,"mismatches":mismatches,"proved":not mismatches}


SWIFT_REFERENCE_FIXTURES = [
    ("swift_async_ok", 'func leaf() async -> Int { 1 }\nfunc top() async -> Int { await leaf() }\n', True),
    ("swift_async_missing_await", 'func leaf() async -> Int { 1 }\nfunc top() async -> Int { leaf() }\n', False),
    ("swift_async_sync_caller", 'func leaf() async -> Int { 1 }\nfunc top() -> Int { await leaf() }\n', False),
    ("swift_throw_ok", 'enum E: Error { case bad }\nfunc leaf() throws -> Int { throw E.bad }\nfunc top() throws -> Int { try leaf() }\n', True),
    ("swift_throw_missing_try", 'enum E: Error { case bad }\nfunc leaf() throws -> Int { throw E.bad }\nfunc top() throws -> Int { leaf() }\n', False),
    ("swift_throw_nonthrows", 'enum E: Error { case bad }\nfunc leaf() throws -> Int { throw E.bad }\nfunc top() -> Int { try leaf() }\n', False),
]

TS_PY_REFERENCE_FIXTURES = [
    ("ts_await_async_ok","typescript",'async function f(){ await Promise.resolve(1); }\n',True),
    ("ts_await_sync_bad","typescript",'function f(){ await Promise.resolve(1); }\n',False),
    ("py_await_async_ok","python",'async def f():\n    await g()\nasync def g():\n    return 1\n',True),
    ("py_await_sync_bad","python",'def f():\n    await g()\n',False),
]


@reference_session()
def run_effect_validation() -> dict[str, Any]:
    rows=[]; semantic_ok=True
    for f in EVENT_FIXTURES:
        rep=check_effect_program(f.program,f.id)
        codes=[d.code for d in rep.diagnostics]
        ok=rep.accepted==f.expect_accept and (f.expect_code is None or f.expect_code in codes)
        semantic_ok &= ok
        rows.append({"fixture":asdict(f),"semantic_ok":ok,"report":rep.to_dict()})

    oracle=_oracle_matrix()

    swift_rows=[]; swift_ok=True; swift_available=0; adapter_ok=True
    for fid,src,expected in SWIFT_REFERENCE_FIXTURES:
        ref=validate_source(src,"swift",fid)
        if ref.available: swift_available += 1
        ref_match=bool(ref.available and ref.accepted==expected)
        swift_ok &= ref_match
        adap=check_source_effects(src,"swift",fid)
        adapter_match=(adap.accepted==expected)
        adapter_ok &= adapter_match
        swift_rows.append({"id":fid,"expected_accept":expected,"reference":ref.to_dict(),"reference_ok":ref_match,"adapter":adap.to_dict(),"adapter_ok":adapter_match})

    extra=[]; extra_ok=True; extra_available=0
    for fid,lang,src,expected in TS_PY_REFERENCE_FIXTURES:
        ref=validate_source(src,lang,fid)
        if ref.available: extra_available += 1
        ok=bool(ref.available and ref.accepted==expected)
        extra_ok &= ok
        extra.append({"id":fid,"language":lang,"expected_accept":expected,"reference":ref.to_dict(),"differential_ok":ok})

    proved = semantic_ok and oracle["proved"] and swift_ok and adapter_ok and swift_available==len(SWIFT_REFERENCE_FIXTURES) and extra_ok and extra_available==len(TS_PY_REFERENCE_FIXTURES)
    return {
        "schema":"EFFECT_CAPABILITY_VALIDATION_R1",
        "semantic_contract":{
            "call_graph_fixed_point_propagation":True,
            "async_requires_await_and_propagates":True,
            "typed_throw_propagates_or_is_handled":True,
            "io_and_nondeterministic_propagate":True,
            "unsafe_is_explicit_capability":True,
            "capabilities_do_not_silently_propagate":True,
            "cross_domain_transfer_is_explicit":True,
            "cross_domain_capability_transfer_is_explicit":True,
            "domains":["cpu","gpu","quantum"],
            "flow_sensitive_handlers":False,
            "effect_polymorphism":False,
            "typed_error_subtyping":False,
            "standards_complete_language_effect_semantics":False,
        },
        "event_fixture_count":len(EVENT_FIXTURES),
        "semantic_ok":semantic_ok,
        "independent_oracle":oracle,
        "swift_reference_adapter_rows":swift_rows,
        "swift_reference_available":swift_available,
        "swift_reference_ok":swift_ok,
        "swift_adapter_ok":adapter_ok,
        "additional_await_reference_rows":extra,
        "additional_reference_ok":extra_ok and extra_available==len(TS_PY_REFERENCE_FIXTURES),
        "proved":proved,
        "rows":rows,
        "authority_effect":"NONE",
    }
