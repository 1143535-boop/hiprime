"""PCR2-06C: deterministic scalar C11 public header/ABI manifest contract.

This describes the *existing* opt-in scalar module-object interface.  It does
not promise stable binary ABI across C compilers, operating systems or targets.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from . import own_language_program as program
from .package_build import PackageError, _hash, _publish

ABI_SCHEMA = "PRIME_SCALAR_C11_PUBLIC_ABI_R1"


def make_abi_bundle(report: program.ProgramReport, order: tuple[str, ...],
                    public_abi: dict[str, str]) -> tuple[dict[str, Any], dict[str, str]]:
    """Derive public ABI and C11 headers from validated compiler signatures."""
    if report.artifact is None:
        raise PackageError("abi_unavailable", "compiled program artifact is absent")
    modules: dict[str, Any] = {}
    headers: dict[str, str] = {}
    symbols: dict[str, str] = {}
    for module in order:
        exports = []
        for canonical, sig in sorted(report.artifact.signature_manifest.items()):
            if sig.get("module") != module or not sig.get("exported"):
                continue
            symbol = program._mangle(canonical)
            if symbol in symbols and symbols[symbol] != canonical:
                raise PackageError("abi_symbol_collision", f"{symbols[symbol]} and {canonical} map to {symbol}")
            symbols[symbol] = canonical
            exports.append({
                "canonical": canonical,
                "symbol": symbol,
                "params": [{"type": p["type"], "mode": p.get("mode", "read")} for p in sig["params"]],
                "return_type": sig["return_type"],
                "effects": list(sig.get("effects", [])),
                "capabilities": list(sig.get("capabilities", [])),
                "domain": sig.get("domain"),
            })
        guard = "PRIME_SCALAR_C11_ABI_" + _hash(module.encode("utf-8"))[:20].upper()
        lines = [f"#ifndef {guard}", f"#define {guard}", "#include <stdint.h>",
                 '_Static_assert(sizeof(int64_t) == 8, "64-bit Int required");']
        for row in exports:
            params = ", ".join(program._ctype(p["type"]) for p in row["params"]) or "void"
            lines.append(f"extern {program._ctype(row['return_type'])} {row['symbol']}({params});")
        lines.append(f"#endif /* {guard} */")
        header = "\n".join(lines) + "\n"
        headers[module] = header
        modules[module] = {
            "public_abi_sha256": public_abi[module],
            "header_sha256": _hash(header.encode("utf-8")),
            "exports": exports,
        }
    return {"schema": ABI_SCHEMA, "modules": modules}, headers


def check_baseline_compatibility(baseline: Path, current: dict[str, Any]) -> list[str]:
    """Reject removed or signature-changed exports; additive exports are allowed.

    This is exact signature/source-symbol compatibility on the finite C11 scalar
    interface, not a C-ABI cross-platform or semantic-versioning guarantee.
    """
    try:
        old = json.loads(Path(baseline).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PackageError("abi_baseline_invalid", f"cannot read baseline: {exc}") from exc
    if not isinstance(old, dict) or old.get("schema") != ABI_SCHEMA or not isinstance(old.get("modules"), dict):
        raise PackageError("abi_baseline_invalid", f"baseline must use {ABI_SCHEMA}")
    issues: list[str] = []
    for name, old_module in sorted(old["modules"].items()):
        if not isinstance(name, str) or not isinstance(old_module, dict) or not isinstance(old_module.get("exports"), list):
            raise PackageError("abi_baseline_invalid", f"malformed module ABI for {name}")
        if name not in current["modules"]:
            issues.append(f"removed module {name}")
            continue
        old_exports: dict[str, Any] = {}
        for row in old_module["exports"]:
            if (not isinstance(row, dict) or not isinstance(row.get("canonical"), str)
                    or not isinstance(row.get("symbol"), str) or not isinstance(row.get("params"), list)
                    or not isinstance(row.get("return_type"), str)
                    or not isinstance(row.get("effects"), list) or not isinstance(row.get("capabilities"), list)
                    or not isinstance(row.get("domain"), str)
                    or any(not isinstance(p, dict) or not isinstance(p.get("type"), str)
                           or not isinstance(p.get("mode"), str) for p in row["params"])):
                raise PackageError("abi_baseline_invalid", f"malformed export in {name}")
            if row["canonical"] in old_exports:
                raise PackageError("abi_baseline_invalid", f"duplicate export in {name}: {row['canonical']}")
            old_exports[row["canonical"]] = row
        new_exports = {row["canonical"]: row for row in current["modules"][name]["exports"]}
        for canonical, old_row in sorted(old_exports.items()):
            if canonical not in new_exports:
                issues.append(f"removed export {canonical}")
            elif old_row != new_exports[canonical]:
                issues.append(f"changed signature {canonical}")
    return issues


def publish_abi_bundle(folder: Path, bundle: dict[str, Any], headers: dict[str, str]) -> None:
    """Write portable descriptor and C11 headers only after successful native link."""
    folder = Path(folder)
    for name, header in sorted(headers.items()):
        # Package module names are validated identifier.dotted.identifier paths.
        dest = folder / "modules" / f"{name}.h"
        with tempfile.TemporaryDirectory(prefix="prime-abi-") as temp:
            candidate = Path(temp) / "header.h"
            candidate.write_text(header, encoding="utf-8")
            _publish(candidate, dest)
    with tempfile.TemporaryDirectory(prefix="prime-abi-") as temp:
        candidate = Path(temp) / "prime-abi.json"
        candidate.write_text(json.dumps(bundle, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        _publish(candidate, folder / "prime-abi.json")
