"""PCR2-06A: deterministic local package graph and whole-program C11 cache.

This additive API delegates compilation to the unmodified own-language backend.
The cache is deliberately whole-program; per-module .o caching belongs to 06B.
Concurrent writers are not supported by this finite 06A contract.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .own_language import parse_own_syntax
from .own_language_program import available_program_compilers, build_own_program_executable

PACKAGE_SCHEMA = "PRIME_LOCAL_PACKAGE_R1"
CACHE_SCHEMA = "PRIME_WHOLE_PROGRAM_CACHE_R1"
_MODULE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*\Z")


class PackageError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class PackageGraph:
    root: Path
    entry: str
    paths: dict[str, str]
    imports: dict[str, tuple[str, ...]]
    order: tuple[str, ...]
    sources: dict[str, str]
    hashes: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry": self.entry,
            "modules": list(self.order),
            "imports": {k: list(self.imports[k]) for k in sorted(self.imports)},
            "paths": {k: self.paths[k] for k in sorted(self.paths)},
            "source_sha256": {k: self.hashes[k] for k in sorted(self.hashes)},
        }


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _read_package_file(file: Path, root: Path) -> tuple[str, str]:
    if file.is_absolute() or not file.parts or any(p in ("", ".", "..") for p in file.parts):
        raise PackageError("invalid_source_path", f"source path must be relative: {file}")
    resolved = (root / file).resolve()
    if not resolved.is_relative_to(root):
        raise PackageError("source_outside_package", f"source path escapes package: {file}")
    if not resolved.is_file():
        raise PackageError("missing_source", f"source file not found: {file}")
    raw = resolved.read_bytes()
    try:
        return raw.decode("utf-8"), _hash(raw)
    except UnicodeError as exc:
        raise PackageError("invalid_source_encoding", f"source is not UTF-8: {file}") from exc


def resolve_local_package(manifest: Path) -> PackageGraph:
    """Read and validate a package; return a sorted dependency-first DAG."""
    manifest = Path(manifest).resolve()
    root = manifest.parent
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        raise PackageError("invalid_manifest", f"cannot read package manifest: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != PACKAGE_SCHEMA:
        raise PackageError("invalid_manifest", f"expected schema {PACKAGE_SCHEMA}")
    entry = data.get("entry")
    paths = data.get("modules")
    if not isinstance(entry, str) or not _MODULE_NAME.fullmatch(entry):
        raise PackageError("invalid_manifest", "entry must be a qualified function name")
    if not isinstance(paths, dict) or not paths:
        raise PackageError("invalid_manifest", "modules must be a nonempty module-name to relative-path object")
    if any(not isinstance(m, str) or not _MODULE_NAME.fullmatch(m) or not isinstance(p, str) or not p for m, p in paths.items()):
        raise PackageError("invalid_manifest", "invalid module name or source path")
    if entry.rsplit(".", 1)[0] not in paths or "." not in entry:
        raise PackageError("missing_entry_module", f"entry module missing from package: {entry}")
    sources: dict[str, str] = {}
    hashes: dict[str, str] = {}
    imports: dict[str, tuple[str, ...]] = {}
    normalized: dict[str, str] = {}
    used_files: set[Path] = set()
    for module in sorted(paths):
        if "\x00" in paths[module]:
            raise PackageError("invalid_source_path", f"source path contains NUL: {module}")
        filename = Path(paths[module])
        resolved = (root / filename).resolve()
        if resolved in used_files:
            raise PackageError("duplicate_source", f"source reused by multiple modules: {filename}")
        source, digest = _read_package_file(filename, root)
        used_files.add(resolved)
        ast, diagnostics = parse_own_syntax(source, filename.as_posix())
        if diagnostics or ast is None:
            info = "; ".join(f"{d.code}: {d.message}" for d in diagnostics)
            raise PackageError("source_parse_error", f"{filename}: {info or 'syntax error'}")
        if ast.name != module:
            raise PackageError("module_name_mismatch", f"{filename}: module {ast.name!r} does not match {module!r}")
        sources[module] = source
        hashes[module] = digest
        imports[module] = tuple(sorted(set(ast.imports)))
        normalized[module] = filename.as_posix()
    for module, dependencies in sorted(imports.items()):
        for dependency in dependencies:
            if dependency not in paths:
                raise PackageError("missing_import", f"{module} imports missing module {dependency}")
    state: dict[str, int] = {}
    order: list[str] = []
    stack: list[str] = []

    def visit(module: str) -> None:
        if state.get(module) == 2:
            return
        if state.get(module) == 1:
            cycle = stack[stack.index(module):] + [module]
            raise PackageError("import_cycle", " -> ".join(cycle))
        state[module] = 1
        stack.append(module)
        for dependency in imports[module]:
            visit(dependency)
        stack.pop()
        state[module] = 2
        order.append(module)

    for module in sorted(paths):
        visit(module)
    return PackageGraph(root, entry, normalized, imports, tuple(order), sources, hashes)


def _compiler_identity(compiler: str | None) -> tuple[str, dict[str, str]]:
    selected = compiler or next(iter(available_program_compilers(1)), None)
    if not selected:
        raise PackageError("no_c_compiler", "no C compiler available")
    resolved = shutil.which(selected)
    if not resolved:
        raise PackageError("no_c_compiler", f"compiler not found: {selected}")
    path = Path(resolved).resolve()
    try:
        digest = _hash(path.read_bytes())
    except OSError as exc:
        raise PackageError("compiler_unreadable", str(exc)) from exc
    return str(path), {"path": str(path), "sha256": digest}


def _backend_identity() -> str:
    """Invalidate the cache if any compiler_lab Python implementation changes."""
    root = Path(__file__).resolve().parent
    records = [(p.relative_to(root).as_posix(), _hash(p.read_bytes())) for p in sorted(root.rglob("*.py"))]
    return _hash(_json_bytes(records))


def _cache_valid(folder: Path, key: str) -> bool:
    try:
        meta = json.loads((folder / "cache.json").read_text(encoding="utf-8"))
        return (
            meta.get("schema") == CACHE_SCHEMA
            and meta.get("key") == key
            and meta.get("executable_sha256") == _hash((folder / "program.out").read_bytes())
            and meta.get("c_source_sha256") == _hash((folder / "program.c").read_bytes())
        )
    except (OSError, UnicodeError, json.JSONDecodeError, AttributeError):
        return False


def _publish(source: Path, target: Path) -> None:
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".prime-", dir=str(target.parent))
    os.close(fd)
    try:
        shutil.copy2(source, temporary)
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _affected(graph: PackageGraph, changed: list[str]) -> list[str]:
    affected = set(changed)
    while True:
        addition = {name for name, imports in graph.imports.items() if any(dep in affected for dep in imports)}
        if addition <= affected:
            return [name for name in graph.order if name in affected]
        affected.update(addition)


def build_local_package(manifest: Path, output: Path, *, compiler: str | None = None,
                        emit_c: Path | None = None, cache_dir: Path | None = None,
                        lockfile: Path | None = None, verify_cache: bool = False) -> dict[str, Any]:
    """Build from the module graph with a checksummed whole-program cache."""
    from .output_paths import output_error
    conflict = output_error((("output", output), ("emit_c", emit_c)),
                            (("manifest", manifest), ("lockfile", lockfile)))
    if conflict is not None:
        return conflict
    try:
        graph = resolve_local_package(manifest)
        conflict = output_error((("output", output), ("emit_c", emit_c)),
                                ((name, graph.root / path) for name, path in graph.paths.items()))
        if conflict is not None:
            return conflict
        selected, cc_identity = _compiler_identity(compiler)
        locked_identity = None
        if lockfile is not None:
            from .package_lock import verify_local_package_lock
            locked_identity = verify_local_package_lock(graph, manifest, compiler, lockfile)
        fingerprint = {
            "schema": CACHE_SCHEMA,
            "entry": graph.entry,
            "paths": graph.paths,
            "imports": graph.imports,
            "source_sha256": graph.hashes,
            "compiler": cc_identity,
            "compiler_lab_sha256": _backend_identity(),
            "python": sys.version,
            "platform": platform.platform(),
            "machine": platform.machine(),
        }
        key = _hash(_json_bytes(fingerprint))
        cache_root = Path(cache_dir).resolve() if cache_dir is not None else graph.root / ".prime-build-cache"
        cache_root.mkdir(parents=True, exist_ok=True)
        if not cache_root.is_dir():
            raise PackageError("cache_error", "cache path is not a directory")
        snapshot_file = cache_root / "last-build.json"
        try:
            previous = json.loads(snapshot_file.read_text(encoding="utf-8"))
            old_hashes = previous.get("source_sha256", {})
            if not isinstance(old_hashes, dict):
                old_hashes = {}
        except (OSError, UnicodeError, json.JSONDecodeError, AttributeError):
            old_hashes = {}
        changed = sorted(name for name, digest in graph.hashes.items() if old_hashes.get(name) != digest)
        affected = _affected(graph, changed)
        destination = cache_root / key
        if verify_cache:
            from .toolchain_profile import native_toolchain_profile
            profile = native_toolchain_profile(selected)
            # Never publish or execute bytes from the untrusted cache. A private
            # fresh build is authoritative even when the comparison differs.
            with tempfile.TemporaryDirectory(prefix="prime-verified-") as temp:
                stage = Path(temp)
                result = build_own_program_executable(
                    {graph.paths[name]: graph.sources[name] for name in graph.order},
                    graph.entry, stage / "program.out", compiler=selected, emit_c=stage / "program.c",
                )
                if not result.get("ok"):
                    return {"ok": False, "error": "package_compilation_failed", "build": result, "graph": graph.to_dict()}
                hit = _cache_valid(destination, key)
                try:
                    matches = hit and all(
                        _hash((stage / name).read_bytes()) == _hash((destination / name).read_bytes())
                        for name in ("program.out", "program.c")
                    )
                except OSError:
                    matches = False
                _publish(stage / "program.out", Path(output))
                if emit_c is not None:
                    _publish(stage / "program.c", Path(emit_c))
            return {
                "ok": True, "contract": PACKAGE_SCHEMA, "entry": graph.entry,
                "compiler": selected, "graph": graph.to_dict(), "cache_key": key,
                "cache_hit": False, "cache_candidate_matches": matches,
                "cache_verified": True, "toolchain_profile": profile, "changed_modules": changed, "affected_modules": affected,
                "executable": str(Path(output)), "c_source": str(Path(emit_c)) if emit_c is not None else None,
                "cache_kind": "whole_program",
                **({"package_lock_sha256": locked_identity} if locked_identity is not None else {}),
            }
        hit = _cache_valid(destination, key)
        if not hit:
            with tempfile.TemporaryDirectory(prefix=".prime-stage-", dir=str(cache_root)) as temp:
                stage = Path(temp)
                result = build_own_program_executable(
                    {graph.paths[name]: graph.sources[name] for name in graph.order},
                    graph.entry, stage / "program.out", compiler=selected, emit_c=stage / "program.c",
                )
                if not result.get("ok"):
                    return {"ok": False, "error": "package_compilation_failed", "build": result, "graph": graph.to_dict()}
                metadata = {
                    "schema": CACHE_SCHEMA,
                    "key": key,
                    "executable_sha256": _hash((stage / "program.out").read_bytes()),
                    "c_source_sha256": _hash((stage / "program.c").read_bytes()),
                    "fingerprint": fingerprint,
                }
                (stage / "cache.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
                if destination.exists():
                    shutil.rmtree(destination)
                shutil.copytree(stage, destination)
        _publish(destination / "program.out", Path(output))
        if emit_c is not None:
            _publish(destination / "program.c", Path(emit_c))
        snapshot_file.write_text(json.dumps({"schema": CACHE_SCHEMA, "source_sha256": graph.hashes}, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        return {
            "ok": True,
            "contract": PACKAGE_SCHEMA,
            "entry": graph.entry,
            "compiler": selected,
            "graph": graph.to_dict(),
            "cache_key": key,
            "cache_hit": hit,
            "changed_modules": changed,
            "affected_modules": affected,
            "executable": str(Path(output)),
            "c_source": str(Path(emit_c)) if emit_c is not None else None,
            "cache_kind": "whole_program",
            **({"package_lock_sha256": locked_identity} if locked_identity is not None else {}),
        }
    except PackageError as exc:
        return {"ok": False, "error": exc.code, "message": str(exc)}
    except OSError as exc:
        return {"ok": False, "error": "package_io_error", "message": str(exc)}
