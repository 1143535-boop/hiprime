from pathlib import Path
import shutil
import tempfile
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from compiler_lab.canon import structural_checks, write_manifest
from compiler_lab.canon_audit import audit


def test_canon_is_self_contained_and_proved():
    c=structural_checks(ROOT)
    assert c['manifest_integrity'] is True
    r=audit(ROOT)
    assert r['results']['r_state_reconstructable']['status']=='PROVED'
    assert r['results']['r_cross_chat_continuity']['status']=='PROVED'
    assert r['results']['r_canonical_save']['status']=='PROVED'


def test_manifest_detects_tamper():
    with tempfile.TemporaryDirectory() as td:
        dst=Path(td)/'lab'
        shutil.copytree(ROOT,dst)
        p=dst/'CANON'/'CURRENT_STATE.json'
        p.write_text(p.read_text(encoding='utf-8')+'\n',encoding='utf-8')
        c=structural_checks(dst)
        assert c['manifest_integrity'] is False
        r=audit(dst)
        assert r['results']['r_transfer_integrity']['status']=='BLOCKED'


def test_chat_dependency_blocks_continuity_even_after_rehash():
    import json
    with tempfile.TemporaryDirectory() as td:
        dst=Path(td)/'lab'
        shutil.copytree(ROOT,dst)
        p=dst/'CANON'/'CURRENT_STATE.json'
        x=json.loads(p.read_text(encoding='utf-8'))
        x['continuity_policy']['chat_history_required']=True
        p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        write_manifest(dst)
        r=audit(dst)
        assert r['results']['r_cross_chat_continuity']['status']=='BLOCKED'
