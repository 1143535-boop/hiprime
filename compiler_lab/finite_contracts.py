"""Opt-in finite contracts over the existing typed Semantic IR.

This is a bounded exhaustive checker, not a proof of arbitrary programs or C11
translation. No source-language keywords or existing compiler paths are changed.
"""
from __future__ import annotations

import hashlib
import itertools
import json
from pathlib import Path
from typing import Any

from .own_language import ExprAst, LexError, ParseError, _Parser, lex_own
from .own_language_program import compile_own_program, eval_ast_program, eval_cfg_program, eval_semantic_program

SCHEMA = 'prime.contracts.finite.v1'
REPORT_SCHEMA = 'prime.contracts.finite.report.v1'
MAX_CASES = 4096
MIN_INT, MAX_INT = -(1 << 63), (1 << 63) - 1
_ARITH = {'add', 'sub', 'mul'}
_ORDER = {'lt', 'le', 'gt', 'ge'}
_EQUAL = {'eq', 'ne'}
_TYPES = {'Int', 'Bool'}


class ContractError(ValueError):
    """Malformed contract, unsupported fragment or undefined checked arithmetic."""


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')).hexdigest()


def _scalar_type(value: Any) -> str:
    if type(value) is bool:
        return 'Bool'
    if type(value) is int and MIN_INT <= value <= MAX_INT:
        return 'Int'
    raise ContractError('expected Bool or signed 64-bit Int; overflow is not certified')


def _operation_type(op: str, left: str, right: str) -> str:
    if op in _ARITH | _ORDER and left == right == 'Int':
        return 'Int' if op in _ARITH else 'Bool'
    if op in _EQUAL and left == right and left in _TYPES:
        return 'Bool'
    raise ContractError(f'unsupported or ill-typed operation: {op}({left}, {right})')


def _apply(op: str, a: Any, b: Any) -> Any:
    expected = _operation_type(op, _scalar_type(a), _scalar_type(b))
    if op == 'add': out = a + b
    elif op == 'sub': out = a - b
    elif op == 'mul': out = a * b
    elif op == 'eq': out = a == b
    elif op == 'ne': out = a != b
    elif op == 'lt': out = a < b
    elif op == 'le': out = a <= b
    elif op == 'gt': out = a > b
    elif op == 'ge': out = a >= b
    else: raise ContractError(f'unknown operation: {op}')
    if _scalar_type(out) != expected:
        raise ContractError('operation result type mismatch')
    return out


def _predicate(text: str, types: dict[str, str]) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip() or len(text) > 4096:
        raise ContractError('predicate must be a nonempty string of at most 4096 characters')
    parser = _Parser(lex_own(text))
    ast = parser.expr()
    parser.seps()
    if not parser.kind('EOF'):
        raise ContractError('trailing tokens in predicate')

    def lower(e: ExprAst) -> dict[str, Any]:
        if e.kind in {'int', 'bool'}:
            return {'op': 'const', 'value': e.value, 'type': _scalar_type(e.value)}
        if e.kind == 'var' and e.name in types:
            return {'op': 'var', 'name': e.name}
        if e.kind == 'binary' and len(e.args) == 2:
            return {'op': e.op, 'args': [lower(x) for x in e.args]}
        raise ContractError(f'unsupported predicate expression or unknown name: {e.kind}:{e.name}')

    ir = lower(ast)
    if _expr_type(ir, types) != 'Bool':
        raise ContractError('requires/ensures predicates must return Bool')
    return ir


def _expr_type(e: dict[str, Any], types: dict[str, str]) -> str:
    op = e['op']
    if op == 'var':
        if e['name'] not in types:
            raise ContractError(f'unknown scalar binding: {e["name"]}')
        t = types[e['name']]
    elif op == 'const':
        t = _scalar_type(e['value'])
    elif op in _ARITH | _ORDER | _EQUAL and len(e.get('args', [])) == 2:
        t = _operation_type(op, *(_expr_type(x, types) for x in e['args']))
    else:
        raise ContractError(f'unsupported Semantic IR expression: {op}')
    if t not in _TYPES or ('type' in e and e['type'] != t):
        raise ContractError('inconsistent scalar IR type')
    return t


def _eval(e: dict[str, Any], env: dict[str, Any]) -> Any:
    if e['op'] == 'var': return env[e['name']]
    if e['op'] == 'const': return e['value']
    a, b = (_eval(x, env) for x in e['args'])
    return _apply(e['op'], a, b)


def _validate_body(body: list[dict[str, Any]], types: dict[str, str], ret: str) -> None:
    # Check every branch, including those unreachable in the chosen input domain.
    for stmt in body:
        op = stmt['op']
        if op == 'let':
            name = stmt['name']
            if name in types or stmt.get('effects') or _expr_type(stmt['value'], types) != stmt['type']:
                raise ContractError('unsupported local declaration')
            types[name] = stmt['type']
        elif op == 'assign':
            if stmt['name'] not in types or _expr_type(stmt['value'], types) != types[stmt['name']]:
                raise ContractError('unsupported assignment')
        elif op == 'if':
            if _expr_type(stmt['cond'], types) != 'Bool':
                raise ContractError('non-Bool condition')
            _validate_body(stmt['then'], dict(types), ret)
            _validate_body(stmt['else'], dict(types), ret)
        elif op == 'return':
            if 'value' not in stmt or _expr_type(stmt['value'], types) != ret:
                raise ContractError('unsupported return')
        else:
            raise ContractError(f'unsupported Semantic IR statement: {op}')


def _execute(body: list[dict[str, Any]], env: dict[str, Any]) -> tuple[bool, Any]:
    # Independent restricted interpreter: no calls, loops, allocation, I/O or FFI.
    for stmt in body:
        op = stmt['op']
        if op in {'let', 'assign'}:
            env[stmt['name']] = _eval(stmt['value'], env)
        elif op == 'if':
            child = dict(env)
            returned, result = _execute(stmt['then'] if _eval(stmt['cond'], env) else stmt['else'], child)
            for k in env:
                env[k] = child[k]
            if returned:
                return True, result
        elif op == 'return':
            return True, _eval(stmt['value'], env)
        else:
            raise ContractError(f'unsupported statement: {op}')
    return False, None


def _domains(spec: Any, types: dict[str, str]) -> tuple[list[range | tuple[bool, ...]], int]:
    if not isinstance(spec, dict) or set(spec) != set(types):
        raise ContractError('domains must specify exactly the entry parameters')
    values: list[range | tuple[bool, ...]] = []
    count = 1
    for name, typ in types.items():
        value = spec[name]
        if typ == 'Int':
            if not isinstance(value, dict) or set(value) != {'min', 'max'}:
                raise ContractError(f'Int domain {name} requires min/max')
            lo, hi = value['min'], value['max']
            if _scalar_type(lo) != 'Int' or _scalar_type(hi) != 'Int' or hi < lo:
                raise ContractError(f'invalid Int domain: {name}')
            n = hi - lo + 1
            sequence = range(lo, hi + 1)
        else:
            if not isinstance(value, list) or not value or any(type(x) is not bool for x in value) or len(value) != len(set(value)):
                raise ContractError(f'Bool domain {name} must be a nonempty unique list of booleans')
            sequence, n = tuple(value), len(value)
        count *= n
        if count > MAX_CASES:
            raise ContractError(f'Cartesian input domain exceeds {MAX_CASES} cases')
        values.append(sequence)
    return values, count


def verify_finite_contract(sources: dict[str, str], contract: Any) -> dict[str, Any]:
    """Exhaust all explicitly declared input tuples, preserving counterexamples.

    PROVED means non-vacuous satisfaction only in the selected finite scalar
    domain, with AST/Semantic IR/CFG agreement. Unknown is never promoted to proof.
    """
    out: dict[str, Any] = {'schema': REPORT_SCHEMA, 'status': 'BLOCKED', 'proved': False,
        'scope': 'finite explicit input domain; pure scalar loop-free entry; no native equivalence theorem',
        'total_cases': 0, 'visited_cases': 0, 'admitted_cases': 0, 'verified_cases': 0,
        'source_sha256': {}, 'contract_sha256': None, 'semantic_ir_sha256': None,
        'counterexample': None, 'diagnostic': None, 'obligations': None}
    active: dict[str, Any] | None = None
    try:
        if not isinstance(contract, dict) or set(contract) != {'schema', 'entry', 'domains', 'requires', 'ensures'} or contract['schema'] != SCHEMA:
            raise ContractError(f'expected strict {SCHEMA} contract schema')
        entry = contract['entry']
        if not isinstance(entry, str) or not entry:
            raise ContractError('entry must be a canonical module.function string')
        out['entry'] = entry
        out['contract_sha256'] = _hash(contract)
        out['source_sha256'] = {k: hashlib.sha256(v.encode('utf-8')).hexdigest() for k, v in sorted(sources.items())}
        rep = compile_own_program(sources, entry)
        if not rep.accepted or entry not in rep.semantic_functions:
            out['compiler_diagnostics'] = rep.to_dict()['diagnostics']
            raise ContractError('program not accepted by existing compiler')
        fn = rep.semantic_functions[entry]
        out['semantic_ir_sha256'] = _hash(fn)
        if fn.get('effects') or fn.get('capabilities') or fn.get('domain') != 'cpu' or rep.call_graph.get(entry) or fn['return_type'] not in _TYPES:
            raise ContractError('only pure CPU scalar entries without calls are supported')
        types = {p['name']: p['type'] for p in fn['params']}
        if 'result' in types or len(types) != len(fn['params']) or any(p['type'] not in _TYPES or p['mode'] != 'read' for p in fn['params']):
            raise ContractError('parameters must be distinct read Int/Bool; result is reserved in contracts')
        _validate_body(fn['body'], dict(types), fn['return_type'])
        domains, count = _domains(contract['domains'], types)
        out['total_cases'] = count
        for key in ('requires', 'ensures'):
            if not isinstance(contract[key], list) or len(contract[key]) > 32:
                raise ContractError(f'{key} must be a list of up to 32 predicates')
        if not contract['ensures']:
            raise ContractError('at least one postcondition is required')
        pre = [_predicate(x, types) for x in contract['requires']]
        post = [_predicate(x, {**types, 'result': fn['return_type']}) for x in contract['ensures']]
        out['obligations'] = {
            'kind': 'finite_exhaustive_implication',
            'parameters': types, 'return_type': fn['return_type'],
            'domains': contract['domains'], 'requires_ir': pre, 'ensures_ir': post,
            'body_semantic_ir_sha256': out['semantic_ir_sha256'],
            'nonvacuity_required': True, 'arithmetic': 'checked_signed_i64',
        }
        for combination in itertools.product(*domains):
            active = dict(zip(types, combination))
            out['visited_cases'] += 1
            # Evaluate all clauses; undefined arithmetic is not hidden by short circuit.
            if not all([_eval(e, active) for e in pre]):
                continue
            out['admitted_cases'] += 1
            returned, value = _execute(fn['body'], dict(active))
            if not returned or _scalar_type(value) != fn['return_type']:
                raise ContractError('entry did not return a defined scalar result')
            results = [eval_ast_program(rep, active), eval_semantic_program(rep, active), eval_cfg_program(rep, active)]
            if any(type(x) is not type(value) or x != value for x in results):
                raise ContractError(f'AST/Semantic IR/CFG disagreement: {results!r}, checker={value!r}')
            matches = [_eval(e, {**active, 'result': value}) for e in post]
            if not all(matches):
                out.update(status='REFUTED', counterexample={'args': active, 'result': value, 'failed_ensures': [i for i, ok in enumerate(matches) if not ok]})
                return out
            out['verified_cases'] += 1
        active = None
        if not out['admitted_cases']:
            raise ContractError('vacuous precondition: no input in declared domain is admitted')
        out.update(status='PROVED', proved=True)
    except (ContractError, LexError, ParseError, RecursionError, ValueError, RuntimeError, TypeError, KeyError, ArithmeticError, IndexError) as exc:
        out['diagnostic'] = {'code': 'FINITE_CONTRACT_BLOCKED', 'message': str(exc), 'args': active}
    return out


def verify_contract_files(files: list[Path], contract_file: Path) -> dict[str, Any]:
    try:
        def unique_keys(pairs):
            result = {}
            for key, value in pairs:
                if key in result: raise ContractError(f'duplicate JSON key: {key}')
                result[key] = value
            return result
        spec = json.loads(contract_file.read_text(encoding='utf-8'), object_pairs_hook=unique_keys)
        return verify_finite_contract({str(p): p.read_text(encoding='utf-8') for p in files}, spec)
    except (OSError, ValueError, RecursionError) as exc:
        return {'schema': REPORT_SCHEMA, 'status': 'BLOCKED', 'proved': False,
                'diagnostic': {'code': 'FINITE_CONTRACT_INPUT', 'message': str(exc)}}
