import pytest
from compiler_lab.own_language_program import compile_own_program, available_program_compilers, run_program_case, eval_ast_program, eval_semantic_program, eval_cfg_program

CASES=[('''module app
import math
export fn main(x:Int)->Int {
 mut v:Vec<Int> = Vec(x,2,3)
 if x > 0 { s:Slice<Int> = v.slice(0,1); y:Int = s[0] }
 v.push(math.twice(x))
 return v.sum()+v.count()
}''',lambda x:3*x+9),('''module app
import math
fn a(x:Int)->Int with async { return math.twice(x) }
fn b(x:Int)->Int with async { return x+3 }
export fn main(x:Int)->Int { t1:=spawn a(x); t2:=spawn b(x); y:=await t1; z:=await t2; return y+z }
''',lambda x:3*x+3),('''module app
import math
type E { bad }
fn f(x:Int)->Int with throw E { if x<0 { throw E.bad() } return math.twice(x) }
export fn main(x:Int)->Int { r:=attempt f(x); match r { ok(v)=>{return v+1} err(e)=>{return -1} } }
''',lambda x:2*x+1 if x>=0 else -1)]
@pytest.mark.parametrize('source,oracle',CASES)
def test_application(source,oracle):
 r=compile_own_program({'app.lang':source,'math.lang':'module math\nexport fn twice<T: Number>(x:T)->T { return x+x }'},'app.main')
 assert r.accepted,(r.diagnostics,r.unsupported)
 compilers=available_program_compilers(limit=2)
 assert compilers
 for x in (-5,0,7):
  for ev in (eval_ast_program,eval_semantic_program,eval_cfg_program):
   assert ev(r,{'x':x})==oracle(x)
  for c in compilers:
   result=run_program_case(r,{'x':x},c)
   assert result['ok'] and result['executable']==oracle(x),result
