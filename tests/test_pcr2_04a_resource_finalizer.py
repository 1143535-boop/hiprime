from compiler_lab.pcr2_04a_validation import run
from compiler_lab.resource_finalizer import ResourceError, ResourceScope, ResourceState

def test_pcr204a_proof():
    r=run()
    assert r['proved']
    assert r['bounded_trace_cases']==120
    assert r['bounded_trace_mismatches']==0

def test_reverse_order_and_move_obligation():
    s=ResourceScope(); a=s.acquire('a'); b=s.acquire('b'); s.exit('return')
    assert s.log.events[-2:]==['finalize:b','finalize:a']
    p=ResourceScope(); r=p.acquire('x'); moved=p.transfer_out(r); p.exit('normal')
    assert r.state is ResourceState.MOVED
    c=ResourceScope(log=p.log); c.adopt(moved); c.exit('normal')
    assert p.log.events.count('finalize:x')==1

def test_use_after_finalize_rejected():
    s=ResourceScope(); r=s.acquire('x'); s.exit('normal')
    try:
        r.use()
        assert False
    except ResourceError as e:
        assert str(e)=='RESOURCE_FINALIZED'
