from compiler_lab import self_audit, language_semantics


def test_fresh_core_failure_blocks_contract(monkeypatch):
    monkeypatch.setattr(self_audit, 'verify_analyzer_core', lambda: False)
    result = language_semantics.validate_language_semantic_contract()
    assert not result['proved']
    assert 'e_analyzer_core' in result['dependency_blockers']


def test_missing_reference_evidence_blocks_core():
    nodes, available = self_audit._core_nodes(None, *([{'proved': True}] * 6))
    reasoner, _ = self_audit._load_reasoner()
    assert available == 0
    assert reasoner(nodes).status('r_compiler_grade_language_understanding') != 'PROVED'
