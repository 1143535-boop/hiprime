from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import product
from typing import Any

from .ownership import check_ownership_events
from .ownership_adapter import check_source_ownership
from .reference import validate_source, reference_session


@dataclass(frozen=True)
class OwnershipFixture:
    id: str
    events: tuple[dict[str, Any], ...]
    expect_accept: bool
    expect_code: str | None = None


EVENT_FIXTURES = [
    OwnershipFixture("read_ok",({"op":"declare","name":"x"},{"op":"read","name":"x"}),True),
    OwnershipFixture("take_last_use_ok",({"op":"declare","name":"x"},{"op":"take","name":"x"}),True),
    OwnershipFixture("use_after_take",({"op":"declare","name":"x"},{"op":"take","name":"x"},{"op":"read","name":"x"}),False,"USE_AFTER_MOVE"),
    OwnershipFixture("double_take",({"op":"declare","name":"x"},{"op":"take","name":"x"},{"op":"take","name":"x"}),False,"USE_AFTER_MOVE"),
    OwnershipFixture("many_read_borrows",({"op":"declare","name":"x"},{"op":"borrow_read","name":"x","borrow":"r1"},{"op":"borrow_read","name":"x","borrow":"r2"},{"op":"end_borrow","borrow":"r2"},{"op":"end_borrow","borrow":"r1"}),True),
    OwnershipFixture("mut_conflicts_read",({"op":"declare","name":"x","mutable":True},{"op":"borrow_read","name":"x","borrow":"r"},{"op":"borrow_mut","name":"x","borrow":"m"}),False,"MUT_BORROW_CONFLICT"),
    OwnershipFixture("read_conflicts_mut",({"op":"declare","name":"x","mutable":True},{"op":"borrow_mut","name":"x","borrow":"m"},{"op":"read","name":"x"}),False,"READ_DURING_MUT_BORROW"),
    OwnershipFixture("take_conflicts_borrow",({"op":"declare","name":"x"},{"op":"borrow_read","name":"x","borrow":"r"},{"op":"take","name":"x"}),False,"TAKE_WHILE_BORROWED"),
    OwnershipFixture("mutate_immutable",({"op":"declare","name":"x"},{"op":"mutate","name":"x"}),False,"MUTATE_IMMUTABLE"),
    OwnershipFixture("mutate_via_exclusive",({"op":"declare","name":"x","mutable":True},{"op":"borrow_mut","name":"x","borrow":"m"},{"op":"mutate","name":"x","via":"m"},{"op":"end_borrow","borrow":"m"}),True),
    OwnershipFixture("reinit_after_move",({"op":"declare","name":"x","mutable":True},{"op":"take","name":"x"},{"op":"reinit","name":"x"},{"op":"read","name":"x"}),True),
    OwnershipFixture("borrow_escape_rejected",({"op":"declare","name":"x"},{"op":"borrow_read","name":"x","borrow":"r"},{"op":"escape_borrow","borrow":"r"}),False,"BORROW_ESCAPES_OWNER"),
]


# Independent tiny transition oracle for the single-symbol core. It intentionally
# does not share the engine implementation and is used for bounded differential checking.
def _oracle(seq: tuple[str, ...], mutable: bool) -> tuple[bool, str | None]:
    state="A"; shared=0; mut=False
    for op in seq:
        if op=="read":
            if state!="A": return False,"USE_AFTER_MOVE"
            if mut: return False,"READ_DURING_MUT_BORROW"
        elif op=="take":
            if state!="A": return False,"USE_AFTER_MOVE"
            if mut or shared: return False,"TAKE_WHILE_BORROWED"
            state="M"
        elif op=="borrow_read":
            if state!="A": return False,"USE_AFTER_MOVE"
            if mut: return False,"READ_DURING_MUT_BORROW"
            shared += 1
        elif op=="end_read":
            if shared<=0: return False,"BORROW_NOT_ACTIVE"
            shared -= 1
        elif op=="borrow_mut":
            if state!="A": return False,"USE_AFTER_MOVE"
            if not mutable: return False,"MUTATE_IMMUTABLE"
            if mut or shared: return False,"MUT_BORROW_CONFLICT"
            mut=True
        elif op=="end_mut":
            if not mut: return False,"BORROW_NOT_ACTIVE"
            mut=False
        elif op=="mutate":
            if state!="A": return False,"USE_AFTER_MOVE"
            if not mutable: return False,"MUTATE_IMMUTABLE"
            if mut or shared: return False,"MUTATE_WHILE_BORROWED"
        elif op=="reinit":
            if not mutable: return False,"REINIT_IMMUTABLE"
            if mut or shared: return False,"REINIT_WHILE_BORROWED"
            state="A"
    return True,None


def _engine_for_oracle(seq: tuple[str, ...], mutable: bool):
    ev=[{"op":"declare","name":"x","mutable":mutable}]
    read_ids=[]; mut_active=False; ri=0
    for op in seq:
        if op=="borrow_read":
            bid=f"r{ri}"; ri+=1; read_ids.append(bid); ev.append({"op":"borrow_read","name":"x","borrow":bid})
        elif op=="end_read":
            bid=read_ids.pop() if read_ids else "missing-read"; ev.append({"op":"end_borrow","borrow":bid})
        elif op=="borrow_mut":
            mut_active=True; ev.append({"op":"borrow_mut","name":"x","borrow":"m"})
        elif op=="end_mut":
            ev.append({"op":"end_borrow","borrow":"m"}); mut_active=False
        else:
            ev.append({"op":op,"name":"x"})
    return check_ownership_events(ev,"oracle")


def _bounded_oracle_validation() -> dict[str, Any]:
    alphabet=("read","take","borrow_read","end_read","borrow_mut","end_mut","mutate","reinit")
    rows=0; mismatches=[]
    for mutable in (False,True):
        for n in range(0,5):
            for seq in product(alphabet, repeat=n):
                rows += 1
                ok,code=_oracle(seq,mutable)
                rep=_engine_for_oracle(seq,mutable)
                eng_code=rep.diagnostics[0].code if rep.diagnostics else None
                if rep.accepted != ok or (not ok and eng_code != code):
                    mismatches.append({"mutable":mutable,"seq":seq,"oracle":[ok,code],"engine":[rep.accepted,eng_code]})
                    if len(mismatches)>=20:
                        return {"checked":rows,"mismatches":mismatches,"proved":False}
    return {"checked":rows,"mismatches":mismatches,"proved":not mismatches}


# Comparable local Swift checks: these establish that the adapter's read/mut permission
# surface agrees with swiftc. R1 does NOT claim local swiftc proves canonical `take`.
SWIFT_REFERENCE_FIXTURES=[
    ("swift_var_mut_ok", "func test(){ var x = 1; x = 2 }\n", True),
    ("swift_let_mut_bad", "func test(){ let x = 1; x = 2 }\n", False),
    ("swift_inout_var_ok", "func bump(_ x: inout Int){ x += 1 }\nfunc test(){ var x=1; bump(&x) }\n", True),
    ("swift_inout_let_bad", "func bump(_ x: inout Int){ x += 1 }\nfunc test(){ let x=1; bump(&x) }\n", False),
]


@reference_session()
def run_ownership_validation() -> dict[str, Any]:
    fixture_rows=[]; semantic_ok=True
    for f in EVENT_FIXTURES:
        rep=check_ownership_events(f.events,f.id)
        codes=[d.code for d in rep.diagnostics]
        ok=(rep.accepted==f.expect_accept) and (f.expect_code is None or f.expect_code in codes)
        semantic_ok &= ok
        fixture_rows.append({"fixture":asdict(f),"semantic_ok":ok,"report":rep.to_dict()})

    oracle=_bounded_oracle_validation()

    ref_rows=[]; ref_ok=True; available=0
    for fid,src,expected in SWIFT_REFERENCE_FIXTURES:
        ref=validate_source(src,"swift",fid)
        if ref.available:
            available += 1
            ok=(ref.accepted==expected)
        else:
            ok=False
        ref_ok &= ok
        ref_rows.append({"id":fid,"expected_accept":expected,"reference":ref.to_dict(),"differential_ok":ok})

    # Adapter smoke checks are deterministic but deliberately not used to assert full
    # Swift ownership equivalence. They ensure surface ownership modes lower to events.
    adapter_src='''
func inspect(_ x: borrowing Int) {}
func bump(_ x: inout Int) { x += 1 }
func sink(_ x: consuming Int) {}
func test() {
  var a = 1
  inspect(a)
  bump(&a)
  sink(consume a)
}
'''
    adapter_rep=check_source_ownership(adapter_src,"swift","swift_adapter_smoke")
    adapter_has_modes=any(s.event.get("op")=="borrow_read" for s in adapter_rep.steps) and any(s.event.get("op")=="borrow_mut" for s in adapter_rep.steps) and any(s.event.get("op")=="take" for s in adapter_rep.steps)

    proved=semantic_ok and oracle.get("proved",False) and ref_ok and available==len(SWIFT_REFERENCE_FIXTURES) and adapter_has_modes
    return {
        "schema":"OWNERSHIP_CORE_VALIDATION_R1",
        "semantic_contract":{
            "read_does_not_consume":True,
            "take_invalidates_until_reinit":True,
            "shared_read_borrows_coexist":True,
            "mutable_borrow_is_exclusive":True,
            "take_while_borrowed_rejected":True,
            "mutation_permission_checked":True,
            "reinit_restores_moved_mutable_binding":True,
            "non_escapable_borrow_escape_rejected":True,
            "flow_sensitive_branches":False,
            "field_partial_moves":False,
            "closure_capture_lifetimes":False,
            "standards_complete_swift_rust_cpp_ownership":False,
        },
        "event_fixture_count":len(EVENT_FIXTURES),
        "semantic_ok":semantic_ok,
        "bounded_independent_oracle":oracle,
        "swift_comparable_reference_fixtures":ref_rows,
        "swift_reference_available":available,
        "swift_comparable_reference_ok":ref_ok and available==len(SWIFT_REFERENCE_FIXTURES),
        "swift_adapter_smoke":{"accepted":adapter_rep.accepted,"has_read_mut_take_modes":adapter_has_modes,"report":adapter_rep.to_dict()},
        "external_take_equivalence_claimed":False,
        "external_take_note":"Canonical take semantics are proved against an independent bounded transition oracle; local swiftc is used only for comparable mutability/inout permission fixtures, not as proof of take/use-after-consume equivalence.",
        "proved":proved,
        "rows":fixture_rows,
        "authority_effect":"NONE",
    }
