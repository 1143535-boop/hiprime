"""Exact host-side finite arithmetic, not an implementation of unpublished research formulas."""
from __future__ import annotations

from fractions import Fraction
from typing import Sequence

MAX_DIMENSION = 12
MAX_COEFFICIENT = 10**18
MAX_BASE = 10**9
MAX_HEIGHT = 10**9
MAX_DIGITS = 64


def _integer(value: object, name: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{name} must be an integer in [{low}, {high}]')
    return value


def _values(values: Sequence[int]) -> list[int]:
    if not isinstance(values, (list, tuple)):
        raise ValueError('values must be a list or tuple of integers')
    n = len(values)
    if not 1 <= n <= (1 << MAX_DIMENSION) or n & (n - 1):
        raise ValueError('length must be a power of two, at most 4096')
    return [_integer(x, 'coefficient', -MAX_COEFFICIENT, MAX_COEFFICIENT) for x in values]


def _transform(values: Sequence[int], kind: str) -> list[int]:
    out = _values(values)
    step = 1
    while step < len(out):
        for start in range(0, len(out), 2 * step):
            for i in range(start, start + step):
                j = i + step
                if kind == 'mobius':
                    out[j] -= out[i]
                elif kind == 'zeta':
                    out[j] += out[i]
                else:
                    a, b = out[i], out[j]
                    out[i], out[j] = a + b, a - b
        step *= 2
    return out


def mobius(values: Sequence[int]) -> list[int]:
    """Boolean-lattice subset Möbius transform in bitmask order."""
    return _transform(values, 'mobius')


def zeta(values: Sequence[int]) -> list[int]:
    return _transform(values, 'zeta')


def walsh(values: Sequence[int]) -> list[int]:
    """Unnormalized Walsh-Hadamard transform: (-1)^popcount(s & x)."""
    return _transform(values, 'walsh')


def banzhaf(values: Sequence[int]) -> list[Fraction]:
    """Signed average marginal, not normalized voting-power shares."""
    out = _values(values)
    spectrum = walsh(out)
    return [Fraction(-2 * spectrum[1 << i], len(out))
            for i in range(len(out).bit_length() - 1)]


def neighbors(dimension: int, vertex: int, deleted: Sequence[int] = ()) -> list[int]:
    n = _integer(dimension, 'dimension', 0, MAX_DIMENSION)
    v = _integer(vertex, 'vertex', 0, (1 << n) - 1)
    if not isinstance(deleted, (list, tuple)) or len(deleted) > (1 << n):
        raise ValueError('invalid deleted vertex list')
    excluded = {_integer(x, 'deleted vertex', 0, (1 << n) - 1) for x in deleted}
    if len(excluded) != len(deleted) or v in excluded:
        raise ValueError('duplicate deletion or deleted source vertex')
    return [v ^ (1 << i) for i in range(n) if v ^ (1 << i) not in excluded]


def adjacency(values: Sequence[int]) -> list[int]:
    out = _values(values)
    n = len(out).bit_length() - 1
    return [sum(out[x ^ (1 << i)] for i in range(n)) for x in range(len(out))]


def laplacian(values: Sequence[int]) -> list[int]:
    out = _values(values)
    n = len(out).bit_length() - 1
    return [n * x - y for x, y in zip(out, adjacency(out))]


def _capped_tower(base: int, height: int, cap: int) -> int:
    """min(T_h, cap), without constructing a tower above cap."""
    if cap <= 1:
        return cap
    if height == 0:
        return 1
    threshold, power = 0, 1
    while power < cap:
        power *= base
        threshold += 1
    exponent = _capped_tower(base, height - 1, threshold)
    return cap if exponent >= threshold else base**exponent


def _phi_decimal_chain(modulus: int) -> int:
    # Every modulus in the totient chain of 10**digits has only factors 2,5.
    result = modulus
    for p in (2, 5):
        if modulus % p == 0:
            result = result // p * (p - 1)
    return result


def _tower_mod(base: int, height: int, modulus: int) -> int:
    if modulus == 1:
        return 0
    if height == 0:
        return 1 % modulus
    phi = _phi_decimal_chain(modulus)
    exponent = _capped_tower(base, height - 1, phi)
    if exponent == phi:
        exponent = _tower_mod(base, height - 1, phi) + phi
    # For exponent >= phi, this lifting is valid also for non-units:
    # on each prime power, either Euler applies or both powers vanish.
    return pow(base, exponent, modulus)


def tetration_mod10(base: int, height: int, digits: int) -> int:
    """T_0=1, T_(h+1)=base**T_h; exact residue mod 10**digits."""
    a = _integer(base, 'base', 2, MAX_BASE)
    h = _integer(height, 'height', 0, MAX_HEIGHT)
    d = _integer(digits, 'digits', 1, MAX_DIGITS)
    return _tower_mod(a, h, 10**d)


def matching_suffix(base: int, height: int, digits: int) -> dict:
    """Compare T_h and T_(h+1); equality at cap is a lower bound only."""
    a = _integer(base, 'base', 2, MAX_BASE)
    h = _integer(height, 'height', 0, MAX_HEIGHT - 1)
    d = _integer(digits, 'digits', 1, MAX_DIGITS)
    x, y = tetration_mod10(a, h, d), tetration_mod10(a, h + 1, d)
    delta = (y - x) % (10**d)
    count = 0
    while count < d and delta % 10 == 0:
        delta //= 10
        count += 1
    return {'base': a, 'height': h, 'digits': d, 'left': str(x).zfill(d),
            'right': str(y).zfill(d), 'matching_digits': count,
            'at_least': count == d, 'scope': 'consecutive tower suffix only'}


def execute(request: dict) -> dict:
    """Strict host-tool request; integer results stay exact, fractions encoded explicitly."""
    if type(request) is not dict or type(request.get('op')) is not str:
        raise ValueError('request must contain string op')
    op = request['op']
    operations = {'mobius': mobius, 'zeta': zeta, 'walsh': walsh,
                  'banzhaf': banzhaf, 'adjacency': adjacency, 'laplacian': laplacian}
    if op in operations and set(request) == {'op', 'values'}:
        result = operations[op](request['values'])
        if op == 'banzhaf':
            result = [{'numerator': x.numerator, 'denominator': x.denominator} for x in result]
    elif op == 'neighbors' and set(request) in ({'op', 'dimension', 'vertex'}, {'op', 'dimension', 'vertex', 'deleted'}):
        result = neighbors(request['dimension'], request['vertex'], request.get('deleted', []))
    elif op in {'tetration_mod10', 'matching_suffix'} and set(request) == {'op', 'base', 'height', 'digits'}:
        args = (request['base'], request['height'], request['digits'])
        result = str(tetration_mod10(*args)).zfill(request['digits']) if op == 'tetration_mod10' else matching_suffix(*args)
    elif op == 'punctured_cube' and set(request) == {'op', 'dimension'}:
        from .punctured_cube import spectrum
        result = spectrum(request['dimension'])
    elif op == 'radix_stability' and set(request) == {'op', 'base', 'height', 'radix'}:
        from .tetration_stable import radix_stability
        result = radix_stability(request['base'], request['height'], request['radix'])
    elif op == 'decimal_stability' and set(request) in ({'op', 'base', 'height'}, {'op', 'base', 'height', 'cap'}):
        from .tetration_stable import decimal_stability
        result = decimal_stability(request['base'], request['height'], request.get('cap', 10**9))
    elif op == 'stable_digits' and set(request) == {'op', 'base', 'height'}:
        from .tetration_stable import stable_digits
        result = stable_digits(request['base'], request['height'])
    elif op == 'stabilization' and set(request) == {'op', 'base'}:
        from .tetration_stable import stabilization
        result = stabilization(request['base'])
    else:
        raise ValueError('unknown operation or incorrect request fields')
    return {'schema': 'PRIME_RESEARCH_MATH_R1', 'ok': True, 'op': op, 'result': result}


def request_file(path) -> dict:
    import json
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f'duplicate JSON key: {key}')
            result[key] = value
        return result
    try:
        with path.open('rb') as stream:
            data = stream.read(262145)
        if len(data) > 262144:
            raise ValueError('request exceeds 262144 bytes')
        return execute(json.loads(data, object_pairs_hook=unique))
    except (OSError, ValueError, RecursionError) as exc:
        return {'schema': 'PRIME_RESEARCH_MATH_R1', 'ok': False, 'diagnostic': str(exc)}
