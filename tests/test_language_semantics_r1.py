from pathlib import Path
import copy
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from compiler_lab.language_design import run_design_selection
from compiler_lab.language_semantics import validate_language_semantic_contract, load_contract


def test_c220_design_selection_is_bounded_unique_and_solver_quality_passes():
    r=run_design_selection()
    assert all(x['global_optimum_claim'] is False for x in r['groups'].values())
    assert r['c220_quality_ok'] is True
    assert r['all_groups_uniquely_selected'] is True
    assert all(x['selection_unique'] for x in r['groups'].values())


def test_language_semantic_contract_is_proved():
    r=validate_language_semantic_contract(ROOT)
    assert r['proved'] is True
    assert r['contract_status']=='PROVED'
    assert r['dependency_blockers']==[]
    assert all(r['shape_checks'].values())
    assert all(r['engine_compatibility']['checks'].values())


def test_contract_keeps_syntax_unfrozen_and_null_out_of_core():
    c=load_contract(ROOT)
    assert c['surface_syntax']=='UNFROZEN'
    assert c['values_types']['absence']=='Option<T>'
    assert c['values_types']['implicit_null'] is False
    assert c['ownership']['parameter_modes']==['read','mut','take']


def test_contract_is_honest_about_deferred_implementation():
    c=load_contract(ROOT)
    text=' '.join(c['non_claims'])
    assert 'Generics/module laws' in text
    assert 'globally optimal' in text
    assert 'No final surface syntax' in text
