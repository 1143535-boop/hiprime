"""Opt-in finite translation validation of the R3 scalar fragment.

The source parser and host toolchain remain trusted. This is not a universal
lowering theorem: every admitted input of one source/contract is checked.
"""
from __future__ import annotations

import hashlib
import itertools
import operator
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from . import finite_contracts as fc, proof_certificates as producer, proof_kernel as kernel
from .own_language import _Parser, lex_own, parse_own_syntax
from .own_language_program import (compile_own_program, eval_ast_program,
    eval_semantic_program, eval_cfg_program, available_program_compilers)

SCHEMA = 'prime.translation.finite.report.v1'
FLAGS = ('-std=c11', '-O0', '-fsanitize=undefined', '-fno-sanitize-recover=all')
OPS = {'add':operator.add, 'sub':operator.sub, 'mul':operator.mul,
       'lt':operator.lt, 'le':operator.le, 'gt':operator.gt, 'ge':operator.ge,
       'eq':operator.eq, 'ne':operator.ne}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def scalar(value):
    if type(value) is bool:
        return 'Bool'
    require(type(value) is int and -(1 << 63) <= value < (1 << 63), 'source Int64 overflow or invalid scalar')
    return 'Int'


def expr(node, env):
    require(node is not None, 'missing source expression')
    if node.kind in ('int', 'bool'):
        value = node.value
    elif node.kind == 'var':
        value = env[node.name]
    elif node.kind == 'binary' and node.op in OPS and len(node.args) == 2:
        left, right = (expr(n, env) for n in node.args)
        a, b = scalar(left), scalar(right)
        require(a == b and (a == 'Int' or node.op in ('eq','ne')), 'ill-typed source operands')
        value = OPS[node.op](left, right)
    else:
        raise ValueError('unsupported source expression: ' + node.kind)
    scalar(value)
    return value


def body(stmts, env):
    for stmt in stmts:
        if stmt.kind == 'decl':
            require(stmt.name not in env, 'source binding shadowing not supported')
            value = expr(stmt.expr, env)
            require(stmt.type_text in (None, scalar(value)), 'source declaration type mismatch')
            env[stmt.name] = value
        elif stmt.kind == 'assign':
            value = expr(stmt.expr, env)
            require(scalar(env[stmt.name]) == scalar(value), 'source assignment type mismatch')
            env[stmt.name] = value
        elif stmt.kind == 'if':
            cond = expr(stmt.expr, env)
            require(type(cond) is bool, 'source condition is not Bool')
            child = dict(env)
            returned, value = body(stmt.then_body if cond else stmt.else_body, child)
            for k in env:
                env[k] = child[k]
            if returned:
                return True, value
        elif stmt.kind == 'return':
            return True, expr(stmt.expr, env)
        else:
            raise ValueError('unsupported source statement: ' + stmt.kind)
    return False, None


def predicate(text):
    p = _Parser(lex_own(text))
    node = p.expr()
    p.seps()
    require(p.kind('EOF'), 'trailing predicate tokens')
    return node


def predicates(nodes, env):
    values = [expr(n, env) for n in nodes]
    require(all(type(v) is bool for v in values), 'non-Bool source predicate')
    return all(values)


def source_entry(sources, entry):
    matches = []
    for name, text in sources.items():
        module, diagnostics = parse_own_syntax(text, name)
        require(module is not None and not any(d.severity == 'error' for d in diagnostics), 'source parse failed')
        matches.extend(f for f in module.functions if f'{module.name}.{f.name}' == entry)
    require(len(matches) == 1, 'source entry is not unique')
    fn = matches[0]
    require(not fn.effects and not fn.capabilities and fn.domain == 'cpu' and not fn.generic_params and fn.extern_abi is None, 'unsupported source entry')
    require(fn.return_type in ('Int','Bool') and all(p.mode == 'read' and p.type_text in ('Int','Bool') for p in fn.params), 'unsupported source signature')
    return fn


def sha_file(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def verify_translation(sources, contract, compiler=None, certificate=None):
    """Exhaustive per-input translation validation, including exact native output.

    A supplied certificate is untrusted. No executable supplied by a caller is
    executed. Native code is emitted by the existing compiler for this source.
    """
    out = {'schema': SCHEMA, 'status':'BLOCKED', 'proved':False,
           'scope':'finite admitted Int/Bool tuples; trusted parser and native toolchain; C11 O0 UBSan, not a general theorem',
           'visited_cases':0, 'admitted_cases':0, 'verified_cases':0, 'diagnostic':None,
           'counterexample':None}
    active = None
    stage = 'certificate'
    try:
        cert = producer.build_certificate(sources, contract) if certificate is None else certificate
        checked = producer.verify_certificate(sources, contract, cert)
        require(checked['proved'], 'certificate rejected: ' + str(checked.get('diagnostic')))
        out['certificate_sha256'] = kernel.digest(cert)
        out['plan_sha256'] = kernel.digest(cert['plan'])
        out['source_sha256'] = cert['plan']['source_sha256']
        out['contract_sha256'] = kernel.digest(contract)
        stage = 'source'
        fn = source_entry(sources, contract['entry'])
        types = {p.name:p.type_text for p in fn.params}
        require(len(types) == len(fn.params), 'duplicate source parameter')
        require(cert['plan']['parameters'] == [{'name':p.name,'slot':f'a{i}','type':p.type_text} for i,p in enumerate(fn.params)] and cert['plan']['return_type'] == fn.return_type, 'source and plan signatures differ')
        domains, count = fc._domains(contract['domains'], types)
        require(cert['plan']['domains'] == contract['domains'] and cert['plan']['total_cases'] == count, 'source and plan domains differ')
        out['total_cases'] = count
        pre, post = ([predicate(t) for t in contract[k]] for k in ('requires','ensures'))
        rows = iter(cert['rows'])
        admitted = []
        for combo in itertools.product(*domains):
            active = dict(zip(types, combo))
            out['visited_cases'] += 1
            if not predicates(pre, active):
                continue
            out['admitted_cases'] += 1
            returned, value = body(fn.body, dict(active))
            require(returned and scalar(value) == fn.return_type, 'source return mismatch')
            require(predicates(post, {**active, 'result':value}), 'source postcondition false')
            row = next(rows, None)
            require(row is not None and kernel.digest(row['args']) == kernel.digest(active) and type(row['result']) is type(value) and row['result'] == value, 'source and certificate row differ')
            admitted.append((active, value))
        require(next(rows, None) is None and admitted and len(admitted) == checked['verified_cases'], 'source and proof coverage differ')
        active = None
        stage = 'lowering'
        report = compile_own_program(sources, contract['entry'])
        require(report.accepted and report.artifact is not None, 'compiler rejected source or no C11 artifact')
        require(kernel.digest(report.semantic_functions[contract['entry']]) == cert['plan']['semantic_ir_sha256'], 'Semantic IR differs from plan')
        out['semantic_ir_sha256'] = kernel.digest(report.semantic_functions)
        out['cfg_sha256'] = kernel.digest({k: v.to_dict() for k, v in report.cfg_functions.items()})
        c_bytes = report.artifact.source.encode('utf-8')
        out['c11_sha256'] = hashlib.sha256(c_bytes).hexdigest()
        for active, value in admitted:
            for name, evaluator in [('AST',eval_ast_program),('Semantic IR',eval_semantic_program),('CFG',eval_cfg_program)]:
                actual = evaluator(report, active)
                require(type(actual) is type(value) and actual == value, f'{name} result differs from checked source')
        active = None
        stage = 'toolchain'
        choices = available_program_compilers(1)
        executable = shutil.which(compiler) if compiler is not None else (choices[0] if choices else None)
        require(executable is not None, 'native compiler unavailable')
        executable = str(Path(executable).resolve())
        fingerprint = sha_file(executable)
        version = subprocess.run([executable,'--version'],capture_output=True,text=True,timeout=10,check=True).stdout.splitlines()[0]
        out['toolchain'] = {'path':executable,'sha256':fingerprint,'version':version,'flags':list(FLAGS)}
        with tempfile.TemporaryDirectory(prefix='prime_r304_') as directory:
            path = Path(directory)
            c_file, binary = path/'program.c', path/'program.out'
            c_file.write_bytes(c_bytes)
            proc = subprocess.run([executable,*FLAGS,c_file.name,'-o',binary.name],cwd=path,capture_output=True,text=True,timeout=30)
            require(proc.returncode == 0, 'native compilation failed: ' + proc.stderr[:2000])
            require(sha_file(c_file) == out['c11_sha256'] and sha_file(executable) == fingerprint, 'compiler or generated source drift')
            out['binary_sha256'] = sha_file(binary)
            stage = 'native'
            deadline = time.monotonic() + 60
            for active, value in admitted:
                remaining = deadline - time.monotonic()
                require(remaining > 0, 'native replay time budget exceeded')
                argv = [str(binary)] + [str(int(active[p.name])) if p.type_text == 'Bool' else str(active[p.name]) for p in fn.params]
                proc = subprocess.run(argv,cwd=path,capture_output=True,text=True,timeout=min(10,remaining))
                expected = 'EFFECTS:\nRESULT:' + ('B:' + str(int(value)) if type(value) is bool else 'I:' + str(value)) + '\n'
                require(proc.returncode == 0 and not proc.stderr and proc.stdout == expected, 'native output or UB check failed: ' + repr((proc.returncode,proc.stdout[:500],proc.stderr[:500])))
                out['verified_cases'] += 1
            require(sha_file(binary) == out['binary_sha256'], 'native binary drift')
        active = None
        out.update(status='PROVED',proved=True)
    except (ValueError,TypeError,KeyError,IndexError,ArithmeticError,RuntimeError,OSError,subprocess.SubprocessError,fc.LexError,fc.ParseError) as exc:
        out['diagnostic'] = {'stage':stage,'message':str(exc)}
        if active is not None:
            out['counterexample'] = {'args':active}
    return out


def translation_files(files, contract_file, compiler=None, certificate_file=None):
    try:
        require(len(set(files)) == len(files), 'duplicate source file')
        sources = {str(p):p.read_text(encoding='utf-8') for p in files}
        return verify_translation(sources, kernel.read_json(contract_file), compiler,
                                  kernel.read_json(certificate_file) if certificate_file else None)
    except (OSError,ValueError,TypeError,RuntimeError) as exc:
        return {'schema':SCHEMA,'status':'BLOCKED','proved':False,'diagnostic':{'stage':'input','message':str(exc)}}
