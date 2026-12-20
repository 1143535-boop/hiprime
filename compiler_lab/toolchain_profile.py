"""Opt-in R2 observation of native toolchain dependencies; not a hermetic pin."""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

from .canon import sha256_file
from .package_build import PackageError
from .toolchain_pin import native_toolchain_identity, _probe

SCHEMA = 'PRIME_NATIVE_C11_TOOLCHAIN_PROFILE_R2'
PROGRAMS = ('as', 'ld', 'cc1', 'collect2')
FILES = ('crt1.o', 'Scrt1.o', 'crti.o', 'crtn.o', 'libgcc.a', 'libc.so', 'libgcc_s.so.1')
ENVIRONMENT = ('PATH', 'COMPILER_PATH', 'LIBRARY_PATH', 'CPATH', 'C_INCLUDE_PATH', 'GCC_EXEC_PREFIX', 'SDKROOT', 'LD_LIBRARY_PATH', 'LD_PRELOAD', 'SOURCE_DATE_EPOCH')


def native_toolchain_profile(compiler: str) -> dict[str, Any]:
    """Hash driver-reported files and programs, explicitly recording missing probes."""
    base = native_toolchain_identity(compiler)
    selected = base['compiler']['path']
    dependencies = {}
    unresolved = []
    for kind, names in (('prog', PROGRAMS), ('file', FILES)):
        for name in names:
            key = f'{kind}:{name}'
            try:
                reported = _probe(selected, f'-print-{kind}-name={name}')
                candidate = Path(reported)
                if kind == 'prog' and not candidate.is_absolute():
                    found = shutil.which(reported)
                    if not found:
                        raise FileNotFoundError(reported)
                    candidate = Path(found)
                if not candidate.is_absolute():
                    raise FileNotFoundError(reported)
                path = candidate.resolve(strict=True)
                if not path.is_file():
                    raise FileNotFoundError(str(path))
                dependencies[key] = {'path': str(path), 'sha256': sha256_file(path)}
            except (PackageError, OSError, ValueError, RuntimeError):
                unresolved.append(key)
    return {'schema': SCHEMA, 'base': base, 'dependencies': dependencies,
            'unresolved': unresolved, 'environment': {k: os.environ.get(k) for k in ENVIRONMENT},
            'coverage': 'PARTIAL', 'uncovered': ['transitive libraries', 'headers', 'plugins', 'driver-selected alternatives']}


def verify_native_toolchain_profile(compiler: str, captured: dict[str, Any]) -> dict[str, Any]:
    """Compare a trusted saved profile against fresh observations, not authenticity."""
    if not isinstance(captured, dict) or captured.get('schema') != SCHEMA:
        raise PackageError('invalid_toolchain_profile', 'expected R2 profile')
    current = native_toolchain_profile(compiler)
    if current != captured:
        raise PackageError('toolchain_drift', 'observed R2 profile differs')
    return current
