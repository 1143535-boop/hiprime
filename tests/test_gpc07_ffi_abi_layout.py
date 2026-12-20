from compiler_lab.gpc07_validation import run_gpc07_validation
from compiler_lab.own_language_program import compile_own_program, build_own_program_executable
import subprocess


def test_gpc07_validation_proved():
    r=run_gpc07_validation()
    assert r["claim_status"]=="PROVED"
    assert r["cases"]==20
    assert r["compiled_executions"]>=40
    assert not r["mismatches"]
    assert all(r["evidence"].values())


def test_extern_c_requires_unsafe_and_emits_exact_abi():
    src={"app.lang":'''module app
extern c fn cadd(a:Int,b:Int)->Int = "ffi_add_i64"
export fn main(x:Int)->Int requires unsafe { return cadd(x,2) }
'''}
    r=compile_own_program(src,"app.main")
    assert r.accepted
    assert r.artifact is not None
    assert "extern int64_t ffi_add_i64(int64_t, int64_t);" in r.artifact.source
    assert r.artifact.abi_manifest["scalar_layout"]["Int"]["bits"]==64


def test_program_builder_can_link_foreign_c(tmp_path):
    foreign=tmp_path/"foreign.c"
    foreign.write_text(
        "#include <stdint.h>\nint64_t ffi_add_i64(int64_t a, int64_t b){ return a+b; }\n",
        encoding="utf-8",
    )
    src={"app.lang": """module app
extern c fn cadd(a:Int,b:Int)->Int = "ffi_add_i64"
export fn main(x:Int)->Int requires unsafe { return cadd(x,7) }
"""}
    exe=tmp_path/"app.out"
    r=build_own_program_executable(src,"app.main",exe,link_inputs=[foreign])
    assert r["ok"], r
    q=subprocess.run([str(exe),"5"],capture_output=True,text=True,timeout=10)
    assert q.returncode==0
    assert "RESULT:I:12" in q.stdout
