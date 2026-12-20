import json
from pathlib import Path
import shutil
import subprocess
import sys
import pytest
from compiler_lab.canon import structural_checks, write_manifest

ROOT = Path(__file__).resolve().parents[1]

@pytest.mark.parametrize('flags', [[], ['-O'], ['-OO']])
def test_vendor_benchmarks_reject_mismatch(flags):
    code = '''from compiler_lab import vendor_benchmarks as v
v.c220.pairwise_dominated = lambda hs: {'wrong'}
v.c220.grid_dominated = lambda hs: set()
class Fake:
    e=1
    def __init__(self, seed=None): self.state=0
    def clone(self): return Fake()
    def update_full(self, eid, val): self.state=1
    def update_incremental(self, eid, val): self.state=2; return 1
v.c217.IncrementalDAG=Fake
for fn in (v.perf_suite, v.benchmark_dominance):
    try: fn()
    except AssertionError: continue
    raise RuntimeError('false benchmark accepted')
'''
    subprocess.run([sys.executable,*flags,'-c',code],cwd=ROOT,check=True)

def test_new_duplicate_revision_rejected(tmp_path):
    shutil.copytree(ROOT,tmp_path/'lab',ignore=shutil.ignore_patterns('__pycache__','.pytest_cache'))
    root=tmp_path/'lab'
    log=root/'CANON/REVISION_LOG.jsonl'
    with log.open('a') as f: f.write(log.read_text().splitlines()[-1]+'\n')
    write_manifest(root)
    assert not structural_checks(root)['revision_log_monotonic']
