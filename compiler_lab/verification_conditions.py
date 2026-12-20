"""Source-bound typed path obligations for the finite R3 scalar fragment.

The generated plan is data, not a proof term. Replay always regenerates it
from the source and sidecar, so a supplied plan cannot weaken an obligation.
"""
from __future__ import annotations

import hashlib
import itertools
import json
from pathlib import Path
from typing import Any

from . import finite_contracts as fc
from .own_language_program import compile_own_program

PLAN_SCHEMA = 'prime.contracts.paths.v1'
REPORT_SCHEMA = 'prime.contracts.paths.report.v1'
MAX_PATHS = 256
MAX_STEPS = 32768
MAX_WORK = 4_000_000


class PlanError(ValueError):
    """Invalid, unsupported or resource-bounded verification plan."""


def _type(value: Any) -> str:
    if type(value) is bool:
        return 'Bool'
    if type(value) is int and -(2**63) <= value < 2**63:
        return 'Int'
    raise PlanError('checked signed Int64 overflow or invalid scalar')


def _expr(e, env, types, steps):
    """Append typed SSA evaluation steps, returning a slot and its type."""
    op = e['op']
    if op == 'var':
        name = e['name']
        return env[name], types[name]
    if op == 'const':
        typ = _type(e['value'])
        data = {'value': e['value']}
    else:
        a, ta = _expr(e['args'][0], env, types, steps)
        b, tb = _expr(e['args'][1], env, types, steps)
        typ = fc._operation_type(op, ta, tb)
        data = {'args': [a, b]}
    slot = f'v{len(steps)}'
    steps.append({'kind': 'evaluate', 'slot': slot, 'type': typ, 'op': op, **data,
                  'obligation': 'defined_i64' if op in {'add', 'sub', 'mul'} else 'typed_value'})
    if len(steps) > MAX_STEPS:
        raise PlanError('verification plan step limit exceeded')
    return slot, typ


def _predicates(predicates, env, types, steps, kind):
    for i, pred in enumerate(predicates):
        slot, typ = _expr(pred, env, types, steps)
        if typ != 'Bool':
            raise PlanError('predicate is not Bool')
        steps.append({'kind': kind, 'slot': slot, 'index': i})


def _paths(body, states, completed, post, arg_env, arg_types, ret):
    for stmt in body:
        next_states = []
        for env, types, steps in states:
            op = stmt['op']
            if op in {'let', 'assign'}:
                slot, typ = _expr(stmt['value'], env, types, steps)
                env[stmt['name']] = slot
                types[stmt['name']] = typ
                next_states.append((env, types, steps))
            elif op == 'if':
                slot, typ = _expr(stmt['cond'], env, types, steps)
                if typ != 'Bool':
                    raise PlanError('branch requires Bool')
                for expected, key in ((True, 'then'), (False, 'else')):
                    branch = list(steps) + [{'kind': 'guard', 'slot': slot, 'expected': expected}]
                    child = _paths(stmt[key], [(dict(env), dict(types), branch)], completed,
                                   post, arg_env, arg_types, ret)
                    for ce, ct, cs in child:
                        # Discard branch-local bindings, preserving outer assignments.
                        next_states.append(({k: ce[k] for k in env}, dict(types), cs))
            elif op == 'return':
                slot, typ = _expr(stmt['value'], env, types, steps)
                if typ != ret:
                    raise PlanError('return type mismatch')
                steps.append({'kind': 'return', 'slot': slot, 'type': ret})
                _predicates(post, {**arg_env, 'result': slot}, {**arg_types, 'result': ret}, steps, 'ensures')
                completed.append(steps)
            else:
                raise PlanError(f'unsupported statement {op}')
            if len(next_states) + len(completed) > MAX_PATHS:
                raise PlanError('verification path limit exceeded')
            if sum(len(x[2]) for x in next_states) + sum(map(len, completed)) > MAX_STEPS:
                raise PlanError('verification aggregate step limit exceeded')
        states = next_states
    return states


def _prepare(sources: dict[str, str], contract: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build bounded typed path VCs; reject unsupported fragments, not sample."""
    if not isinstance(contract, dict) or set(contract) != {'schema','entry','domains','requires','ensures'} or contract['schema'] != fc.SCHEMA:
        raise PlanError('invalid finite contract schema')
    entry = contract['entry']
    if not isinstance(entry, str) or not entry:
        raise PlanError('invalid entry')
    rep = compile_own_program(sources, entry)
    if not rep.accepted or entry not in rep.semantic_functions:
        raise PlanError('program not accepted by existing compiler')
    fn = rep.semantic_functions[entry]
    if fn.get('effects') or fn.get('capabilities') or fn.get('domain') != 'cpu' or rep.call_graph.get(entry) or fn['return_type'] not in fc._TYPES:
        raise PlanError('only pure CPU scalar entries without calls are supported')
    types = {p['name']: p['type'] for p in fn['params']}
    if 'result' in types or len(types) != len(fn['params']) or any(p['type'] not in fc._TYPES or p['mode'] != 'read' for p in fn['params']):
        raise PlanError('only distinct read scalar parameters; result reserved')
    fc._validate_body(fn['body'], dict(types), fn['return_type'])
    _, count = fc._domains(contract['domains'], types)
    for key in ('requires','ensures'):
        if not isinstance(contract[key], list) or len(contract[key]) > 32:
            raise PlanError('invalid predicate list')
    if not contract['ensures']:
        raise PlanError('at least one postcondition required')
    pre = [fc._predicate(x, types) for x in contract['requires']]
    post = [fc._predicate(x, {**types,'result':fn['return_type']}) for x in contract['ensures']]
    args = {name: f'a{i}' for i, name in enumerate(types)}
    prefix = []
    _predicates(pre, args, types, prefix, 'requires')
    paths = []
    remaining = _paths(fn['body'], [(dict(args),dict(types),[])], paths, post, args, types, fn['return_type'])
    # A fallthrough is represented explicitly, not silently discarded.
    for _, _, steps in remaining:
        paths.append(steps + [{'kind':'missing_return'}])
    work = len(prefix) + sum(len(p) for p in paths)
    if not paths or len(paths) > MAX_PATHS or work > MAX_STEPS or work * count > MAX_WORK:
        raise PlanError('verification plan work limit exceeded')
    plan = {'schema':PLAN_SCHEMA,'entry':entry,'parameters':[{'name':k,'slot':args[k],'type':v} for k,v in types.items()],
            'return_type':fn['return_type'],'domains':contract['domains'],'total_cases':count,
            'source_sha256':{k:hashlib.sha256(v.encode('utf-8')).hexdigest() for k,v in sorted(sources.items())},
            'contract_sha256':fc._hash(contract),'semantic_ir_sha256':fc._hash(fn),
            'requires':prefix,'paths':[{'id':i,'steps':p} for i,p in enumerate(paths)],
            'nonvacuity_required':True,'arithmetic':'checked_signed_i64'}
    return plan, fn['body']


def build_verification_plan(sources: dict[str, str], contract: Any) -> dict[str, Any]:
    """Generate the source-bound finite typed path plan."""
    return _prepare(sources, contract)[0]


def _evaluate(step, slots):
    op = step['op']
    if op == 'const':
        value = step['value']
    else:
        a,b = (slots[x] for x in step['args'])
        ta,tb = _type(a),_type(b)
        if op in {'add','sub','mul','lt','le','gt','ge'} and (ta,tb) != ('Int','Int'):
            raise PlanError('integer operands required')
        if op in {'eq','ne'} and ta != tb:
            raise PlanError('equality operands differ in type')
        if op == 'add': value = a+b
        elif op == 'sub': value = a-b
        elif op == 'mul': value = a*b
        elif op == 'lt': value = a<b
        elif op == 'le': value = a<=b
        elif op == 'gt': value = a>b
        elif op == 'ge': value = a>=b
        elif op == 'eq': value = a==b
        elif op == 'ne': value = a!=b
        else: raise PlanError(f'unknown evaluation op {op}')
    if _type(value) != step['type']:
        raise PlanError('typed evaluation mismatch')
    slots[step['slot']] = value


def _replay(plan, reference_body):
    types = {p['name']:p['type'] for p in plan['parameters']}
    domains, count = fc._domains(plan['domains'], types)
    out = {'status':'BLOCKED','proved':False,'total_cases':count,'visited_cases':0,'admitted_cases':0,'verified_cases':0,
           'counterexample':None,'diagnostic':None,'path_hits':{str(p['id']):0 for p in plan['paths']},'overflow_checks':0,'value_crosschecks':0}
    active = None
    where = None
    try:
        for combination in itertools.product(*domains):
            active = dict(zip(types, combination))
            slots = {p['slot']:active[p['name']] for p in plan['parameters']}
            out['visited_cases'] += 1
            pres = []
            for i,step in enumerate(plan['requires']):
                where = {'section':'requires','step':i}
                if step['kind']=='evaluate':
                    if step['obligation']=='defined_i64': out['overflow_checks'] += 1
                    _evaluate(step,slots)
                else: pres.append(slots[step['slot']])
            if not all(pres): continue
            out['admitted_cases'] += 1
            matches = []
            for path in plan['paths']:
                local = {p['slot']:active[p['name']] for p in plan['parameters']}
                failed = []
                returned = False
                value = None
                for i,step in enumerate(path['steps']):
                    where = {'section':'path','path':path['id'],'step':i}
                    kind = step['kind']
                    if kind=='evaluate':
                        if step['obligation']=='defined_i64': out['overflow_checks'] += 1
                        _evaluate(step,local)
                    elif kind=='guard':
                        if local[step['slot']] is not step['expected']: break
                    elif kind=='return':
                        returned, value = True, local[step['slot']]
                    elif kind=='ensures':
                        if local[step['slot']] is not True: failed.append(step['index'])
                    elif kind=='missing_return': raise PlanError('entry fell through without return')
                    else: raise PlanError('unknown verification step')
                else:
                    if not returned: raise PlanError('path did not return')
                    matches.append((path['id'],value,failed))
            if len(matches) != 1: raise PlanError('expected exactly one matching return path')
            path_id,value,failed = matches[0]
            returned, reference = fc._execute(reference_body, dict(active))
            if not returned or type(reference) is not type(value) or reference != value:
                raise PlanError('path result differs from the checked Semantic IR interpreter')
            out['value_crosschecks'] += 1
            out['path_hits'][str(path_id)] += 1
            if failed:
                out.update(status='REFUTED',counterexample={'args':active,'result':value,'failed_ensures':failed})
                return out
            out['verified_cases'] += 1
        active = None
        if not out['admitted_cases']: raise PlanError('vacuous precondition')
        out.update(status='PROVED',proved=True)
    except (PlanError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError, IndexError) as exc:
        out['diagnostic'] = {'code':'VC_REPLAY_BLOCKED','message':str(exc),'args':active,'location':where}
    return out


def verify_verification_plan(sources: dict[str,str], contract: Any, supplied_plan: Any = None) -> dict[str,Any]:
    """Generate and replay VCs; optional exact source-bound plan readback."""
    out = {'schema':REPORT_SCHEMA,'status':'BLOCKED','proved':False,'plan':None,'plan_sha256':None,
           'diagnostic':None,'scope':'finite typed path replay; not an independent proof kernel or native theorem'}
    try:
        plan, reference_body = _prepare(sources,contract)
        out.update(plan=plan,plan_sha256=fc._hash(plan))
        if supplied_plan is not None and fc._hash(supplied_plan) != out['plan_sha256']:
            raise PlanError('supplied plan differs from regenerated source-bound obligations')
        replay = _replay(plan, reference_body)
        old = fc.verify_finite_contract(sources,contract)
        # Old checker compares AST, Semantic IR, CFG and its own interpreter.
        keys = ('status','total_cases','visited_cases','admitted_cases','verified_cases','counterexample')
        agreement = all(fc._hash(replay[k]) == fc._hash(old[k]) for k in keys)
        out.update(replay=replay,baseline_status=old['status'],agreement=agreement)
        if not agreement:
            raise PlanError('typed path replay disagrees with existing finite contract verifier')
        out.update(status=replay['status'],proved=replay['proved'],diagnostic=replay['diagnostic'])
    except (fc.ParseError, ValueError, RuntimeError, TypeError, KeyError, ArithmeticError, RecursionError, IndexError) as exc:
        out['diagnostic'] = {'code':'VC_PLAN_BLOCKED','message':str(exc)}
    return out


def verify_plan_files(files: list[Path], contract_file: Path, plan_file: Path | None = None) -> dict[str,Any]:
    def read(path):
        def unique(pairs):
            result = {}
            for k,v in pairs:
                if k in result: raise PlanError(f'duplicate JSON key: {k}')
                result[k] = v
            return result
        return json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=unique)
    try:
        supplied = read(plan_file) if plan_file else None
        if plan_file and not isinstance(supplied,dict): raise PlanError('expected plan object')
        return verify_verification_plan({str(p):p.read_text(encoding='utf-8') for p in files},read(contract_file),supplied)
    except (OSError,ValueError,RecursionError) as exc:
        return {'schema':REPORT_SCHEMA,'status':'BLOCKED','proved':False,'diagnostic':{'code':'VC_INPUT','message':str(exc)}}
