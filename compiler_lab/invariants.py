"""Mandatory invariant checks, independent of Python optimization flags."""
def require(condition, message=None):
    if not condition:
        if message is None:
            raise AssertionError
        raise AssertionError(message())
