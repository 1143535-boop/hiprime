import subprocess
from compiler_lab import reference, probes


def test_timeout_is_unknown(monkeypatch):
    monkeypatch.setattr(reference.shutil, 'which', lambda _: '/fake/python')
    monkeypatch.setattr(reference, '_version', lambda _: 'v1')
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 30, output=b'partial', stderr=b'error')
    monkeypatch.setattr(reference.subprocess, 'run', timeout)
    result = reference.validate_source('x=1', 'python')
    assert result.available and result.accepted is None
    assert result.stdout == 'partial' and 'timed out' in result.stderr
    facts = probes.infer_facts({'languages': {'python': [{'probe': {'id': k}, 'reference': result.to_dict()} for k in ('immutable_reassign', 'type_mismatch')]}})['python']
    assert facts['immutability_enforced_by_compiler'] is None
    assert facts['annotation_or_static_type_mismatch_rejected'] is None


def test_session_only_caches_versions(monkeypatch):
    calls = []
    monkeypatch.setattr(reference.shutil, 'which', lambda _: '/fake/python')
    monkeypatch.setattr(reference, '_version', lambda exe: calls.append('version') or 'v1')
    monkeypatch.setattr(reference.subprocess, 'run', lambda *a, **k: calls.append('compile') or subprocess.CompletedProcess(a[0], 0, '', ''))
    for _ in range(2):
        with reference.reference_session():
            with reference.reference_session():
                assert reference.validate_source('x=1', 'python').accepted
            assert reference.validate_source('x=2', 'python').accepted
    assert calls.count('compile') == 4 and calls.count('version') == 2


def test_signal_and_execution_failure_are_unknown(monkeypatch):
    monkeypatch.setattr(reference.shutil, 'which', lambda _: '/fake/python')
    monkeypatch.setattr(reference, '_version', lambda _: 'v1')
    for code, expected in ((-9, None), (-11, None), (1, False), (0, True)):
        monkeypatch.setattr(reference.subprocess, 'run', lambda *a, **k: subprocess.CompletedProcess(a[0], code, '', 'diagnostic'))
        result = reference.validate_source('x=1', 'python')
        assert result.accepted is expected
        if code < 0:
            assert 'terminated by signal' in result.stderr
    def fail(*args, **kwargs):
        raise PermissionError('execution denied')
    monkeypatch.setattr(reference.subprocess, 'run', fail)
    result = reference.validate_source('x=1', 'python')
    assert result.available and result.accepted is None
    assert 'execution failed' in result.stderr


def test_internal_failure_diagnostics(monkeypatch):
    monkeypatch.setattr(reference.shutil, 'which', lambda _: '/fake/compiler')
    monkeypatch.setattr(reference, '_version', lambda _: 'v1')
    cases = [('cpp', 'clang++: error: clang frontend command failed with exit code 1'),
             ('swift', 'error: compile command failed due to signal 11'),
             ('go', 'internal compiler error: unexpected state'),
             ('kotlin', 'exception: org.jetbrains.kotlin.backend.common.BackendException'),
             ('typescript', 'Error: Debug Failure. unexpected state'),
             ('python', 'Fatal Python error: init failed')]
    for lang, diagnostic in cases:
        for code, text, expected in [(1, diagnostic, None), (1, 'source:1: error: '+diagnostic, False), (0, diagnostic, True)]:
            monkeypatch.setattr(reference.subprocess, 'run', lambda *a, **k: subprocess.CompletedProcess(a[0], code, '', text))
            result = reference.validate_source('invalid', lang)
            assert result.accepted is expected
            if expected is None:
                assert 'internal failure detected' in result.stderr
