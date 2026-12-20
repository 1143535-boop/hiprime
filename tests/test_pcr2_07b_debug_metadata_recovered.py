"""Finite PCR2-07B debugging metadata/CLI regression checks."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from compiler_lab.own_debug_map import DEBUG_MAP_SCHEMA, build_own_debug_map
from compiler_lab.own_language_program import compile_own_program

SOURCES = {
    'lib.prime': 'module lib\nexport fn inc(x:Int)->Int{return x+1}\n',
    'app.prime': 'module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n',
}


def test_exact_function_and_c_definition_positions():
    result = build_own_debug_map(SOURCES, 'app.main')
    assert result['schema'] == DEBUG_MAP_SCHEMA
    assert result['accepted'] and result['complete']
    assert [f['canonical'] for f in result['functions']] == ['app.main', 'lib.inc']
    csrc = compile_own_program(SOURCES, 'app.main').artifact.source
    assert hashlib.sha256(csrc.encode('utf-8')).hexdigest() == result['generated_c_sha256']
    lines = csrc.splitlines()
    assert result['functions'][0]['source_declaration_span'] == {'line': 3, 'column': 8, 'end_line': 3, 'end_column': 15}
    for fn in result['functions']:
        assert fn['source_sha256'] == hashlib.sha256(SOURCES[fn['source']].encode('utf-8')).hexdigest()
        assert fn['c_symbol']+'(' in lines[fn['c_definition_line']-1]
        assert lines[fn['c_definition_line']-1].endswith(' {')
        for block in fn['cfg_blocks']:
            assert lines[block['c_line']-1] == block['c_label']+': ;'


def test_branch_cfg_labels_have_exact_generated_c_lines():
    source = {'app.prime': 'module app\nexport fn main(x:Int)->Int { if x > 0 {return 1} else {return 2} }\n'}
    report=build_own_debug_map(source,'app.main')
    assert report['accepted'] and report['complete']
    assert len(report['functions']) == 1
    assert len(report['functions'][0]['cfg_blocks']) >= 3


def test_invalid_source_reports_stable_json_diagnostic_not_bogus_map():
    result=build_own_debug_map({'app.prime': 'module app\n@'},'app.main')
    assert result['accepted'] is False
    assert result['complete'] is False and result['functions'] == []
    assert result['generated_c_sha256'] is None
    assert result['diagnostics'][0]['code'] == 'LEX_ERROR'
    assert result['diagnostics'][0]['span']['line'] == 2


def test_cli_debug_map_c_emission_does_not_create_executable(tmp_path: Path):
    filenames=[]
    for name,source in SOURCES.items():
        f=tmp_path/name;f.write_text(source,encoding='utf-8'); filenames.append(str(f))
    m=tmp_path/'map.json';c=tmp_path/'program.c'
    proc=subprocess.run([sys.executable,'-m','compiler_lab.cli','own-debug-map',*filenames,'--entry','app.main','--emit-c',str(c),'--out',str(m)],text=True,capture_output=True,timeout=20)
    assert proc.returncode==0,proc.stderr
    obj=json.loads(proc.stdout)
    assert obj==json.loads(m.read_text(encoding='utf-8'))
    assert obj['accepted'] and obj['complete']
    assert obj['generated_c_path']==str(c)
    assert hashlib.sha256(c.read_bytes()).hexdigest()==obj['generated_c_sha256']
    assert not list(tmp_path.glob('*.o')) and not list(tmp_path.glob('*.exe'))


def test_emitted_c_compiles_with_existing_native_backend(tmp_path: Path):
    cc=shutil.which('cc')
    if cc is None:pytest.skip('No C compiler installed')
    output=tmp_path/'compiled.c';output.write_text(compile_own_program(SOURCES,'app.main').artifact.source,encoding='utf-8')
    exe=tmp_path/'app.bin'
    build=subprocess.run([cc,'-std=c11',str(output),'-o',str(exe)],capture_output=True,text=True,timeout=20)
    assert build.returncode==0,build.stderr
    result=subprocess.run([str(exe)],capture_output=True,text=True,timeout=10)
    assert result.returncode==0
    assert 'RESULT:I:12' in result.stdout
