"""PCR2-06F: local source/package/native toolchain/backend lockfile for Prime.

The lockfile is opt-in and reproducible within a trusted local environment;
it is not a signed supply-chain attestation or a hermetic native build.
"""
from __future__ import annotations

import json
import platform
import sys
import tempfile
from pathlib import Path
from typing import Any

from .package_build import (
    PackageError, PackageGraph, _backend_identity, _hash, _json_bytes,
    _publish, resolve_local_package,
)
from .toolchain_pin import native_toolchain_identity

PACKAGE_LOCK_SCHEMA = "PRIME_LOCAL_PACKAGE_LOCK_R1"


def _profile(graph: PackageGraph, manifest: Path, compiler: str) -> dict[str, Any]:
    if not compiler:
        raise PackageError("lockfile_requires_compiler", "--lockfile requires explicit --compiler")
    return {
        "schema": PACKAGE_LOCK_SCHEMA,
        "package": {
            "entry": graph.entry,
            "manifest_sha256": _hash(Path(manifest).read_bytes()),
            "modules": list(graph.order),
            "module_paths": {name: graph.paths[name] for name in sorted(graph.paths)},
            "imports": {name: list(graph.imports[name]) for name in sorted(graph.imports)},
            "source_sha256": {name: graph.hashes[name] for name in sorted(graph.hashes)},
        },
        "native_c11_toolchain": native_toolchain_identity(compiler),
        "compiler_lab_backend_sha256": _backend_identity(),
        "python": sys.version,
        "host": {"system": platform.system(), "machine": platform.machine()},
    }


def create_local_package_lock(manifest: Path, destination: Path, *, compiler: str) -> dict[str, Any]:
    """Atomically create an explicit local lockfile without compiling a program."""
    try:
        manifest = Path(manifest)
        graph = resolve_local_package(manifest)
        from .output_paths import output_error
        conflict = output_error((("destination", destination),),
                                [("manifest", manifest)] + [(name, graph.root / path) for name, path in graph.paths.items()])
        if conflict is not None:
            return conflict
        identity = _profile(graph, manifest, compiler)
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".prime-lock-", dir=str(destination.parent)) as work:
            staged = Path(work) / "package-lock.json"
            staged.write_text(json.dumps(identity, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
            _publish(staged, destination)
        return {"ok": True, "schema": PACKAGE_LOCK_SCHEMA, "lockfile": str(destination),
                "lockfile_sha256": _hash(_json_bytes(identity)), "modules": list(graph.order)}
    except PackageError as exc:
        return {"ok": False, "error": exc.code, "message": str(exc)}
    except OSError as exc:
        return {"ok": False, "error": "package_io_error", "message": str(exc)}


def verify_local_package_lock(graph: PackageGraph, manifest: Path,
                              compiler: str | None, lockfile: Path) -> str:
    """Reject manifest/source/toolchain/backend drift before compilation/cache/link."""
    if not compiler:
        raise PackageError("lockfile_requires_compiler", "--lockfile requires explicit --compiler")
    try:
        raw = Path(lockfile).read_bytes()
        if len(raw) > 1024 * 1024:
            raise PackageError("invalid_package_lock", "local package lockfile exceeds 1 MiB")
        baseline = json.loads(raw.decode("utf-8"))
    except PackageError:
        raise
    except (OSError, ValueError, RecursionError) as exc:
        raise PackageError("invalid_package_lock", f"cannot read local package lockfile: {exc}") from exc
    if not isinstance(baseline, dict) or baseline.get("schema") != PACKAGE_LOCK_SCHEMA:
        raise PackageError("invalid_package_lock", f"expected schema {PACKAGE_LOCK_SCHEMA}")
    required = {"schema", "package", "native_c11_toolchain", "compiler_lab_backend_sha256", "python", "host"}
    if set(baseline) != required or not isinstance(baseline.get("package"), dict):
        raise PackageError("invalid_package_lock", "local package lockfile has missing or unexpected fields")
    expected = _profile(graph, Path(manifest), compiler)
    changed: list[str] = []
    for key in ("package", "native_c11_toolchain", "compiler_lab_backend_sha256", "python", "host"):
        if baseline[key] != expected[key]:
            if key == "package" and isinstance(baseline[key], dict):
                changed.extend("package." + field for field in sorted(set(baseline[key]) | set(expected[key]))
                               if baseline[key].get(field) != expected[key].get(field))
            else:
                changed.append(key)
    if changed:
        raise PackageError("package_lock_drift", "local package lock differs: " + ", ".join(changed))
    return _hash(_json_bytes(baseline))
