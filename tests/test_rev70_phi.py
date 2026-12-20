import subprocess
import shutil
import pytest
from compiler_lab.cfg_ssa import CFGFunction, SSAValue, Instruction, BasicBlock, Terminator, eval_cfg, verify_cfg_ssa
from compiler_lab.backend import lower_cfg_to_c, compile_c_artifact, run_compiled
from compiler_lab.own_language_program import ProgramReport, eval_cfg_program, _emit_c_function
from compiler_lab.optimizer import dynamic_scalar_cost

def swap_cfg():
    blocks = [BasicBlock('entry', [Instruction('const','v0',literal=1),Instruction('const','v1',literal=2),Instruction('const','v2',literal=True),Instruction('const','v3',literal=False)],Terminator('jump',target='loop')),
              BasicBlock('loop',[Instruction('phi','v4',phi_inputs={'entry':'v0','body':'v5'}),Instruction('phi','v5',phi_inputs={'entry':'v1','body':'v4'}),Instruction('phi','v6',phi_inputs={'entry':'v2','body':'v3'})],Terminator('branch',cond='v6',true='body',false='exit')),
              BasicBlock('body',[],Terminator('jump',target='loop')),
              BasicBlock('exit',[Instruction('sub','v7',['v4','v5'])],Terminator('return',value='v7'))]
    values={i.result:SSAValue(i.result,None,'Bool' if i.result in {'v2','v3','v6'} else 'Int',def_block=b.id,def_index=j,kind='phi' if i.op=='phi' else 'instruction') for b in blocks for j,i in enumerate(b.instructions)}
    for b in blocks:
        for i in b.instructions:
            i.annotations={"type":values[i.result].type,"ownership":"value","effects":[]}
    return CFGFunction('swap',[],'Int',(),'entry',blocks,values)

def test_interpreters():
    f=swap_cfg()
    assert eval_cfg(f,{})==1
    assert eval_cfg_program(ProgramReport('swap',cfg_functions={'swap':f}),{})==1
    assert dynamic_scalar_cost({'swap':f},'swap',{})==(1,3)

def test_native(tmp_path):
    cc=shutil.which('cc')
    if not cc: pytest.skip('C compiler unavailable')
    f=swap_cfg(); r=lower_cfg_to_c(f)
    assert r.accepted, r.diagnostics
    result=run_compiled(compile_c_artifact(r.artifact,cc,tmp_path),r.artifact,{})
    assert result['ok'] and result['result']==1, result
    src=tmp_path/'own.c'; exe=tmp_path/'own'
    src.write_text('#include <stdint.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <limits.h>\n'+'\n'.join(_emit_c_function('swap',f,{'swap':'swap'}))+'\nint main(void){return swap()!=1;}\n')
    subprocess.run([cc,'-std=c11',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
