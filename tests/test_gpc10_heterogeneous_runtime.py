from compiler_lab.gpc10_validation import run_gpc10_validation
from compiler_lab.heterogeneous_runtime import DomainRequest, Transfer, HeterogeneousRuntime, GpuReferenceAdapter, QuantumReferenceAdapter


def test_gpc10_proved():
    r=run_gpc10_validation()
    assert r["proved"] is True
    assert r["status"] == "PROVED"
    assert r["gpu_case_count"] == 12
    assert r["quantum_case_count"] == 8
    assert r["mismatches"] == []


def test_explicit_capability_transfer_is_required():
    rt=HeterogeneousRuntime([GpuReferenceAdapter(),QuantumReferenceAdapter()])
    r=rt.run(DomainRequest("gpu","int.add",(Transfer("a","read",1),Transfer("b","read",2)),frozenset({"gpu-access"}),frozenset()))
    assert not r.ok
    assert any(d["code"]=="CAPABILITY_NOT_TRANSFERRED" for d in r.diagnostics)


def test_quantum_handle_is_linear_and_measure_consumes():
    q=QuantumReferenceAdapter(); rt=HeterogeneousRuntime([GpuReferenceAdapter(),q]); h=q.allocate(0)
    assert not q.clone(h).ok
    r=rt.run(DomainRequest("quantum","qubit.measure",(Transfer("q","take",h),),frozenset({"quantum-access"}),frozenset({"quantum-access"}),frozenset({"nondeterministic"})))
    assert r.ok and r.value == 0
    assert not q.is_live(h)
