"""Finite PCR2-07A recovery contract, independent of historic REV39."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

from compiler_lab.own_diagnostics import DIAGNOSTICS_SCHEMA, diagnose_own_sources
from compiler_lab.own_language import LexError, lex_own, parse_own_source
from compiler_lab.own_language_program import compile_own_program


def test_lexical_exact_spans_and_legacy_value_error_compatibility():
    with pytest.raises(ValueError, match="unexpected character '@' at 2:1") as err:
        lex_own("module app\n@")
    assert isinstance(err.value, LexError)
    assert (err.value.span.line, err.value.span.column, err.value.span.end_line, err.value.span.end_column) == (2, 1, 2, 2)
    for suffix in ('"unclosed', '"first\nsecond'):
        report = diagnose_own_sources({'a.prime': 'module app\n' + suffix}, 'app.main')
        d = report['diagnostics'][0]
        assert d['code'] == 'LEX_ERROR'
        assert d['span'] == {'line': 2, 'column': 1, 'end_line': 2, 'end_column': 2}
    original = parse_own_source('module app\n@')
    assert original.diagnostics[0].code == 'LEX_ERROR'
    assert original.diagnostics[0].message == "unexpected character '@' at 2:1"


def test_parser_exact_token_span_and_stable_code():
    source = 'module app\nexport fn main()->Int{return 1 + }\n'
    report = diagnose_own_sources({'app.prime': source}, 'app.main')
    assert report['accepted'] is False
    assert report['diagnostics'] == [{
        'code': 'PARSE_ERROR', 'severity': 'error', 'message': "expected expression, got '}'",
        'source': 'app.prime', 'span': {'line': 2, 'column': 34, 'end_line': 2, 'end_column': 35},
        'detail': {'source': 'app.prime'},
    }]
    legacy = compile_own_program({'app.prime': source}, 'app.main')
    assert legacy.diagnostics[0].detail == {'source': 'app.prime'}


def test_import_and_unresolved_identifiers_exact_unique_only():
    missing_import = 'module app\nimport other.lib\nexport fn main()->Int{return 1}\n'
    d = diagnose_own_sources({'app.prime': missing_import}, 'app.main')['diagnostics'][0]
    assert d['code'] == 'UNRESOLVED_IMPORT'
    assert d['span'] == {'line': 2, 'column': 8, 'end_line': 2, 'end_column': 17}
    assert d['source'] == 'app.prime'
    d = diagnose_own_sources({'app.prime': 'module app\nexport fn main()->Int{return absent}\n'}, 'app.main')['diagnostics'][0]
    assert d['code'] == 'UNRESOLVED_NAME'
    assert d['span'] == {'line': 2, 'column': 30, 'end_line': 2, 'end_column': 36}
    assert d['source'] == 'app.prime'
    # Multiple identical tokens have no unambiguous single span.
    two = 'module app\nexport fn main()->Int{mut a:Int = absent; return absent}\n'
    errors = diagnose_own_sources({'app.prime': two}, 'app.main')['diagnostics']
    assert errors and any(x['code'] == 'UNRESOLVED_NAME' and x['span'] is None for x in errors)


def test_semantic_errors_without_anchor_do_not_invent_coordinates():
    mismatched = 'module app\nexport fn main()->Int{return true}\n'
    report = diagnose_own_sources({'app.prime': mismatched}, 'app.main')
    assert report['schema'] == DIAGNOSTICS_SCHEMA
    d = next(x for x in report['diagnostics'] if x['code'] == 'RETURN_TYPE_MISMATCH')
    assert d['span'] is None
    assert d['source'] == 'app.prime'
    good = 'module app\nexport fn main()->Int{return 7}\n'
    accepted = diagnose_own_sources({'app.prime': good}, 'app.main')
    assert accepted['accepted'] is True and accepted['diagnostics'] == []
    assert compile_own_program({'app.prime': good}, 'app.main').accepted


def test_cli_json_only_and_old_program_behavior_unchanged(tmp_path: Path):
    bad = tmp_path / 'bad.prime'
    bad.write_text('module app\n@', encoding='utf-8')
    output = tmp_path / 'diagnostics.json'
    proc = subprocess.run([sys.executable, '-m', 'compiler_lab.cli', 'own-diagnostics', str(bad), '--entry', 'app.main', '--out', str(output)], capture_output=True, text=True, timeout=20)
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(output.read_text(encoding='utf-8'))
    assert payload == json.loads(proc.stdout)
    assert payload['schema'] == DIAGNOSTICS_SCHEMA
    assert payload['diagnostics'][0]['code'] == 'LEX_ERROR'
    assert not list(tmp_path.glob('*.o')) and not list(tmp_path.glob('*.c'))
    assert not list(tmp_path.glob('*.exe'))
    # Legacy report serialization has not gained or lost any fields.
    legacy = compile_own_program({str(bad): bad.read_text(encoding='utf-8')}, 'app.main').to_dict()
    assert legacy['diagnostics'][0] == {'code': 'LEX_ERROR', 'severity': 'error', 'message': "unexpected character '@' at 2:1", 'detail': {'source': str(bad)}}
