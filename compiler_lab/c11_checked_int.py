"""Portable C11 guards for signed Int64 arithmetic, before evaluation."""


def checked_arithmetic(op: str, result: str, a: str, b: str) -> list[str]:
    conditions = {
        'add': f'({b} > 0 && {a} > INT64_MAX - {b}) || ({b} < 0 && {a} < INT64_MIN - {b})',
        'sub': f'({b} > 0 && {a} < INT64_MIN + {b}) || ({b} < 0 && {a} > INT64_MAX + {b})',
        'mul': f'({a} > 0 && (({b} > 0 && {a} > INT64_MAX / {b}) || ({b} < 0 && {b} < INT64_MIN / {a}))) || ({a} < 0 && (({b} > 0 && {a} < INT64_MIN / {b}) || ({b} < 0 && {a} < INT64_MAX / {b})))',
    }
    sym = {'add': '+', 'sub': '-', 'mul': '*'}[op]
    return [f'  if ({conditions[op]}) {{ fprintf(stderr, "INT64_OVERFLOW\\n"); abort(); }}',
            f'  {result} = {a} {sym} {b};']


def checked_division(op: str, result: str, a: str, b: str) -> list[str]:
    """REV90: truncating Int64 / and % (C11/Rust rounding). Division by zero traps DIV_ZERO;
    INT64_MIN / -1 and INT64_MIN % -1 trap INT64_OVERFLOW (as Rust), never C undefined behaviour."""
    sym = {'div': '/', 'rem': '%'}[op]
    return [f'  if ({b} == 0) {{ fprintf(stderr, "DIV_ZERO\\n"); abort(); }}',
            f'  if ({a} == INT64_MIN && {b} == -1) {{ fprintf(stderr, "INT64_OVERFLOW\\n"); abort(); }}',
            f'  {result} = {a} {sym} {b};']


BITWISE_C = {'band': '&', 'bor': '|', 'bxor': '^'}


def checked_shift(op: str, result: str, a: str, b: str) -> list[str]:
    """REV90: shift amount must be 0..63 (else SHIFT_RANGE trap, as Rust). << wraps bits like Rust
    (through uint64_t, no C UB for negatives); >> is arithmetic, written portably."""
    guard = f'  if ({b} < 0 || {b} > 63) {{ fprintf(stderr, "SHIFT_RANGE\\n"); abort(); }}'
    if op == 'shl':
        body = f'  {result} = (int64_t)((uint64_t){a} << {b});'
    else:
        body = f'  {result} = ({a} >= 0) ? ({a} >> {b}) : ~((~{a}) >> {b});'
    return [guard, body]
INT_BINARY_OPS = {'add', 'sub', 'mul', 'div', 'rem', 'band', 'bor', 'bxor', 'shl', 'shr'}


def validate_int64(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not -(1 << 63) <= value < (1 << 63):
        raise ValueError(f"Int literal outside signed Int64: {value!r}")
    return value


def c11_int_literal(value: int) -> str:
    v = validate_int64(value)
    if v == -(1 << 63):
        return "INT64_MIN"
    return f"INT64_C({v})" if v >= 0 else f"(-INT64_C({abs(v)}))"


def eval_checked_int64(op: str, a: int, b: int) -> int:
    """Evaluate signed Int64 arithmetic with the same trap boundary as native C11."""
    if op == "add":
        result = a + b
    elif op == "sub":
        result = a - b
    elif op == "mul":
        result = a * b
    elif op in ("div", "rem"):
        if b == 0:
            raise ZeroDivisionError("DIV_ZERO")
        if a == -(1 << 63) and b == -1:
            raise OverflowError("INT64_OVERFLOW")
        q = abs(a) // abs(b)
        q = q if (a < 0) == (b < 0) else -q          # truncate toward zero, like C11
        result = q if op == "div" else a - b * q
    elif op == "band":
        return a & b
    elif op == "bor":
        return a | b
    elif op == "bxor":
        return a ^ b
    elif op in ("shl", "shr"):
        if b < 0 or b > 63:
            raise OverflowError("SHIFT_RANGE")
        if op == "shr":
            return a >> b
        v = (a << b) & ((1 << 64) - 1)
        return v - (1 << 64) if v >= (1 << 63) else v
    else:
        raise ValueError(f"unknown Int64 arithmetic operator: {op}")
    if not -(1 << 63) <= result < (1 << 63):
        raise OverflowError("INT64_OVERFLOW")
    return result


def validate_int64_argument(value: int) -> int:
    """Reject non-Int or out-of-range values at executable Int parameter boundaries."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("Int argument must be an integer")
    if not -(1 << 63) <= value < (1 << 63):
        raise OverflowError("INT64_OVERFLOW")
    return value
