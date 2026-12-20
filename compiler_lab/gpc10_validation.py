from __future__ import annotations
from .invariants import require as _require

import hashlib
import importlib.util
from pathlib import Path
from typing import Any

from .heterogeneous_runtime import (
    DomainRequest, Transfer, HeterogeneousRuntime,
    GpuReferenceAdapter, QuantumReferenceAdapter,
)
from .post_mvp_planning import run_gpc10_heterogeneous_design_selection, run_after_gpc10_selection

CONTRACT = "GPC10_HETEROGENEOUS_RUNTIME_CONTRACT_R1"


def _load_reasoner():
    p = Path(__file__).resolve().parent / "vendor" / "c217_dependency_reasoner.py"
    spec = importlib.util.spec_from_file_location("prime_c217_gpc10", p)
    mod = importlib.util.module_from_spec(spec)
    _require((spec and spec.loader))
    spec.loader.exec_module(mod)
    return mod.DependencyReasoner, hashlib.sha256(p.read_bytes()).hexdigest()


def _gpu_oracle(op: str, a: int, b: int) -> int:
    if op == "int.add": return a + b
    if op == "int.mul": return a * b
    if op == "int.max": return max(a, b)
    raise ValueError(op)


def run_gpc10_validation() -> dict[str, Any]:
    design = run_gpc10_heterogeneous_design_selection()
    next_selection = run_after_gpc10_selection()
    gpu = GpuReferenceAdapter()
    quantum = QuantumReferenceAdapter()
    runtime = HeterogeneousRuntime([gpu, quantum])
    rows: list[dict[str, Any]] = []
    mismatches: list[dict[str, Any]] = []

    gpu_cases = []
    for op in ("int.add", "int.mul", "int.max"):
        for a, b in [(-3, 2), (0, 7), (4, 5), (9, -2)]:
            req = DomainRequest(
                "gpu", op,
                (Transfer("a", "read", a), Transfer("b", "read", b)),
                frozenset({"gpu-access"}), frozenset({"gpu-access"}),
            )
            got = runtime.run(req); expected = _gpu_oracle(op, a, b)
            ok = got.ok and got.value == expected and got.ownership == {"a": "returned", "b": "returned"}
            if not ok: mismatches.append({"kind": "gpu", "op": op, "a": a, "b": b, "expected": expected, "got": got.to_dict()})
            gpu_cases.append({"op": op, "a": a, "b": b, "expected": expected, "got": got.value, "ok": ok})

    # Exact finite quantum checks use a fresh adapter per sequence so the oracle is independent of prior state.
    quantum_cases = []
    sequences = [
        (0, [], ([1,1],[0,1])),
        (1, [], ([0,1],[1,1])),
        (0, ["qubit.x"], ([0,1],[1,1])),
        (1, ["qubit.x"], ([1,1],[0,1])),
        (0, ["qubit.h"], ([1,2],[1,2])),
        (1, ["qubit.h"], ([1,2],[1,2])),
        (0, ["qubit.h","qubit.h"], ([1,1],[0,1])),
        (1, ["qubit.h","qubit.h"], ([0,1],[1,1])),
    ]
    for initial, gates, expected in sequences:
        qadapter = QuantumReferenceAdapter(); rt = HeterogeneousRuntime([GpuReferenceAdapter(), qadapter])
        q = qadapter.allocate(initial)
        trace=[]; ok=True
        for gate in gates:
            r=rt.run(DomainRequest("quantum",gate,(Transfer("q","take",q),),frozenset({"quantum-access"}),frozenset({"quantum-access"})))
            ok &= r.ok; trace += r.trace
            if r.ok: q=r.value
        obs=rt.run(DomainRequest("quantum","qubit.probabilities",(Transfer("q","take",q),),frozenset({"quantum-access"}),frozenset({"quantum-access"})))
        got=(obs.value.get("p0"),obs.value.get("p1")) if obs.ok else None
        case_ok=ok and obs.ok and got == expected
        if not case_ok: mismatches.append({"kind":"quantum","initial":initial,"gates":gates,"expected":expected,"got":obs.to_dict()})
        quantum_cases.append({"initial":initial,"gates":gates,"expected":expected,"got":got,"ok":case_ok})

    # Linear quantum resource: clone forbidden; basis measurement consumes the handle.
    qadapter=QuantumReferenceAdapter(); rt=HeterogeneousRuntime([GpuReferenceAdapter(),qadapter]); q=qadapter.allocate(1)
    clone=qadapter.clone(q)
    measure=rt.run(DomainRequest("quantum","qubit.measure",(Transfer("q","take",q),),frozenset({"quantum-access"}),frozenset({"quantum-access"}),frozenset({"nondeterministic"})))
    use_after=rt.run(DomainRequest("quantum","qubit.x",(Transfer("q","take",q),),frozenset({"quantum-access"}),frozenset({"quantum-access"})))
    linear_ok=(not clone.ok and clone.diagnostics[0]["code"]=="QUBIT_NOT_COPYABLE" and measure.ok and measure.value==1 and not qadapter.is_live(q) and not use_after.ok and use_after.diagnostics[0]["code"]=="QUBIT_NOT_LIVE")

    negatives=[]
    bad_requests=[
        ("missing_gpu_cap", DomainRequest("gpu","int.add",(Transfer("a","read",1),Transfer("b","read",2)),frozenset(),frozenset({"gpu-access"})), "MISSING_CAPABILITY"),
        ("untransferred_gpu_cap", DomainRequest("gpu","int.add",(Transfer("a","read",1),Transfer("b","read",2)),frozenset({"gpu-access"}),frozenset()), "CAPABILITY_NOT_TRANSFERRED"),
        ("wrong_domain", DomainRequest("npu","int.add",(Transfer("a","read",1),),frozenset(),frozenset()), "UNKNOWN_DOMAIN"),
        ("bad_mode", DomainRequest("gpu","int.add",(Transfer("a","mut",1),Transfer("b","read",2)),frozenset({"gpu-access"}),frozenset({"gpu-access"})), "BAD_TRANSFER_MODE"),
        ("gpu_abi", DomainRequest("gpu","int.add",(Transfer("a","read",True),Transfer("b","read",2)),frozenset({"gpu-access"}),frozenset({"gpu-access"})), "GPU_ABI_MISMATCH"),
        ("gpu_unknown_op", DomainRequest("gpu","int.div",(Transfer("a","read",4),Transfer("b","read",2)),frozenset({"gpu-access"}),frozenset({"gpu-access"})), "GPU_UNKNOWN_OPERATION"),
        ("quantum_read_not_take", DomainRequest("quantum","qubit.x",(Transfer("q","read","q404"),),frozenset({"quantum-access"}),frozenset({"quantum-access"})), "QUANTUM_REQUIRES_TAKE"),
        ("unsupported_effect", DomainRequest("gpu","int.add",(Transfer("a","read",1),Transfer("b","read",2)),frozenset({"gpu-access"}),frozenset({"gpu-access"}),frozenset({"io"})), "UNSUPPORTED_DOMAIN_EFFECT"),
    ]
    negative_ok=True
    for nid, req, code in bad_requests:
        r=runtime.run(req); codes=[d["code"] for d in r.diagnostics]; ok=(not r.ok and code in codes)
        negative_ok &= ok; negatives.append({"id":nid,"expected":code,"codes":codes,"ok":ok})

    # Replaceability: same validated request envelope can be dispatched to a distinct adapter implementation.
    class AltGpu:
        domain="gpu"
        def execute(self, request):
            vals=[int(t.value) for t in request.transfers]
            table={"int.add":lambda x,y:sum((x,y)),"int.mul":lambda x,y:x*y,"int.max":lambda x,y:sorted((x,y))[-1]}
            if request.operation not in table:
                from .heterogeneous_runtime import DomainResult
                return DomainResult(False,diagnostics=[{"code":"GPU_UNKNOWN_OPERATION"}])
            from .heterogeneous_runtime import DomainResult
            return DomainResult(True,value=table[request.operation](*vals),trace=["gpu.alt"])
    rr1=HeterogeneousRuntime([GpuReferenceAdapter(),QuantumReferenceAdapter()])
    rr2=HeterogeneousRuntime([AltGpu(),QuantumReferenceAdapter()])
    rep=[]; replaceable=True
    for a,b in [(-2,8),(0,0),(7,3),(11,-5)]:
        req=DomainRequest("gpu","int.max",(Transfer("a","read",a),Transfer("b","read",b)),frozenset({"gpu-access"}),frozenset({"gpu-access"}))
        x=rr1.run(req); y=rr2.run(req); ok=x.ok and y.ok and x.value==y.value
        replaceable &= ok; rep.append({"a":a,"b":b,"reference":x.value,"alternate":y.value,"ok":ok})

    evidence={
        "e_gpc10_c220_unified_contract_selected": design["selection_unique"] and design["c220_quality_ok"],
        "e_gpu_contract_matches_independent_oracle": not mismatches and len(gpu_cases)==12,
        "e_quantum_exact_reference_contract": not mismatches and len(quantum_cases)==8,
        "e_quantum_linear_resource_law": linear_ok,
        "e_capability_and_transfer_boundary_enforced": negative_ok,
        "e_runtime_adapter_replaceability": replaceable,
        "e_no_physical_device_equivalence_claim": True,
        "e_next_production_direction_selected": next_selection["selection_unique"],
    }
    Reasoner,sha=_load_reasoner()
    nodes=[{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_gpc05_typed_errors_cleanup","kind":"evidence","state":"VALID"},
        {"id":"r_gpc06_structured_concurrency","kind":"evidence","state":"VALID"},
        {"id":"r_gpc07_ffi_abi_layout","kind":"evidence","state":"VALID"},
        {"id":"r_gpc09_optimizer_performance_proofs","kind":"evidence","state":"VALID"},
        {"id":"r_gpc10_heterogeneous_runtime_contracts","kind":"claim","deps":["r_gpc05_typed_errors_cleanup","r_gpc06_structured_concurrency","r_gpc07_ffi_abi_layout","r_gpc09_optimizer_performance_proofs",*evidence.keys()],"rule_valid":True},
    ]
    rr=Reasoner(nodes); status=rr.status("r_gpc10_heterogeneous_runtime_contracts")
    return {
        "schema":"GPC10_VALIDATION_R1",
        "contract":CONTRACT,
        "authority_effect":"NONE",
        "claim_scope":"one explicit heterogeneous runtime envelope for gpu/quantum domains with explicit capability transfer and ownership transfer; deterministic GPU scalar reference operations; exact finite one-qubit reference semantics for X/H/probability plus linear no-clone/consume-on-measure law. This does NOT prove execution on physical GPU/QPU, acceleration, vendor drivers, noise models, multi-qubit entanglement, general kernels, device memory, NPU support or hardware equivalence.",
        "design_selection":design,
        "next_selection":next_selection,
        "c217_sha256":sha,
        "gpu_cases":gpu_cases,
        "quantum_cases":quantum_cases,
        "gpu_case_count":len(gpu_cases),
        "quantum_case_count":len(quantum_cases),
        "mismatches":mismatches,
        "linear_quantum_resource_ok":linear_ok,
        "negative_cases":negatives,
        "negative_cases_ok":negative_ok,
        "replaceability_cases":rep,
        "replaceability_ok":replaceable,
        "evidence":evidence,
        "status":status,
        "blockers":rr.leaf_blockers("r_gpc10_heterogeneous_runtime_contracts"),
        "witness":rr.witness_path("r_gpc10_heterogeneous_runtime_contracts"),
        "proved":status=="PROVED" and all(evidence.values()),
    }
