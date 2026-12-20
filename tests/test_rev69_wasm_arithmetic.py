import pytest
from compiler_lab.wasm_backend import build_own_program_wasm, run_wasm_cases

@pytest.mark.parametrize('opt', ['0','2'])
def test_exact_arguments(tmp_path, opt):
    wasm = tmp_path / 'app.wasm'
    assert build_own_program_wasm({'app.lang':'module app\nexport fn main(x:Int)->Int { return x }'}, 'app.main', wasm, optimization=opt)['ok']
    values = [-(1<<63), (1<<63)-1, (1<<53)+1, -(1<<53)-1, 0]
    assert run_wasm_cases(wasm, [[x] for x in values])['results'] == values
    assert run_wasm_cases(wasm, [[1<<63]])['error'] == 'invalid_int64_argument'

@pytest.mark.parametrize('op,a,b', [('+',(1<<63)-1,1),('-',-(1<<63),1),('*',-(1<<63),-1)])
@pytest.mark.parametrize('opt', ['0','2'])
def test_overflow(tmp_path, op, a, b, opt):
    wasm = tmp_path / 'app.wasm'
    src = {'app.lang':f'module app\nexport fn main(x:Int,y:Int)->Int {{ return x {op} y }}'}
    result = build_own_program_wasm(src, 'app.main', wasm, optimization=opt)
    assert result['ok'], result
    good = run_wasm_cases(wasm, [[6,2]])
    assert good['results'] == [{'+':8,'-':4,'*':12}[op]]
    bad = run_wasm_cases(wasm, [[a,b]])
    assert not bad['ok'] and 'unreachable' in bad['stderr'], bad
