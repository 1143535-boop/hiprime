"""Replay a finite translation report against external source and contract.

The original binary is not retained by translation_validation. Replay checks
fresh native execution, not authenticity or reproducibility of an old binary.
"""
from . import translation_validation as tv, proof_kernel as kernel

FIELDS = ('schema', 'status', 'proved', 'source_sha256', 'contract_sha256',
          'certificate_sha256', 'plan_sha256', 'semantic_ir_sha256', 'cfg_sha256',
          'c11_sha256', 'total_cases', 'visited_cases', 'admitted_cases',
          'verified_cases', 'toolchain')


def replay_translation(sources, contract, saved_report, compiler=None, certificate=None):
    """Never accept a saved status without executing the finite verifier again."""
    result = {'status': 'BLOCKED', 'proved': False, 'diagnostic': None}
    try:
        if not isinstance(saved_report, dict) or saved_report.get('proved') is not True:
            raise ValueError('missing successful saved report')
        if any(k not in saved_report for k in FIELDS):
            raise ValueError('incomplete saved report')
        fresh = tv.verify_translation(sources, contract, compiler, certificate)
        result['fresh_report'] = fresh
        if fresh.get('proved') is not True:
            raise ValueError('fresh verification failed: ' + str(fresh.get('diagnostic')))
        mismatches = [k for k in FIELDS if kernel.digest(saved_report[k]) != kernel.digest(fresh[k])]
        if mismatches:
            raise ValueError('report mismatch: ' + ', '.join(mismatches))
        result.update(status='PROVED', proved=True,
                      scope='fresh finite replay; original binary identity not certified',
                      binary_hash_equal=saved_report.get('binary_sha256') == fresh['binary_sha256'])
    except (ValueError, TypeError, KeyError, RuntimeError, OSError) as exc:
        result['diagnostic'] = str(exc)
    return result


def replay_binary(sources, contract, saved_report, binary_path, compiler=None, certificate=None):
    """Check supplied bytes against a fresh finite replay; never execute them."""
    result = replay_translation(sources, contract, saved_report, compiler, certificate)
    if not result['proved']:
        return result
    try:
        if not result['binary_hash_equal']:
            raise ValueError('saved binary digest differs from fresh build')
        if tv.sha_file(binary_path) != result['fresh_report']['binary_sha256']:
            raise ValueError('supplied binary digest differs from fresh build')
        result['scope'] = 'finite replay and supplied binary byte identity; not publisher authentication'
    except (ValueError, TypeError, OSError) as exc:
        result.update(status='BLOCKED', proved=False, diagnostic=str(exc))
    return result
