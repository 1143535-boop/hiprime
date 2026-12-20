from compiler_lab.own_language_program import compile_own_program


def test_ambiguous_public_symbols_rejected_before_codegen():
    sources = {'a_b': 'module a_b\nexport fn c()->Int{return 2}',
               'a': 'module a\nexport fn b_c()->Int{return 3}',
               'app': 'module app\nimport a_b\nimport a\nexport fn main()->Int{return a_b.c()*10+a.b_c()}'}
    report = compile_own_program(sources, 'app.main')
    assert not report.accepted and report.artifact is None
    assert any('C_SYMBOL_COLLISION' in d.message and 'own_a_b_c' in d.message for d in report.diagnostics)


def test_private_collision_is_disambiguated():
    from compiler_lab.own_language_program import _function_symbols
    from compiler_lab.wasm_backend import lower_program_to_wasm_llvm
    sources = {'a_b': 'module a_b\nfn c()->Int{return 2}\nexport fn get()->Int{return c()}',
               'a': 'module a\nexport fn b_c()->Int{return 3}',
               'app': 'module app\nimport a_b\nimport a\nexport fn main()->Int{return a_b.get()*10+a.b_c()}'}
    report = compile_own_program(sources, 'app.main')
    assert report.accepted, report.diagnostics
    symbols = _function_symbols(report.artifact.signature_manifest, report.cfg_functions)
    assert symbols['a.b_c'] == 'own_a_b_c'
    assert symbols['a_b.c'] != symbols['a.b_c']
    assert lower_program_to_wasm_llvm(report).artifact is not None
    import shutil
    from compiler_lab.own_language_program import run_program_case
    assert run_program_case(report, {}, shutil.which('cc'))['executable'] == 23


def test_private_collision_incremental_and_wasm(tmp_path):
    import json, subprocess
    from compiler_lab.module_objects import build_local_package_incremental
    from compiler_lab.wasm_backend import build_own_program_wasm, run_wasm_cases
    sources = {'a_b': 'module a_b\nfn c()->Int{return 2}\nexport fn get()->Int{return c()}',
               'a': 'module a\nexport fn b_c()->Int{return 3}',
               'app': 'module app\nimport a_b\nimport a\nexport fn main()->Int{return a_b.get()*10+a.b_c()}'}
    for name, src in sources.items():
        (tmp_path / (name+'.prime')).write_text(src)
    manifest = tmp_path / 'prime-package.json'
    manifest.write_text(json.dumps({'schema':'PRIME_LOCAL_PACKAGE_R1','entry':'app.main','modules':{n:n+'.prime' for n in sources}}))
    exe = tmp_path / 'app.out'
    for _ in range(2):
        result = build_local_package_incremental(manifest, exe)
        assert result['ok'], result
        assert 'RESULT:I:23' in subprocess.check_output([str(exe)], text=True)
    wasm = tmp_path / 'app.wasm'
    assert build_own_program_wasm(sources, 'app.main', wasm)['ok']
    assert run_wasm_cases(wasm, [[]])['results'] == [23]
