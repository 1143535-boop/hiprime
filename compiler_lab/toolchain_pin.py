"""PCR2-06E: explicit local C11 toolchain identity, independent of the cache.

This is opt-in identity verification, not a hermetic-build claim or a trust
signature.  The native compiler executable and --version/-dumpmachine must
remain the same between capture and use.
"""
from __future__ import annotations

import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .package_build import PackageError, _compiler_identity, _hash, _json_bytes, _publish

TOOLCHAIN_PIN_SCHEMA = "PRIME_NATIVE_C11_TOOLCHAIN_PIN_R1"
C11_OBJECT_FLAGS = ["-std=c11", "-O0", "-Wall", "-Wextra"]


def _probe(selected: str, argument: str) -> str:
    try:
        proc = subprocess.run([selected, argument], text=True, capture_output=True,
                              timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PackageError("toolchain_probe_failed", f"compiler {argument} probe failed: {exc}") from exc
    if proc.returncode != 0:
        raise PackageError("toolchain_probe_failed", f"compiler {argument} returned {proc.returncode}: {proc.stderr.strip()[:500]}")
    value = proc.stdout.strip()
    if not value or len(value) > 16384:
        raise PackageError("toolchain_probe_failed", f"compiler {argument} returned an empty or oversized result")
    return value


def native_toolchain_identity(compiler: str) -> dict[str, Any]:
    """Capture the actually resolved compiler binary plus observable toolchain fields."""
    if not compiler:
        raise PackageError("toolchain_requires_compiler", "explicit --compiler is required for toolchain pinning")
    selected, binary = _compiler_identity(compiler)
    return {
        "schema": TOOLCHAIN_PIN_SCHEMA,
        "compiler": binary,
        "version": _probe(selected, "--version"),
        "target": _probe(selected, "-dumpmachine"),
        "platform": sys.platform,
        "machine": platform.machine(),
        "compile_flags": list(C11_OBJECT_FLAGS),
    }


def write_native_toolchain_pin(compiler: str, destination: Path) -> dict[str, Any]:
    """Atomically save a canonical local compiler profile without compiling sources."""
    try:
        identity = native_toolchain_identity(compiler)
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".prime-toolchain-", dir=str(destination.parent)) as directory:
            staged = Path(directory) / "pin.json"
            staged.write_text(json.dumps(identity, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            _publish(staged, destination)
        return {"ok": True, "schema": TOOLCHAIN_PIN_SCHEMA, "pin": str(destination),
                "identity_sha256": _hash(_json_bytes(identity)), "identity": identity}
    except PackageError as exc:
        return {"ok": False, "error": exc.code, "message": str(exc)}
    except OSError as exc:
        return {"ok": False, "error": "package_io_error", "message": str(exc)}


def verify_native_toolchain_pin(compiler: str | None, pin_file: Path) -> str:
    """Return captured profile digest; reject any drift before object reuse/link."""
    if not compiler:
        raise PackageError("toolchain_requires_compiler", "--toolchain-pin requires explicit --compiler")
    try:
        raw = Path(pin_file).read_bytes()
        if len(raw) > 65536:
            raise PackageError("invalid_toolchain_pin", "toolchain pin is oversized")
        captured = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PackageError("invalid_toolchain_pin", f"cannot read toolchain pin: {exc}") from exc
    if not isinstance(captured, dict) or captured.get("schema") != TOOLCHAIN_PIN_SCHEMA:
        raise PackageError("invalid_toolchain_pin", f"expected schema {TOOLCHAIN_PIN_SCHEMA}")
    expected_keys = {"schema", "compiler", "version", "target", "platform", "machine", "compile_flags"}
    if set(captured) != expected_keys or not isinstance(captured.get("compiler"), dict):
        raise PackageError("invalid_toolchain_pin", "toolchain pin has unexpected or missing fields")
    if set(captured["compiler"]) != {"path", "sha256"}:
        raise PackageError("invalid_toolchain_pin", "toolchain compiler fields are invalid")
    if any(not isinstance(captured[k], str) or not captured[k]
           for k in ("version", "target", "platform", "machine")) or not isinstance(captured["compile_flags"], list):
        raise PackageError("invalid_toolchain_pin", "toolchain pin field types are invalid")
    if any(not isinstance(v, str) or not v for v in captured["compiler"].values()):
        raise PackageError("invalid_toolchain_pin", "toolchain binary identity is invalid")
    current = native_toolchain_identity(compiler)
    changed = [key for key in ("compiler", "version", "target", "platform", "machine", "compile_flags")
               if current[key] != captured[key]]
    if changed:
        raise PackageError("toolchain_drift", "pinned toolchain differs: " + ", ".join(changed))
    return _hash(_json_bytes(captured))
