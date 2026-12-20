"""Untrusted certificate producer and source-bound adapter for the standalone kernel."""
from __future__ import annotations

import itertools
from pathlib import Path
from . import finite_contracts as fc, verification_conditions as vc
from .proof_kernel import SCHEMA, check_certificate, digest, read_json


def build_certificate(sources, contract):
    report = vc.verify_verification_plan(sources, contract)
    if not report['proved']:
        raise ValueError('existing verification did not prove the contract: ' + str(report.get('diagnostic') or report.get('replay', {}).get('counterexample')))
    plan = report['plan']
    types = {p['name']:p['type'] for p in plan['parameters']}
    domains, _ = fc._domains(plan['domains'], types)
    rows = []
    for combination in itertools.product(*domains):
        args = dict(zip(types, combination))
        slots = {p['slot']:args[p['name']] for p in plan['parameters']}
        local = dict(slots)
        pres = []
        for step in plan['requires']:
            if step['kind'] == 'evaluate': vc._evaluate(step, local)
            else: pres.append(local[step['slot']])
        if not all(pres): continue
        for path in plan['paths']:
            local = dict(slots)
            result = None
            for step in path['steps']:
                k = step['kind']
                if k == 'evaluate': vc._evaluate(step, local)
                elif k == 'guard' and local[step['slot']] is not step['expected']: break
                elif k == 'return': result = local[step['slot']]
            else:
                rows.append({'args':args, 'path':path['id'], 'result':result})
    return {'schema':SCHEMA,'plan':plan,'rows':rows}


def verify_certificate(sources, contract, certificate):
    try:
        # Regenerate from external source and contract, never trust certificate's own digest.
        expected = digest(vc.build_verification_plan(sources, contract))
        return check_certificate(certificate, expected)
    except (fc.ParseError, fc.LexError, ValueError, RuntimeError, TypeError, KeyError, ArithmeticError, RecursionError, IndexError) as exc:
        return {'status':'BLOCKED','proved':False,'diagnostic':str(exc)}


def proof_files(files: list[Path], contract_file: Path, certificate_file: Path | None = None):
    try:
        sources = {str(p):p.read_text(encoding='utf-8') for p in files}
        contract = read_json(contract_file)
        certificate = read_json(certificate_file) if certificate_file else build_certificate(sources, contract)
        checked = verify_certificate(sources, contract, certificate)
        # Output the certificate itself when producing; the CLI report remains separate.
        if certificate_file is None and checked['proved']:
            checked['certificate'] = certificate
        return checked
    except (fc.ParseError, fc.LexError, OSError, ValueError, RuntimeError, TypeError, KeyError, ArithmeticError, RecursionError, IndexError) as exc:
        return {'status':'BLOCKED','proved':False,'diagnostic':str(exc)}
