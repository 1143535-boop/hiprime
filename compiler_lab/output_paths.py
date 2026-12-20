"""Preflight for explicitly declared filesystem input/output paths.

This checks path aliases, not concurrent filesystem changes. In-memory source
names are diagnostic labels and must not be passed as filesystem inputs.
"""
from pathlib import Path


def paths_alias(left: Path, right: Path) -> bool:
    left, right = Path(left), Path(right)
    if left.resolve() == right.resolve():
        return True
    try:
        return left.samefile(right)
    except FileNotFoundError:
        return False


def output_conflict(outputs, inputs=()):
    """Return the first conflicting pair of labels, or None."""
    outputs = [(name, Path(path)) for name, path in outputs if path is not None]
    inputs = [(name, Path(path)) for name, path in inputs if path is not None]
    for i, (name, path) in enumerate(outputs):
        for other_name, other in outputs[i + 1:]:
            if paths_alias(path, other):
                return ('conflicting_output_paths', [name, other_name])
    for name, path in outputs:
        for input_name, input_path in inputs:
            if paths_alias(path, input_path):
                return ('conflicting_input_output_paths', [name, input_name])
    return None


def output_error(outputs, inputs=()):
    conflict = output_conflict(outputs, inputs)
    if conflict is not None:
        error, options = conflict
        return {'ok': False, 'error': error, 'options': options}
    return None
