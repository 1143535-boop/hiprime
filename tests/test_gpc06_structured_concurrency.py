from compiler_lab.gpc06_validation import run_gpc06_validation
from compiler_lab.own_language_program import compile_own_program


def test_gpc06_validation_proved():
    r=run_gpc06_validation()
    assert r["claim_status"]=="PROVED"
    assert r["cases"]==20
    assert r["compiled_executions"]>=40
    assert not r["mismatches"]
    assert all(r["evidence"].values())


def test_two_native_tasks_compile():
    src={"app.lang":'''module app
fn a(x:Int)->Int with async { return x+1 }
fn b(x:Int)->Int with async { return x*2 }
export fn main(x:Int)->Int { t1:=spawn a(x); t2:=spawn b(x); y:=await t1; z:=await t2; return y+z }
'''}
    r=compile_own_program(src,"app.main")
    assert r.accepted
    assert r.artifact is not None
    assert r.artifact.source.count("thrd_create")>=2
    assert "thrd_join" in r.artifact.source
