from pathlib import Path
import sys
import json
import subprocess
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from compiler_lab.r3_06_validation import run
from compiler_lab.symbolic_pauli import Pauli


def test_exact_research_replay():
    report=run()
    assert report['proved'],report


def test_cli_and_invalid_json(tmp_path):
    def call(p):
        return subprocess.run([sys.executable,str(ROOT/'prime.py'),'research-pauli',str(p)],capture_output=True,text=True,timeout=10)
    good=call(ROOT/'examples/r3_quantum/multiply.json')
    assert good.returncode==0 and json.loads(good.stdout)['result']==Pauli(1,1,1).to_dict()
    bad=tmp_path/'bad.json'; bad.write_text('{"op":"bcc594","op":"bcc594"}')
    result=call(bad)
    assert result.returncode==1 and not json.loads(result.stdout)['ok']


def test_large_masks():
    x=Pauli.supports(4096,[4095]); z=Pauli.supports(4096,z=[4095])
    assert Pauli.from_dict(x.to_dict())==x and not x.commutes(z)
    assert x.multiply(x)==Pauli(4096)
