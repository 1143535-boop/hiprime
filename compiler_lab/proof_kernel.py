"""Standalone finite path certificate checker. Only Python standard library.

The caller must supply a trusted plan digest, not one taken from the certificate.
Acceptance proves the finite plan only, not the source-to-plan transformation.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from pathlib import Path

SCHEMA = 'prime.proof.finite.v1'
MAX_BYTES = 16 * 1024 * 1024
MAX_CASES = 4096
MAX_STEPS = 32768
MAX_WORK = 4_000_000


class ProofError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ProofError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    ensure_ascii=False, allow_nan=False).encode('utf-8')).hexdigest()


def read_json(path):
    def pairs(items):
        result = {}
        for k, v in items:
            require(k not in result, 'duplicate JSON key')
            result[k] = v
        return result
    def invalid(value):
        raise ProofError('nonfinite JSON constant: ' + value)
    with Path(path).open('rb') as f:
        raw = f.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES, 'JSON byte limit exceeded')
    return json.loads(raw.decode('utf-8'), object_pairs_hook=pairs, parse_constant=invalid)


def scalar(v):
    if type(v) is bool:
        return 'Bool'
    require(type(v) is int and -(1 << 63) <= v < (1 << 63), 'invalid scalar or Int64 overflow')
    return 'Int'


def keys(obj, names):
    require(type(obj) is dict and set(obj) == set(names.split()), 'unexpected object fields')


def domain(plan):
    params = plan['parameters']
    require(type(params) is list and len(params) <= 128, 'parameter limit')
    names, slots, seqs = [], [], []
    count = 1
    for p in params:
        keys(p, 'name slot type')
        name, slot, typ = p['name'], p['slot'], p['type']
        require(type(name) is str and name not in names and name != 'result' and slot == 'a' + str(len(names)), 'invalid parameter')
        names.append(name)
        slots.append(slot)
        spec = plan['domains'][name]
        if typ == 'Int':
            keys(spec, 'min max')
            lo, hi = spec['min'], spec['max']
            require(scalar(lo) == scalar(hi) == 'Int' and lo <= hi, 'invalid integer domain')
            n = hi - lo + 1
            seq = range(lo, hi + 1)
        else:
            require(typ == 'Bool' and type(spec) is list and 1 <= len(spec) <= 2 and all(type(x) is bool for x in spec) and len(set(spec)) == len(spec), 'invalid Boolean domain')
            n, seq = len(spec), spec
        count *= n
        require(count <= MAX_CASES, 'case limit')
        seqs.append(seq)
    require(set(plan['domains']) == set(names) and type(plan['total_cases']) is int and count == plan['total_cases'], 'domain mismatch')
    return names, slots, seqs, count


def step_type(s, types):
    op = s['op']
    keys(s, 'kind slot type op obligation ' + ('value' if op == 'const' else 'args'))
    require(type(s['slot']) is str and s['slot'] not in types, 'duplicate slot')
    if op == 'const':
        typ = scalar(s['value'])
    else:
        require(type(s['args']) is list and len(s['args']) == 2, 'invalid operands')
        a, b = [types[k] for k in s['args']]
        if op in ('add', 'sub', 'mul', 'lt', 'le', 'gt', 'ge'):
            require(a == b == 'Int', 'integer operands required')
            typ = 'Int' if op in ('add', 'sub', 'mul') else 'Bool'
        else:
            require(op in ('eq', 'ne') and a == b, 'invalid equality or operation')
            typ = 'Bool'
    require(typ == s['type'] and s['obligation'] == ('defined_i64' if op in ('add', 'sub', 'mul') else 'typed_value'), 'invalid type or obligation')
    types[s['slot']] = typ


def validate_steps(steps, types, ret, prefix):
    require(type(steps) is list, 'invalid steps')
    returned = False
    ended = False
    clauses = 0
    for s in steps:
        require(not ended, 'step after missing return')
        kind = s['kind']
        if kind == 'evaluate':
            step_type(s, types)
        elif kind == 'guard' and not prefix and not returned:
            keys(s, 'kind slot expected')
            require(types[s['slot']] == 'Bool' and type(s['expected']) is bool, 'invalid guard')
        elif kind == 'return' and not prefix and not returned:
            keys(s, 'kind slot type')
            require(types[s['slot']] == s['type'] == ret, 'invalid return type')
            returned = True
        elif kind == ('requires' if prefix else 'ensures') and (prefix or returned):
            keys(s, 'kind slot index')
            require(types[s['slot']] == 'Bool' and type(s['index']) is int and s['index'] == clauses, 'invalid clause index/type')
            clauses += 1
        elif kind == 'missing_return' and not prefix and not returned:
            keys(s, 'kind')
            ended = True
        else:
            raise ProofError('invalid step order or kind')
    require(prefix or ended or (returned and clauses > 0), 'missing return or postcondition')
    return clauses if returned else None


def validate(plan):
    keys(plan, 'schema entry parameters return_type domains total_cases source_sha256 contract_sha256 semantic_ir_sha256 requires paths nonvacuity_required arithmetic')
    require(plan['schema'] == 'prime.contracts.paths.v1' and plan['arithmetic'] == 'checked_signed_i64' and plan['nonvacuity_required'] is True and plan['return_type'] in ('Bool','Int'), 'unsupported plan')
    names, slots, seqs, count = domain(plan)
    paths = plan['paths']
    require(type(paths) is list and 1 <= len(paths) <= 256, 'path limit')
    size = len(plan['requires']) + sum(len(p['steps']) for p in paths)
    require(size <= MAX_STEPS and size * count <= MAX_WORK, 'work limit')
    types = {p['slot']: p['type'] for p in plan['parameters']}
    validate_steps(plan['requires'], dict(types), plan['return_type'], True)
    clause_counts = set()
    for i, p in enumerate(paths):
        keys(p, 'id steps')
        require(type(p['id']) is int and p['id'] == i, 'invalid path ID')
        n = validate_steps(p['steps'], dict(types), plan['return_type'], False)
        if n is not None:
            clause_counts.add(n)
    require(len(clause_counts) == 1, 'inconsistent postcondition counts')
    return names, slots, seqs, count


def evaluate(s, env):
    op = s['op']
    if op == 'const':
        v = s['value']
    else:
        a, b = [env[k] for k in s['args']]
        # Types already checked for all paths; recheck every evaluated result.
        if op == 'add': v = a + b
        elif op == 'sub': v = a - b
        elif op == 'mul': v = a * b
        elif op == 'lt': v = a < b
        elif op == 'le': v = a <= b
        elif op == 'gt': v = a > b
        elif op == 'ge': v = a >= b
        elif op == 'eq': v = a == b
        elif op == 'ne': v = a != b
        else: raise ProofError('unknown op')
    require(scalar(v) == s['type'], 'evaluation type mismatch')
    env[s['slot']] = v


def execute(steps, env):
    clauses = []
    result = None
    for s in steps:
        k = s['kind']
        if k == 'evaluate': evaluate(s, env)
        elif k == 'guard':
            if env[s['slot']] is not s['expected']: return None
        elif k == 'return': result = env[s['slot']]
        elif k in ('requires', 'ensures'): clauses.append(env[s['slot']])
        elif k == 'missing_return': raise ProofError('reachable missing return')
    return result, clauses


def check_certificate(cert, trusted_plan_sha256):
    """Verify exact rows independently, relative to externally authenticated plan."""
    report = {'schema':'prime.proof.check.v1','status':'BLOCKED','proved':False,'verified_cases':0,'visited_cases':0,'diagnostic':None,'scope':'finite path plan only; trusted plan digest required'}
    try:
        keys(cert, 'schema plan rows')
        require(cert['schema'] == SCHEMA, 'certificate schema')
        plan = cert['plan']
        require(type(trusted_plan_sha256) is str and len(trusted_plan_sha256) == 64 and digest(plan) == trusted_plan_sha256, 'trusted plan digest mismatch')
        names, slots, seqs, count = validate(plan)
        rows = cert['rows']
        require(type(rows) is list and len(rows) <= count, 'row limit')
        index = 0
        for values in itertools.product(*seqs):
            report['visited_cases'] += 1
            env = dict(zip(slots, values))
            _, pres = execute(plan['requires'], dict(env))
            if not all(pres): continue
            matches = []
            for path in plan['paths']:
                match = execute(path['steps'], dict(env))
                if match is not None: matches.append((path['id'], match))
            require(len(matches) == 1, 'expected exactly one matching path')
            path_id, (result, post) = matches[0]
            require(all(post), 'false postcondition')
            expected = {'args':dict(zip(names, values)), 'path':path_id, 'result':result}
            require(index < len(rows) and digest(rows[index]) == digest(expected), 'missing, reordered, duplicate or false proof row')
            index += 1
            report['verified_cases'] = index
        require(index > 0 and index == len(rows), 'vacuous or surplus proof rows')
        report.update(status='PROVED', proved=True, plan_sha256=trusted_plan_sha256)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError, RecursionError) as exc:
        report['diagnostic'] = str(exc)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('certificate', type=Path)
    p.add_argument('--trusted-plan-sha256', required=True)
    args = p.parse_args()
    try:
        out = check_certificate(read_json(args.certificate), args.trusted_plan_sha256)
    except (OSError, ValueError, RecursionError) as exc:
        out = {'status':'BLOCKED','proved':False,'diagnostic':str(exc)}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    raise SystemExit(0 if out['proved'] else 1)


if __name__ == '__main__':
    main()
