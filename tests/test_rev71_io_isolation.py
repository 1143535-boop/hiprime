from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from compiler_lab import own_language_program as p
from compiler_lab.pcr2_04c_validation import _read_source, _payload

EVALUATORS = [p.eval_ast_program, p.eval_semantic_program, p.eval_cfg_program]

@pytest.mark.parametrize('evaluate', EVALUATORS)
def test_parallel_file_state(evaluate, monkeypatch):
    report = p.compile_own_program({'app': _read_source('same.txt')}, 'app.main')
    barrier = Barrier(2, timeout=5)
    original = p._virtual_file_open
    def synchronized_open(*args):
        barrier.wait()
        return original(*args)
    monkeypatch.setattr(p, '_virtual_file_open', synchronized_open)
    states = [{'files': {'same.txt': bytes([n])}} for n in (65, 66)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(evaluate, report, {}, state) for state in states]
        assert [_payload(f.result(timeout=10)) for f in futures] == [65, 66]
    assert [s['finalizations'] for s in states] == [1, 1]

@pytest.mark.parametrize('evaluate', EVALUATORS)
def test_nested_state_restored(evaluate, monkeypatch):
    report = p.compile_own_program({'app': _read_source('same.txt')}, 'app.main')
    original = p._virtual_file_open
    outer = {'files': {'same.txt': b'A'}}
    inner = {'files': {'same.txt': b'B'}}
    def nested_open(*args):
        monkeypatch.setattr(p, '_virtual_file_open', original)
        assert _payload(evaluate(report, {}, inner)) == 66
        assert p._io_state() is outer
        return original(*args)
    monkeypatch.setattr(p, '_virtual_file_open', nested_open)
    assert _payload(evaluate(report, {}, outer)) == 65
    assert outer['finalizations'] == inner['finalizations'] == 1
    assert p._EVAL_IO_STATE.get() is None

@pytest.mark.parametrize('evaluate', EVALUATORS)
def test_exception_restores_context(evaluate, monkeypatch):
    report = p.compile_own_program({'app': _read_source('same.txt')}, 'app.main')
    def fail(*args):
        raise RuntimeError('injected failure')
    monkeypatch.setattr(p, '_virtual_file_open', fail)
    with pytest.raises(RuntimeError, match='injected failure'):
        evaluate(report, {}, {'files': {}})
    assert p._EVAL_IO_STATE.get() is None
