from compiler_lab.own_language_program import compile_own_program


def test_nominal_type_symbol_collision_executes():
    sources = {
        'a_b.lang': 'module a_b\nexport record C { x:Int }',
        'a.lang': 'module a\nexport record b_C { x:Int }',
        'app.lang': 'module app\nimport a_b\nimport a\nexport fn main(x:Int)->Int { p := a_b.C(x)\n q := a.b_C(x+1)\n return p.x + q.x }',
    }
    report = compile_own_program(sources, 'app.main')
    assert report.accepted, report.diagnostics
    from compiler_lab.own_language_program import run_program_case
    import shutil
    assert run_program_case(report, {"x": 4}, shutil.which("cc"))["executable"] == 9


def test_task_symbol_collision_executes():
    import shutil
    from compiler_lab.own_language_program import run_program_case
    sources = {
        'a_b': 'module a_b\nexport fn c(x:Int)->Int with async {return x+1}',
        'a': 'module a\nexport fn b_c(x:Int)->Int with async {return x*2}',
        'app': 'module app\nimport a_b\nimport a\nexport fn main(x:Int)->Int {t:=spawn a_b.c(x); u:=spawn a.b_c(x); y:=await t; z:=await u; return y+z}',
    }
    # Public function symbols cannot collide; keep the task targets private
    # and expose scalar wrappers in their respective modules.
    sources['a_b'] = 'module a_b\nfn c(x:Int)->Int with async {return x+1}\nexport fn get(x:Int)->Int {t:=spawn c(x); y:=await t; return y}'
    sources['a'] = 'module a\nfn b_c(x:Int)->Int with async {return x*2}\nexport fn get(x:Int)->Int {t:=spawn b_c(x); y:=await t; return y}'
    sources['app'] = 'module app\nimport a_b\nimport a\nexport fn main(x:Int)->Int {return a_b.get(x)+a.get(x)}'
    report = compile_own_program(sources, 'app.main')
    assert report.accepted, report.diagnostics
    assert run_program_case(report, {'x': 4}, shutil.which('cc'))['executable'] == 13
