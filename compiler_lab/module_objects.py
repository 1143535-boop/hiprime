"""PCR2-06B: opt-in, checksummed per-module C11 object cache.

This finite object ABI supports scalar Int/Bool/Void CPU functions.  It always
reruns the existing whole-program parser/typechecker/CFG verifier before using
cached native code; the old whole-program package builder is unchanged.
"""
from __future__ import annotations
from .invariants import require as _require

import json
import errno
import os
import time
from contextlib import contextmanager
import platform
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from . import own_language_program as program
from .module_abi import make_abi_bundle, check_baseline_compatibility, publish_abi_bundle
from .toolchain_pin import verify_native_toolchain_pin
from .package_lock import verify_local_package_lock
from .package_build import (
    PACKAGE_SCHEMA, PackageError, _affected, _backend_identity,
    _compiler_identity, _hash, _json_bytes, _publish, resolve_local_package,
)

OBJECT_SCHEMA = "PRIME_MODULE_OBJECT_CACHE_R1"
_LOCK_TIMEOUT_SECONDS = 30.0


@contextmanager
def _cache_writer_lock(base: Path):
    """Exclude competing writers to one *local* incremental cache directory.

    Lock file identity is stable (never replaced). The OS releases locks on
    process exit, including crashes; no orphan lock-directory removal needed.
    """
    base.mkdir(parents=True, exist_ok=True)
    lock_path = base / ".prime-incremental.lock"
    try:
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as exc:
        raise PackageError("cache_lock_error", f"cannot open cache writer lock: {exc}") from exc
    with os.fdopen(fd, "r+b") as stream:
        deadline = time.monotonic() + _LOCK_TIMEOUT_SECONDS
        held = False
        try:
            if os.name == "nt":
                import msvcrt
                if os.fstat(stream.fileno()).st_size == 0:
                    stream.write(b"0")
                    stream.flush()
                while not held:
                    stream.seek(0)
                    try:
                        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                        held = True
                    except OSError as exc:
                        if time.monotonic() >= deadline:
                            raise PackageError("cache_lock_timeout", "incremental cache writer lock timeout") from exc
                        time.sleep(0.05)
            else:
                import fcntl
                while not held:
                    try:
                        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        held = True
                    except OSError as exc:
                        if exc.errno not in (errno.EACCES, errno.EAGAIN):
                            raise PackageError("cache_lock_error", f"cache writer lock failed: {exc}") from exc
                        if time.monotonic() >= deadline:
                            raise PackageError("cache_lock_timeout", "incremental cache writer lock timeout") from exc
                        time.sleep(0.05)
            yield
        finally:
            if held:
                if os.name == "nt":
                    import msvcrt
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
_SCALARS = {"Int", "Bool", "Void"}
_SCALAR_OPERATIONS = {
    "const", "bind", "assign", "add", "sub", "mul", "eq", "ne", "lt",
    "le", "gt", "ge", "call", "phi",
}
_C_HEADERS = (
    "/* Compiler Lab finite scalar module object; PCR2-06B */\n"
    "#include <stdint.h>\n#include <inttypes.h>\n#include <stdio.h>\n"
    "#include <stdlib.h>\n#include <errno.h>\n"
    '_Static_assert(sizeof(int64_t) == 8, "64-bit Int required");\n\n'
)


def _scalar_guard(report: program.ProgramReport) -> list[str]:
    """Return unsupported cases, before emitting any object files."""
    rejected: list[str] = []
    if report.artifact is None:
        return ["missing compiler artifact"]
    if report.artifact.type_manifest:
        rejected.append("non-scalar runtime types")
    for canonical, sig in sorted(report.artifact.signature_manifest.items()):
        if sig.get("extern_abi") is not None:
            rejected.append(f"{canonical}: external C ABI")
        if sig.get("generic_params"):
            rejected.append(f"{canonical}: generic templates")
        if (sig.get("return_type") not in _SCALARS
                or any(p.get("type") not in _SCALARS for p in sig.get("params", []))):
            rejected.append(f"{canonical}: non-scalar signature")
        if sig.get("effects") or sig.get("capabilities") or sig.get("domain") != "cpu":
            rejected.append(f"{canonical}: effects, capabilities or non-CPU domain")
    for canonical, cfg in sorted(report.cfg_functions.items()):
        if cfg.return_type not in _SCALARS or any(v.type not in _SCALARS for v in cfg.values.values()):
            rejected.append(f"{canonical}: non-scalar CFG value")
        for block in cfg.blocks:
            for ins in block.instructions:
                if ins.op not in _SCALAR_OPERATIONS:
                    rejected.append(f"{canonical}: unsupported CFG op {ins.op}")
                if (ins.op == "call" and str(ins.literal) in report.cfg_functions
                        and report.cfg_functions[str(ins.literal)].return_type == "Void"):
                    rejected.append(f"{canonical}: called Void function requires separate C11 lowering")
    return sorted(set(rejected))


def _prototypes(cfgs: dict[str, Any], mangles=None) -> str:
    rows = []
    for canonical, cfg in sorted(cfgs.items()):
        args = ", ".join(program._ctype(cfg.values[v].type) for v in cfg.params) or "void"
        rows.append(f"extern {program._ctype(cfg.return_type)} {(mangles or {}).get(canonical, program._mangle(canonical))}({args});")
    return "\n".join(rows) + "\n\n"


def _module_source(report: program.ProgramReport, module: str) -> str:
    """Reuse the original C11 CFG instruction emitter without changing it."""
    cfgs = report.cfg_functions
    mangles = program._function_symbols(report.artifact.signature_manifest, cfgs)
    local = {canonical: cfg for canonical, cfg in cfgs.items()
             if report.semantic_functions[canonical]["module"] == module}
    referenced = {str(ins.literal) for cfg in local.values() for block in cfg.blocks
                  for ins in block.instructions if ins.op == "call"}
    available = {name: cfgs[name] for name in sorted(set(local) | referenced) if name in cfgs}
    result = [_C_HEADERS, _prototypes(available, mangles)]
    for canonical, cfg in sorted(local.items()):
        body = program._emit_c_function(canonical, cfg, mangles)
        signature = body[0]
        if not signature.startswith("static "):
            raise PackageError("unexpected_backend", f"expected static emitted function: {canonical}")
        body[0] = signature[len("static "):]
        result.append("\n".join(body))
    return "\n".join(result)


def _runner_source(report: program.ProgramReport) -> str:
    artifact = report.artifact
    if artifact is None:
        raise PackageError("unexpected_backend", "no source artifact")
    marker = "static int parse_i64("
    if artifact.source.count(marker) != 1:
        raise PackageError("unexpected_backend", "process entry C11 wrapper not found exactly once")
    return _C_HEADERS + _prototypes({report.entry: report.cfg_functions[report.entry]}, program._function_symbols(artifact.signature_manifest, report.cfg_functions)) + marker + artifact.source.split(marker, 1)[1]


def _public_abi(report: program.ProgramReport, module: str) -> str:
    """Hash the declared exported interface; never infer it from implementation."""
    _require((report.artifact is not None))
    exported: dict[str, Any] = {}
    for canonical, sig in sorted(report.artifact.signature_manifest.items()):
        if sig.get("module") != module or not sig.get("exported"):
            continue
        exported[canonical] = {
            "params": [
                {"type": p["type"], "mode": p.get("mode", "read")}
                for p in sig["params"]
            ],
            "return_type": sig["return_type"],
            "effects": sig.get("effects", []),
            "capabilities": sig.get("capabilities", []),
            "domain": sig.get("domain"),
        }
    return _hash(_json_bytes(exported))


def _object_valid(obj: Path, meta_file: Path, key: str) -> bool:
    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        return (meta.get("schema") == OBJECT_SCHEMA and meta.get("key") == key
                and meta.get("object_sha256") == _hash(obj.read_bytes()))
    except (OSError, UnicodeError, json.JSONDecodeError, AttributeError):
        return False


def _compile_object(source: str, selected: str, cache_root: Path, key: str) -> tuple[Path, bool]:
    obj = cache_root / f"{key}.o"
    meta = cache_root / f"{key}.json"
    if _object_valid(obj, meta, key):
        return obj, True
    with tempfile.TemporaryDirectory(prefix=".prime-obj-", dir=str(cache_root)) as temp:
        src = Path(temp) / "module.c"
        output = Path(temp) / "module.o"
        src.write_text(source, encoding="utf-8")
        try:
            proc = subprocess.run(
                [selected, "-std=c11", "-O0", "-Wall", "-Wextra", "-c", str(src), "-o", str(output)],
                capture_output=True, text=True, timeout=30,
            )
        except subprocess.TimeoutExpired as exc:
            raise PackageError("object_compile_timeout", f"C object compile exceeded 30 seconds: {exc}") from exc
        if proc.returncode != 0:
            raise PackageError("object_compile_failed", f"C object compile failed: {proc.stderr}")
        _publish(output, obj)
        metadata = {"schema": OBJECT_SCHEMA, "key": key,
                    "object_sha256": _hash(obj.read_bytes()), "c_source_sha256": _hash(source.encode("utf-8"))}
        meta_tmp = Path(temp) / "module.json"
        meta_tmp.write_text(json.dumps(metadata, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        _publish(meta_tmp, meta)
    return obj, False


def _snapshot(root: Path) -> dict[str, str]:
    try:
        data = json.loads((root / "last-incremental-build.json").read_text(encoding="utf-8"))
        rows = data.get("source_sha256", {})
        return rows if isinstance(rows, dict) else {}
    except (OSError, UnicodeError, json.JSONDecodeError, AttributeError):
        return {}


def build_local_package_incremental(
    manifest: Path, output: Path, *, compiler: str | None = None,
    emit_c: Path | None = None, cache_dir: Path | None = None,
    abi_dir: Path | None = None, abi_baseline: Path | None = None,
    toolchain_pin: Path | None = None, lockfile: Path | None = None,
    verify_cache: bool = False,
) -> dict[str, Any]:
    """Revalidate all modules; reuse verified .o files; relink on each build.

    This is sequential, local, no-external-FFI, scalar C11 compilation.  A
    changed imported *body* relinks callers without recompiling them.  A
    changed exported *interface* forces dependent objects to rebuild.
    """
    from .output_paths import output_error
    conflict = output_error((("output", output), ("emit_c", emit_c)),
                            (("manifest", manifest), ("lockfile", lockfile),
                             ("abi_baseline", abi_baseline), ("toolchain_pin", toolchain_pin)))
    if conflict is not None:
        return conflict
    if verify_cache:
        # Fresh objects are linked only inside a private cache, never from the
        # candidate directory. Candidate comparisons are diagnostic only.
        try:
            graph = resolve_local_package(manifest)
            from .toolchain_profile import native_toolchain_profile
            selected, _ = _compiler_identity(compiler)
            profile = native_toolchain_profile(selected)
            base = Path(cache_dir).resolve() if cache_dir is not None else graph.root / ".prime-build-cache"
            with tempfile.TemporaryDirectory(prefix="prime-verified-objects-") as temp:
                fresh = build_local_package_incremental(
                    manifest, output, compiler=selected, emit_c=emit_c,
                    cache_dir=Path(temp), abi_dir=abi_dir, abi_baseline=abi_baseline,
                    toolchain_pin=toolchain_pin, lockfile=lockfile)
                if not fresh.get("ok"):
                    return fresh
                matches = {}
                hashes = {}
                for obj in sorted((Path(temp) / "module-objects-r1").glob("*.o")):
                    digest = _hash(obj.read_bytes())
                    hashes[obj.stem] = digest
                    candidate = base / "module-objects-r1" / obj.name
                    try:
                        matches[obj.stem] = (_object_valid(candidate, candidate.with_suffix(".json"), obj.stem)
                                             and _hash(candidate.read_bytes()) == digest)
                    except OSError:
                        matches[obj.stem] = False
                fresh.update(cache_verified=True, toolchain_profile=profile, cache_candidate_matches=matches,
                             fresh_object_sha256=hashes, module_objects={},
                             module_objects_ephemeral=True)
                return fresh
        except PackageError as exc:
            return {"ok": False, "error": exc.code, "message": str(exc)}
        except OSError as exc:
            return {"ok": False, "error": "package_io_error", "message": str(exc)}
    try:
        graph = resolve_local_package(manifest)
        outputs = [("output", output), ("emit_c", emit_c)]
        if abi_dir is not None:
            outputs += [("abi_manifest", Path(abi_dir) / "prime-abi.json")]
            outputs += [("abi_header:" + name, Path(abi_dir) / "modules" / (name + ".h"))
                        for name in graph.order]
        inputs = [("manifest", manifest), ("lockfile", lockfile),
                  ("abi_baseline", abi_baseline), ("toolchain_pin", toolchain_pin)]
        inputs += [(name, graph.root / path) for name, path in graph.paths.items()]
        conflict = output_error(outputs, inputs)
        if conflict is not None:
            return conflict
        selected, cc_identity = _compiler_identity(compiler)
        pinned_identity = verify_native_toolchain_pin(compiler, toolchain_pin) if toolchain_pin is not None else None
        locked_identity = verify_local_package_lock(graph, manifest, compiler, lockfile) if lockfile is not None else None
        report = program.compile_own_program(
            {graph.paths[name]: graph.sources[name] for name in graph.order}, graph.entry)
        if not report.accepted or report.artifact is None:
            return {"ok": False, "error": "package_compilation_failed", "build": report.to_dict(), "graph": graph.to_dict()}
        rejected = _scalar_guard(report)
        if rejected:
            return {"ok": False, "error": "incremental_unsupported", "unsupported": rejected,
                    "message": "PCR2-06B object backend supports only scalar CPU functions; use old own-package-build"}
        base = Path(cache_dir).resolve() if cache_dir is not None else graph.root / ".prime-build-cache"
        if base.exists() and not base.is_dir():
            raise PackageError("cache_error", "cache path is not a directory")
        with _cache_writer_lock(base):
            objects = base / "module-objects-r1"
            objects.mkdir(parents=True, exist_ok=True)
            back_hash = _backend_identity()
            compiler_base = {"schema": OBJECT_SCHEMA, "compiler": cc_identity, "backend": back_hash,
                             "python": sys.version, "platform": platform.platform(), "machine": platform.machine(),
                             "flags": ["-std=c11", "-O0", "-Wall", "-Wextra"]}
            abis = {name: _public_abi(report, name) for name in graph.order}
            abi_bundle, headers = make_abi_bundle(report, graph.order, abis)
            if abi_baseline is not None:
                incompatibilities = check_baseline_compatibility(Path(abi_baseline), abi_bundle)
                if incompatibilities:
                    return {"ok": False, "error": "abi_incompatible", "incompatibilities": incompatibilities}
            old_hashes = _snapshot(base)
            changed = sorted(name for name, digest in graph.hashes.items() if old_hashes.get(name) != digest)
            compiled_objects: dict[str, str] = {}
            rebuilt: list[str] = []
            reused: list[str] = []
            key_by_module: dict[str, str] = {}
            for name in graph.order:
                source = _module_source(report, name)
                # Include the exact generated exported headers in the C11 TU.
                # Duplicate extern declarations from _module_source are legal and
                # cause the host compiler to check consistency with definitions.
                own_headers = "".join(headers[dep] for dep in sorted((*graph.imports[name], name)))
                source = source.replace(_C_HEADERS, _C_HEADERS + own_headers, 1)
                deps = {dep: abis[dep] for dep in graph.imports[name]}
                fingerprint = {**compiler_base, "module": name, "source_sha256": graph.hashes[name],
                               "imports_public_abi": deps, "own_public_abi": abis[name],
                               "generated_c_sha256": _hash(source.encode("utf-8"))}
                key = _hash(_json_bytes(fingerprint))
                path, hit = _compile_object(source, selected, objects, key)
                compiled_objects[name] = str(path)
                key_by_module[name] = key
                (reused if hit else rebuilt).append(name)
            runner = _runner_source(report)
            runner_key = _hash(_json_bytes({**compiler_base, "runner_source_sha256": _hash(runner.encode("utf-8")),
                                            "entry": graph.entry}))
            runner_obj, runner_hit = _compile_object(runner, selected, objects, runner_key)
            with tempfile.TemporaryDirectory(prefix=".prime-link-", dir=str(base)) as temp:
                exe = Path(temp) / "program.out"
                args = [selected, str(runner_obj), *(compiled_objects[name] for name in graph.order), "-o", str(exe)]
                try:
                    linked = subprocess.run(args, capture_output=True, text=True, timeout=30)
                except subprocess.TimeoutExpired as exc:
                    raise PackageError("link_timeout", f"C link exceeded 30 seconds: {exc}") from exc
                if linked.returncode != 0:
                    raise PackageError("link_failed", f"C link failed: {linked.stderr}")
                _publish(exe, Path(output))
                if emit_c is not None:
                    monolithic = Path(temp) / "program.c"
                    monolithic.write_text(report.artifact.source, encoding="utf-8")
                    _publish(monolithic, Path(emit_c))
                snap = Path(temp) / "snapshot.json"
                snap.write_text(json.dumps({"schema": OBJECT_SCHEMA, "source_sha256": graph.hashes},
                                           indent=2, sort_keys=True) + "\n", encoding="utf-8")
                _publish(snap, base / "last-incremental-build.json")
            if abi_dir is not None:
                publish_abi_bundle(Path(abi_dir), abi_bundle, headers)
            return {"ok": True, "contract": PACKAGE_SCHEMA, "object_contract": OBJECT_SCHEMA,
                    "entry": graph.entry, "compiler": selected, "graph": graph.to_dict(),
                    "cache_kind": "module_objects", **({"toolchain_pin_sha256": pinned_identity} if pinned_identity is not None else {}),
                    **({"package_lock_sha256": locked_identity} if locked_identity is not None else {}),
                    "module_objects": compiled_objects,
                    "module_keys": key_by_module, "module_public_abi": abis,
                    "abi_contract": abi_bundle["schema"],
                    "abi_manifest": str(Path(abi_dir) / "prime-abi.json") if abi_dir is not None else None,
                    "reused_modules": reused, "rebuilt_modules": rebuilt,
                    "main_object_reused": runner_hit, "changed_modules": changed,
                    "affected_modules": _affected(graph, changed), "linked": True,
                    "executable": str(Path(output)),
                    "c_source": str(Path(emit_c)) if emit_c is not None else None}
    except PackageError as exc:
        return {"ok": False, "error": exc.code, "message": str(exc)}
    except OSError as exc:
        return {"ok": False, "error": "package_io_error", "message": str(exc)}
