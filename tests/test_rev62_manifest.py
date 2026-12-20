import json
from pathlib import Path
import pytest
from compiler_lab.canon import write_manifest, verify_manifest

@pytest.fixture
def packet(tmp_path):
    (tmp_path/'CANON').mkdir()
    (tmp_path/'CANON/CURRENT_STATE.json').write_text('{"canon_revision":62}')
    (tmp_path/'data').write_text('test')
    return tmp_path, write_manifest(tmp_path)

@pytest.mark.parametrize('case', ['schema','revision','duplicate','escape','absolute','symlink','json','type','hash','exclusions','duplicate_key','directory_link'])
def test_invalid_manifest(packet, case):
    root,m=packet
    p=root/'CANON/MANIFEST.json'
    row=next(x for x in m['files'] if x['path']=='data')
    if case=='schema': m['schema']='wrong'
    elif case=='revision': m['canon_revision']=61
    elif case=='duplicate': m['files'].append(dict(row))
    elif case=='escape': row['path']='../data'
    elif case=='absolute': row['path']=str(root/'data')
    elif case=='symlink': (root/'data').unlink(); (root/'data').symlink_to(root/'CANON/CURRENT_STATE.json')
    elif case=='directory_link': (root/'alias').symlink_to(root/'CANON',target_is_directory=True)
    elif case=='type': row['bytes']=True
    elif case=='hash': row['sha256']='bad'
    elif case=='exclusions': m['excluded_self_referential_files']=[]
    p.write_text('{' if case=='json' else '{"files":[],"files":[]}' if case=='duplicate_key' else json.dumps(m))
    ok, problems=verify_manifest(root)
    assert not ok and problems

def test_valid_manifest(packet):
    assert verify_manifest(packet[0])==(True,[])
