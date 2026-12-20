"""PCR2-08A finite compatibility and malformed-input validation.

Only trusted generated source fixtures are executed. Fuzzed sources are
compiled for diagnostics, never executed. No general platform/safety claim.
"""
from __future__ import annotations

import hashlib
import json
import platform
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .gpc08_validation import FIXTURES
from .module_objects import build_local_package_incremental
from .own_diagnostics import diagnose_own_sources
from .own_language import parse_own_source
from .own_language_program import (
    compile_own_program, compile_program_artifact, eval_ast_program,
    eval_cfg_program, eval_semantic_program, run_program_binary,
)
from .package_build import PACKAGE_SCHEMA, build_local_package
from .package_lock import create_local_package_lock
from .pcr2_05a_validation import _h, _load
from .wasm_backend import (
    _compile_wasm_multi3_object, available_wasm_toolchain, compile_wasm_artifact, lower_program_to_wasm_llvm,
    run_wasm_cases,
)

SEED = 22008
BASE = 'module app\nexport fn main(x:Int)->Int { return x * 2 + 1 }\n'
DEEP_SOURCE = 'module app\nexport fn main()->Int{return ' + '(' * 1500 + '1' + ')' * 1500 + '}'


def fuzz_sources() -> dict[str, Any]:
    rng = random.Random(SEED)
    sources = []
    for _ in range(160):
        offset = rng.randrange(len(BASE) + 1)
        fragment = rng.choice(['', '@', '\x00', '\n', '"', '}', ')', '(', '²', 'é', '123', '{', ';'])
        sources.append(BASE[:offset] + fragment + BASE[min(len(BASE), offset + rng.randrange(4)):])
    sources.extend(['', '@', 'module app\n"', DEEP_SOURCE, BASE.replace('x * 2', 'missing'), BASE])
    rows = []
    for source in sources:
        report = diagnose_own_sources({'app.prime': source}, 'app.main')
        repeat = diagnose_own_sources({'app.prime': source}, 'app.main')
        serialized = json.loads(json.dumps(report, ensure_ascii=False))
        errors = [d for d in report['diagnostics'] if d['severity'] == 'error']
        rows.append({'sha256': hashlib.sha256(source.encode()).hexdigest(),
                     'accepted': report['accepted'], 'codes': [d['code'] for d in errors],
                     'stable': report == repeat == serialized,
                     'consistent': not report['accepted'] or not errors})
    deep = diagnose_own_sources({'app.prime': DEEP_SOURCE}, 'app.main')
    legacy = parse_own_source(DEEP_SOURCE)
    deep_ok = (not deep['accepted'] and deep['diagnostics'][0]['code'] == 'PARSE_ERROR'
               and deep['diagnostics'][0]['span'] is None
               and legacy.diagnostics[0].code == 'PARSE_ERROR'
               and legacy.diagnostics[0].span is None)
    return {'seed': SEED, 'cases': len(rows), 'accepted': sum(r['accepted'] for r in rows),
            'deep_nesting_rejected': deep_ok, 'rows': rows,
            'ok': deep_ok and all(r['stable'] and r['consistent'] for r in rows)}


def malformed_packages(root: Path, compiler: str) -> dict[str, Any]:
    root.mkdir(parents=True, exist_ok=True)
    source = root / 'app.prime'
    source.write_text(BASE.replace('main(x:Int)', 'main()').replace('x * 2 + 1', '12'), encoding='utf-8')
    manifest, lock, output = (root / n for n in ('package.json', 'package.lock', 'app.out'))
    valid = json.dumps({'schema': PACKAGE_SCHEMA, 'entry': 'app.main', 'modules': {'app': 'app.prime'}}).encode()
    manifest.write_bytes(valid)
    initial = build_local_package(manifest, output, compiler=compiler, cache_dir=root / 'whole')
    if not initial['ok']:
        return {'ok': False, 'initial_build': initial}
    before = output.read_bytes()
    pin = create_local_package_lock(manifest, lock, compiler=compiler)
    if not pin['ok']:
        return {'ok': False, 'initial_lock': pin}
    deep = b'[' * 1600 + b'0' + b']' * 1600
    invalid = [b'', b'{', b'\xff', b'null', b'[]', b'{}', deep, b'9' * 5000]
    rows = []
    for which, payloads in [('manifest', invalid + [json.dumps({'schema': PACKAGE_SCHEMA, 'entry': 'app.main', 'modules': {'app': '\x00bad'}}).encode()]),
                             ('lockfile', invalid + [b' ' * (1024 * 1024 + 1)])]:
        for i, data in enumerate(payloads):
            target = manifest if which == 'manifest' else lock
            target.write_bytes(data)
            kwargs = {'compiler': compiler}
            if which == 'lockfile':
                kwargs['lockfile'] = lock
            expected = ('invalid_source_path' if which == 'manifest' and i == len(invalid)
                        else 'invalid_manifest' if which == 'manifest' else 'invalid_package_lock')
            for name, build in [('whole', build_local_package), ('incremental', build_local_package_incremental)]:
                report = build(manifest, output, cache_dir=root / name, **kwargs)
                rows.append({'input': which, 'case': i, 'builder': name,
                             'error': report.get('error'), 'expected': expected,
                             'ok': not report['ok'] and report.get('error') == expected and output.read_bytes() == before})
            manifest.write_bytes(valid)
    return {'ok': all(row['ok'] for row in rows), 'cases': len(rows), 'rows': rows}


def backend_matrix(root: Path) -> dict[str, Any]:
    compilers = {name: shutil.which(name) for name in ('gcc', 'clang')}
    tc = available_wasm_toolchain()
    if not all(compilers.values()) or tc is None:
        return {'ok': False, 'error': 'required GCC/Clang/Node toolchain unavailable', 'compilers': compilers, 'wasm': tc}
    versions = {name: subprocess.run([path, '--version'], check=True, capture_output=True, text=True, timeout=10).stdout.splitlines()[0]
                for name, path in {**compilers, 'node': tc['node']}.items()}
    rows = []
    for fixture in FIXTURES:
        report = compile_own_program(fixture['sources'], fixture['entry'])
        if not report.accepted or report.artifact is None:
            return {'ok': False, 'error': 'fixture rejected', 'fixture': fixture['id']}
        inputs = fixture['inputs']
        expected = [eval_ast_program(report, args) for args in inputs]
        # Explicit independent small integer oracles for the frozen fixture set.
        oracles = {'arithmetic_calls': lambda x: 2 * (x + 1), 'loop_phi': lambda x: x * (x - 1) // 2,
                   'cross_module_generic': lambda x: 2 * x - 1, 'bool_internal_branch': lambda x: 3 * x if x > 0 else -x}
        oracle = [oracles[fixture['id']](a['x']) for a in inputs]
        semantic = [eval_semantic_program(report, args) for args in inputs]
        cfg = [eval_cfg_program(report, args) for args in inputs]
        row = {'fixture': fixture['id'], 'expected': oracle, 'semantic_ok': expected == semantic == cfg == oracle, 'native': {}, 'wasm': {}}
        for name, cc in compilers.items():
            built = compile_program_artifact(report.artifact, cc, root / fixture['id'] / name)
            runs = [run_program_binary(built, report, args) for args in inputs]
            row['native'][name] = {'results': [r.get('result') for r in runs], 'ok': all(r.get('ok') and r.get('effects') == [] for r in runs) and [r.get('result') for r in runs] == oracle}
        lowered = lower_program_to_wasm_llvm(report)
        if not lowered.accepted or lowered.artifact is None:
            return {'ok': False, 'error': 'wasm fixture rejected', 'fixture': fixture['id']}
        for opt in ('0', '2'):
            wasm = root / fixture['id'] / ('app-O' + opt + '.wasm')
            built = compile_wasm_artifact(lowered.artifact, wasm, optimization=opt, clang=tc['clang'])
            result = run_wasm_cases(wasm, [[a['x']] for a in inputs], node=tc['node']) if built['ok'] else built
            row['wasm'][opt] = {'results': result.get('results'), 'ok': bool(result.get('ok') and result.get('imports') == [] and result.get('results') == oracle)}
        rows.append(row)
    return {'ok': all(r['semantic_ok'] and all(x['ok'] for x in (*r['native'].values(), *r['wasm'].values())) for r in rows),
            'host': {'system': platform.system(), 'machine': platform.machine(), 'python': sys.version.split()[0]},
            'versions': versions, 'source_input_cases': sum(len(r['expected']) for r in rows), 'rows': rows}



def multi3_oracle(root: Path) -> dict[str, Any]:
    """Check both unsigned 64-bit limbs of the helper modulo 2**128 in Wasm."""
    tc = available_wasm_toolchain()
    if tc is None:
        return {'ok': False, 'error': 'wasm toolchain unavailable'}
    root.mkdir(parents=True, exist_ok=True)
    compiled = _compile_wasm_multi3_object(tc['clang'], root)
    if compiled.returncode:
        return {'ok': False, 'error': compiled.stderr}
    wrapper = root / 'oracle.c'
    wrapper.write_text("""typedef unsigned long long u64;
typedef unsigned __int128 u128;
extern u128 __multi3(u128, u128);
u64 own_entry(u64 al, u64 ah, u64 bl, u64 bh, u64 high) {
    u128 product = __multi3(((u128)ah << 64) | al, ((u128)bh << 64) | bl);
    return high ? (u64)(product >> 64) : (u64)product;
}
""", encoding='utf-8')
    wasm = root / 'oracle.wasm'
    link = subprocess.run([tc['clang'], '--target=wasm32-unknown-unknown', '-O0',
                           '-ffreestanding', '-fno-builtin', '-nostdlib', '-Wl,--no-entry',
                           '-Wl,--export=own_entry', str(wrapper), str(root / 'prime_multi3.o'),
                           '-o', str(wasm)], capture_output=True, text=True, timeout=30)
    if link.returncode:
        return {'ok': False, 'error': link.stderr}
    mask = (1 << 64) - 1
    bounds = [0, 1, (1 << 32) - 1, 1 << 32, mask, 1 << 64, (1 << 127), (1 << 128) - 1]
    pairs = [(a, b) for a in bounds for b in bounds]
    rng = random.Random(SEED)
    pairs += [(rng.getrandbits(128), rng.getrandbits(128)) for _ in range(32)]
    # Decimal strings preserve all bits across the JSON/JavaScript boundary.
    data = [[str(a & mask), str(a >> 64), str(b & mask), str(b >> 64)] for a, b in pairs]
    script = r"""
const fs = require('fs');
(async () => {
 const mod = await WebAssembly.compile(fs.readFileSync(process.argv[1]));
 const obj = await WebAssembly.instantiate(mod, {});
 const fn = obj.exports.own_entry;
 const limbs = JSON.parse(process.argv[2]).map(row => {
  const args = row.map(BigInt);
  return [0n, 1n].map(h => BigInt.asUintN(64, fn(...args, h)).toString());
 });
 console.log(JSON.stringify({imports: WebAssembly.Module.imports(mod), limbs}));
})().catch(err => { console.error(err); process.exit(1); });
"""
    result = subprocess.run([tc['node'], '-e', script, str(wasm), json.dumps(data)],
                            capture_output=True, text=True, timeout=20)
    if result.returncode:
        return {'ok': False, 'error': result.stderr}
    actual = json.loads(result.stdout)
    expected = [[str((a * b) & mask), str(((a * b) >> 64) & mask)] for a, b in pairs]
    return {'ok': actual['imports'] == [] and actual['limbs'] == expected,
            'cases': len(pairs), 'limb_executions': 2 * len(pairs),
            'mismatches': sum(a != b for a, b in zip(actual['limbs'], expected)),
            'imports': actual['imports']}


def run() -> dict[str, Any]:
    c220, h220 = _load('c220_poly_scientific_solver.py')
    selection = c220.solve({'schema': 'PCR208A_SELECTION_R1', 'hypotheses': [
        _h('H_BOUNDED_NATIVE_WASM_FUZZ_MATRIX', 5, (5, 1, 5, 0, 5, 1)),
        _h('H_ASSERT_ALL_OS_WITHOUT_EXECUTION', 1, (1, 5, 1, 5, 1, 5), ('evidence_quality',)),
        _h('H_REWRITE_COMPILER_FOR_PORTABILITY', 2, (2, 4, 3, 4, 2, 4), ('translation_failure',)),
    ], 'experiments': [], 'dependency_nodes': [{'id': 'e_pcr202', 'kind': 'evidence', 'state': 'VALID'}]}, Path('.'))
    selected = [k for k, v in selection['status_by_hypothesis'].items() if v == 'SURVIVES']
    with tempfile.TemporaryDirectory(prefix='pcr208a_') as td:
        root = Path(td)
        fuzz = fuzz_sources()
        cc = shutil.which('gcc')
        malformed = malformed_packages(root / 'packages', cc) if cc else {'ok': False, 'error': 'gcc unavailable'}
        matrix = backend_matrix(root / 'matrix')
        multi3 = multi3_oracle(root / 'multi3')
    checks = {'e_design': selected == ['H_BOUNDED_NATIVE_WASM_FUZZ_MATRIX'], 'e_fuzz': fuzz['ok'],
              'e_malformed_package': malformed['ok'], 'e_native_wasm_matrix': matrix['ok'], 'e_multi3_oracle': multi3['ok']}
    c217, h217 = _load('c217_dependency_reasoner.py')
    nodes = [{'id': key, 'kind': 'evidence', 'state': 'VALID' if value else 'UNKNOWN'} for key, value in checks.items()]
    nodes.append({'id': 'r_pcr208a', 'kind': 'claim', 'deps': list(checks), 'rule_valid': True})
    reasoner = c217.DependencyReasoner(nodes)
    status = reasoner.status('r_pcr208a')
    return {'schema': 'PCR208A_BOUNDED_COMPATIBILITY_R1', 'status': status, 'proved': status == 'PROVED' and all(checks.values()),
            'checks': checks, 'selected': selected, 'c220_sha256': h220, 'c217_sha256': h217,
            'fuzz': fuzz, 'malformed': malformed, 'matrix': matrix, 'multi3': multi3,
            'scope': 'Finite source mutation diagnostics, malformed manifest/lock rejections, GCC and Clang native plus freestanding wasm32 O0/O2 in Node on recorded host. No Windows/macOS, all-input robustness, arbitrary resource bounds, or full Wasm language guarantee.'}


def main() -> None:
    report = run()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(0 if report['proved'] else 1)


if __name__ == '__main__':
    main()
