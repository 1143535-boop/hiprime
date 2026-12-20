from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from compiler_lab.own_language import parse_own_source, lex_own
from compiler_lab.own_language_design import run_frontend_design_selection
from compiler_lab.own_language_validation import run_own_language_validation
from compiler_lab.cfg_ssa import lower_typed_semantic_function, verify_cfg_ssa, eval_cfg


def test_frontend_c220_selection_is_unique_and_bounded():
    r=run_frontend_design_selection()
    assert r['all_groups_uniquely_selected'] is True
    assert r['c220_quality_ok'] is True
    assert all(x['global_optimum_claim'] is False for x in r['groups'].values())


def test_real_parser_preserves_modes_effects_caps_domain():
    src='''module demo.core\nimport base.math\nexport fn gate(mut x: Int, take token: Int) -> Bool with async, throw GateError requires clock on gpu {\n  return x == token\n}\n'''
    r=parse_own_source(src,'gate.lang')
    assert r.accepted
    f=r.module.functions[0]
    assert [p.mode for p in f.params]==['mut','take']
    assert f.effects==['async','throw:GateError']
    assert f.capabilities==['clock']
    assert f.domain=='gpu'
    assert r.module.name=='demo.core' and r.module.imports==['base.math']


def test_frontend_lowers_to_verified_cfg_subset():
    src='''fn choose(c: Bool, x: Int) -> Int {\n  mut y: Int = x\n  if c { y = y + 2 } else { y = y - 2 }\n  return y\n}\n'''
    r=parse_own_source(src)
    assert r.accepted
    low=lower_typed_semantic_function(r.semantic_functions[0])
    assert low.accepted and verify_cfg_ssa(low.function)['accepted']
    assert eval_cfg(low.function,{'c':True,'x':3})==5
    assert eval_cfg(low.function,{'c':False,'x':3})==1


def test_frontend_rejects_immutable_assignment():
    r=parse_own_source('''fn f() -> Int {\n x: Int = 1\n x = 2\n return x\n}\n''')
    assert not r.accepted
    assert 'MUTATE_IMMUTABLE' in [d.code for d in r.diagnostics]


def test_deferred_semantics_cannot_silently_pass():
    g=parse_own_source('fn id<T>(x: T) -> T { return x }')
    assert g.module is not None and not g.accepted
    assert 'generic_function_lowering' in [x['kind'] for x in g.unsupported]
    b=parse_own_source('''fn f(c: Bool) -> Int {\n if c { x: Int = 1; return x } else { return 2 }\n}\n''')
    assert b.accepted


def test_frontend_validation_proved():
    r=run_own_language_validation()
    assert r['proved'] is True
    assert r['status']=='PROVED'
    assert r['blockers']==[]
    assert r['execution_equivalence']['mismatches']==[]
