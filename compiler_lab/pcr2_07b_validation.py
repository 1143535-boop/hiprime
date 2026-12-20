"""Finite read-only C220/C217 replay for reconstructed PCR2-07B C11 debug map."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .own_debug_map import DEBUG_MAP_SCHEMA, build_own_debug_map
from .own_language_program import compile_own_program
from .pcr2_05a_validation import _h, _load
from .pcr2_07a_validation import run as run_07a


def run() -> dict[str, Any]:
    c220, sha220 = _load('c220_poly_scientific_solver.py')
    selection = c220.solve({
        'schema': 'PCR207B_DEBUG_MAP_SELECTION_R1',
        'hypotheses': [
            _h('H_ADD_NONINVASIVE_FUNCTION_CFG_C_MAP', 5, (5, 1, 5, 0, 5, 1)),
            _h('H_INSERT_UNPROVED_STMT_LINE_DIRECTIVES', 2, (2, 4, 4, 4, 2, 4), ('translation_failure',)),
            _h('H_DECLARE_C_LINES_AS_NATIVE_DWARF', 1, (2, 4, 4, 5, 1, 5), ('evidence_quality',)),
        ],
        'experiments': [],
        'dependency_nodes': [{'id': 'e_pcr202', 'kind': 'evidence', 'state': 'VALID'},
                             {'id': 'e_pcr206', 'kind': 'evidence', 'state': 'VALID'}],
    }, Path('.'))
    survivors = [k for k, v in selection['status_by_hypothesis'].items() if v == 'SURVIVES']
    checks: dict[str, bool] = {'e_design': survivors == ['H_ADD_NONINVASIVE_FUNCTION_CFG_C_MAP']}
    sources = {
        'lib.prime': 'module lib\nexport fn inc(x:Int)->Int{return x+1}\n',
        'app.prime': 'module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n',
    }
    mapping = build_own_debug_map(sources, 'app.main')
    compiler = compile_own_program(sources, 'app.main')
    source = compiler.artifact.source
    lines = source.splitlines()
    checks['e_source_and_c_hash'] = (mapping['schema'] == DEBUG_MAP_SCHEMA and mapping['accepted'] and mapping['complete']
                                     and mapping['generated_c_sha256'] == hashlib.sha256(source.encode()).hexdigest())
    checks['e_two_module_function_positions'] = (len(mapping['functions']) == 2 and
        [(f['canonical'],f['source'],f['source_declaration_span']['line']) for f in mapping['functions']] ==
        [('app.main','app.prime',3),('lib.inc','lib.prime',2)])
    checks['e_emitted_definition_lines'] = all(f['c_symbol']+'(' in lines[f['c_definition_line']-1] and
                                            lines[f['c_definition_line']-1].endswith(' {') for f in mapping['functions'])
    checks['e_cfg_block_label_lines'] = all(lines[b['c_line']-1] == b['c_label']+': ;'
                                              for f in mapping['functions'] for b in f['cfg_blocks'])
    bad = build_own_debug_map({'app.prime':'module app\n@'},'app.main')
    checks['e_failed_program_no_fake_map'] = (not bad['accepted'] and not bad['complete'] and
                    bad['generated_c_sha256'] is None and not bad['functions'] and bad['diagnostics'][0]['code'] == 'LEX_ERROR')
    checks['e_pcr207a_regression'] = bool(run_07a()['proved'])
    c217, sha217 = _load('c217_dependency_reasoner.py')
    nodes = [{'id': key, 'kind':'evidence', 'state':'VALID' if value else 'UNKNOWN'} for key,value in checks.items()]
    nodes.append({'id':'r_pcr207b_function_cfg_c_map','kind':'claim','deps':list(checks),'rule_valid':True})
    reasoner = c217.DependencyReasoner(nodes)
    status = reasoner.status('r_pcr207b_function_cfg_c_map')
    return {
        'schema':'PCR207B_DEBUG_METADATA_RECON_VALIDATION_R1',
        'status':status,'proved':status=='PROVED' and all(checks.values()),
        'evidence':checks,'selected':survivors,'c220_sha256':sha220,'c217_sha256':sha217,
        'blockers':reasoner.leaf_blockers('r_pcr207b_function_cfg_c_map'),
        'scope':'Exact source fn-name span, source/content SHA-256, emitted C definition line/CFG labels in an unoptimized whole-program C11 artifact, add-only JSON tooling; not native DWARF, statement-level mapping, optimizer/Wasm mapping, or full IDE protocol. Historical REV40 is not restored.',
    }


def main() -> None:
    print(json.dumps(run(),indent=2,sort_keys=True))


if __name__ == '__main__':
    main()
