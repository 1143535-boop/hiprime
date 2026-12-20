from __future__ import annotations

from .c11_checked_int import checked_arithmetic, c11_int_literal
from .invariants import require as _require

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any
import shutil
import subprocess
import tempfile

from .cfg_ssa import CFGFunction, verify_cfg_ssa

BACKEND_CONTRACT = "PORTABLE_C_BACKEND_SUBSET_R1"
SUPPORTED_TYPES = {"Int", "Bool", "Void"}
SUPPORTED_OPS = {"const", "bind", "assign", "add", "sub", "mul", "eq", "phi"}


@dataclass
class BackendDiagnostic:
    code: str
    severity: str
    message: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class BackendArtifact:
    contract: str
    language: str
    c_standard: str
    source: str
    return_type: str
    param_order: list[dict[str, str]]
    function_effects: list[str]
    annotation_manifest: dict[str, dict[str, Any]]
    cfg_contract: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class BackendLoweringReport:
    artifact: BackendArtifact | None
    diagnostics: list[BackendDiagnostic] = field(default_factory=list)
    unsupported: list[dict[str, Any]] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return self.artifact is not None and not self.unsupported and not any(d.severity == "error" for d in self.diagnostics)

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract": BACKEND_CONTRACT,
            "accepted": self.accepted,
            "artifact": self.artifact.to_dict() if self.artifact else None,
            "diagnostics": [asdict(x) for x in self.diagnostics],
            "unsupported": self.unsupported,
        }


def _ctype(t: str) -> str:
    return {"Int": "int64_t", "Bool": "int", "Void": "void"}[t]


def _lit(v: Any, t: str) -> str:
    if t == "Bool":
        return "1" if bool(v) else "0"
    if t == "Int":
        if isinstance(v, bool) or not isinstance(v, int):
            raise ValueError(f"Int literal must be int, got {v!r}")
        return c11_int_literal(v)
    raise ValueError(t)


def _annotation_manifest(fn: CFGFunction) -> dict[str, dict[str, Any]]:
    return {
        vid: {
            "type": meta.type,
            "ownership": meta.ownership,
            "effects": sorted(meta.effects),
            "kind": meta.kind,
            "def_block": meta.def_block,
            "def_index": meta.def_index,
        }
        for vid, meta in sorted(fn.values.items())
    }


def verify_backend_artifact(fn: CFGFunction, artifact: BackendArtifact) -> dict[str, Any]:
    diagnostics: list[BackendDiagnostic] = []
    expected = _annotation_manifest(fn)
    if artifact.contract != BACKEND_CONTRACT:
        diagnostics.append(BackendDiagnostic("BAD_BACKEND_CONTRACT", "error", "backend contract mismatch"))
    if artifact.cfg_contract != fn.cfg_contract:
        diagnostics.append(BackendDiagnostic("CFG_CONTRACT_LOSS", "error", "CFG contract changed during backend lowering"))
    if artifact.return_type != fn.return_type:
        diagnostics.append(BackendDiagnostic("RETURN_TYPE_LOSS", "error", "return type changed during backend lowering"))
    if artifact.function_effects != sorted(fn.function_effects):
        diagnostics.append(BackendDiagnostic("EFFECT_BOUNDARY_LOSS", "error", "function effect boundary changed during backend lowering"))
    if artifact.annotation_manifest != expected:
        diagnostics.append(BackendDiagnostic("ANNOTATION_MANIFEST_LOSS", "error", "SSA type/ownership/effect metadata changed during backend lowering"))
    expected_params = [
        {"ssa": vid, "name": fn.values[vid].source_name or vid, "type": fn.values[vid].type}
        for vid in fn.params
    ]
    if artifact.param_order != expected_params:
        diagnostics.append(BackendDiagnostic("PARAM_ABI_LOSS", "error", "parameter order/type changed during backend lowering"))
    return {"accepted": not diagnostics, "diagnostics": [asdict(x) for x in diagnostics]}


def lower_cfg_to_c(fn: CFGFunction) -> BackendLoweringReport:
    diagnostics: list[BackendDiagnostic] = []
    unsupported: list[dict[str, Any]] = []
    verified = verify_cfg_ssa(fn)
    if not verified["accepted"]:
        diagnostics.append(BackendDiagnostic("INVALID_CFG", "error", "backend lowering requires verified CFG/SSA", {"cfg_diagnostics": verified["diagnostics"]}))
        return BackendLoweringReport(None, diagnostics, unsupported)

    for t in {fn.return_type} | {v.type for v in fn.values.values()}:
        if t not in SUPPORTED_TYPES:
            unsupported.append({"kind": "type", "type": t})
    for b in fn.blocks:
        for ins in b.instructions:
            if ins.op not in SUPPORTED_OPS:
                unsupported.append({"kind": "instruction", "op": ins.op})
    if unsupported:
        return BackendLoweringReport(None, diagnostics, unsupported)

    block_index = {b.id: i for i, b in enumerate(fn.blocks)}
    params = [{"ssa": vid, "name": fn.values[vid].source_name or vid, "type": fn.values[vid].type} for vid in fn.params]
    effects = sorted(fn.function_effects)
    ann = _annotation_manifest(fn)

    lines: list[str] = []
    lines += [
        "/* Generated by Compiler Lab; PORTABLE_C_BACKEND_SUBSET_R1 */",
        "#include <stdint.h>",
        "#include <inttypes.h>",
        "#include <stdio.h>",
        "#include <stdlib.h>",
        "#include <errno.h>",
        "#include <limits.h>",
        "",
    ]
    sig = ", ".join(f"{_ctype(p['type'])} p_{p['ssa']}" for p in params) or "void"
    lines.append(f"static {_ctype(fn.return_type)} compiled_fn({sig}) {{")
    lines.append("  int __pred = -1;")
    for vid, meta in sorted(fn.values.items(), key=lambda x: int(x[0][1:])):
        if meta.type == "Void":
            continue
        lines.append(f"  {_ctype(meta.type)} {vid} = 0;")
    for p in params:
        lines.append(f"  {p['ssa']} = p_{p['ssa']};")
    lines.append(f"  goto L_{fn.entry};")

    for b in fn.blocks:
        lines.append(f"L_{b.id}: ;")
        phis = [ins for ins in b.instructions if ins.op == "phi"]
        if phis:
            lines.append("  {")
            for ins in phis:
                lines.append(f"  {_ctype(fn.values[ins.result].type)} phi_tmp_{ins.result};")
                for j, (pred, val) in enumerate(sorted(ins.phi_inputs.items(), key=lambda kv: block_index[kv[0]])):
                    kw = "if" if j == 0 else "else if"
                    lines.append(f"  {kw} (__pred == {block_index[pred]}) phi_tmp_{ins.result} = {val};")
                lines.append('  else { fprintf(stderr, "invalid phi predecessor\\n"); abort(); }')
            for ins in phis:
                lines.append(f"  {ins.result} = phi_tmp_{ins.result};")
            lines.append("  }")
        for ins in b.instructions:
            if ins.op == "phi": continue
            elif ins.op == "const":
                meta = fn.values[ins.result]
                try:
                    lit = _lit(ins.literal, meta.type)
                except ValueError as exc:
                    unsupported.append({"kind": "literal", "value": repr(ins.literal), "type": meta.type, "error": str(exc)})
                    continue
                lines.append(f"  {ins.result} = {lit};")
            elif ins.op in {"bind", "assign"}:
                lines.append(f"  {ins.result} = {ins.args[0]};")
            elif ins.op in {"add", "sub", "mul"}:
                lines.extend(checked_arithmetic(ins.op, ins.result, *ins.args))
            elif ins.op == "eq":
                lines.append(f"  {ins.result} = ({ins.args[0]} == {ins.args[1]}) ? 1 : 0;")

        t = b.terminator
        _require((t is not None))
        if t.kind == "jump":
            lines.append(f"  __pred = {block_index[b.id]}; goto L_{t.target};")
        elif t.kind == "branch":
            lines.append(f"  __pred = {block_index[b.id]}; if ({t.cond}) goto L_{t.true}; else goto L_{t.false};")
        elif t.kind == "return":
            if fn.return_type == "Void":
                lines.append("  /* BACKEND_RETURN */ return;")
            else:
                lines.append(f"  /* BACKEND_RETURN */ return {t.value};")
    lines.append("}")
    lines.append("")

    # A deliberately tiny process ABI used only for differential validation.
    lines += [
        "static int parse_i64(const char *s, int64_t *out) {",
        "  char *end = NULL; errno = 0; long long v = strtoll(s, &end, 10);",
        "  if (errno || !end || end == s || *end != '\\0') return 0;",
        "  *out = (int64_t)v;",
        "  return 1;",
        "}",
        "static int parse_bool(const char *s, int *out) {",
        "  if (s[0] == '0' && s[1] == '\\0') { *out = 0; return 1; }",
        "  if (s[0] == '1' && s[1] == '\\0') { *out = 1; return 1; }",
        "  return 0;",
        "}",
        "int main(int argc, char **argv) {",
        f"  if (argc != {len(params)+1}) {{ fprintf(stderr, \"ARG_ERROR\\n\"); return 64; }}",
    ]
    for i, p in enumerate(params, start=1):
        if p["type"] == "Int":
            lines.append(f"  int64_t a_{p['ssa']}; if (!parse_i64(argv[{i}], &a_{p['ssa']})) {{ fprintf(stderr, \"ARG_ERROR\\n\"); return 65; }}")
        elif p["type"] == "Bool":
            lines.append(f"  int a_{p['ssa']}; if (!parse_bool(argv[{i}], &a_{p['ssa']})) {{ fprintf(stderr, \"ARG_ERROR\\n\"); return 65; }}")
    call_args = ", ".join(f"a_{p['ssa']}" for p in params)
    effect_text = ",".join(effects)
    lines.append(f'  printf("EFFECTS:{effect_text}\\n");')
    if fn.return_type == "Int":
        lines.append(f"  int64_t r = compiled_fn({call_args});")
        lines.append('  printf("RESULT:I:%" PRId64 "\\n", r);')
    elif fn.return_type == "Bool":
        lines.append(f"  int r = compiled_fn({call_args});")
        lines.append('  printf("RESULT:B:%d\\n", r ? 1 : 0);')
    else:
        lines.append(f"  compiled_fn({call_args});")
        lines.append('  printf("RESULT:V\\n");')
    lines += ["  return 0;", "}", ""]

    if unsupported:
        return BackendLoweringReport(None, diagnostics, unsupported)
    artifact = BackendArtifact(BACKEND_CONTRACT, "C", "C11", "\n".join(lines), fn.return_type, params, effects, ann, fn.cfg_contract)
    av = verify_backend_artifact(fn, artifact)
    if not av["accepted"]:
        diagnostics.extend(BackendDiagnostic(x["code"], x["severity"], x["message"], x.get("detail", {})) for x in av["diagnostics"])
        return BackendLoweringReport(None, diagnostics, unsupported)
    return BackendLoweringReport(artifact, diagnostics, unsupported)


def available_c_compilers() -> list[str]:
    out: list[str] = []
    for name in ("clang", "cc", "gcc"):
        p = shutil.which(name)
        if p and p not in out:
            out.append(p)
    return out


def compile_c_artifact(artifact: BackendArtifact, compiler: str, workdir: Path | None = None) -> dict[str, Any]:
    own_tmp = workdir is None
    td = tempfile.TemporaryDirectory(prefix="compiler_lab_backend_") if own_tmp else None
    root = Path(td.name) if td else Path(workdir)
    root.mkdir(parents=True, exist_ok=True)
    src = root / "generated.c"
    exe = root / "generated.out"
    src.write_text(artifact.source, encoding="utf-8")
    proc = subprocess.run([compiler, "-std=c11", "-O0", "-Wall", "-Wextra", str(src), "-o", str(exe)], capture_output=True, text=True, timeout=30)
    result = {
        "ok": proc.returncode == 0,
        "compiler": compiler,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "source_path": str(src),
        "exe_path": str(exe),
        "_tmp": td,
    }
    return result


def _encode_arg(value: Any, typ: str) -> str:
    if typ == "Bool":
        return "1" if bool(value) else "0"
    if typ == "Int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"expected Int argument, got {value!r}")
        return str(value)
    raise ValueError(typ)


def run_compiled(compiled: dict[str, Any], artifact: BackendArtifact, args: dict[str, Any]) -> dict[str, Any]:
    if not compiled.get("ok"):
        return {"ok": False, "error": "compile_failed", "compile": {k: v for k, v in compiled.items() if k != "_tmp"}}
    argv = [compiled["exe_path"]]
    for p in artifact.param_order:
        if p["name"] not in args:
            return {"ok": False, "error": "missing_argument", "name": p["name"]}
        argv.append(_encode_arg(args[p["name"]], p["type"]))
    proc = subprocess.run(argv, capture_output=True, text=True, timeout=10)
    rows = [x.strip() for x in proc.stdout.splitlines() if x.strip()]
    effects = None
    result: Any = None
    result_seen = False
    for row in rows:
        if row.startswith("EFFECTS:"):
            raw = row[len("EFFECTS:"):]
            effects = [] if raw == "" else raw.split(",")
        elif row.startswith("RESULT:I:"):
            result = int(row[len("RESULT:I:"):]); result_seen = True
        elif row.startswith("RESULT:B:"):
            result = row[len("RESULT:B:"):] == "1"; result_seen = True
        elif row == "RESULT:V":
            result = None; result_seen = True
    return {
        "ok": proc.returncode == 0 and effects is not None and result_seen,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "effects": effects,
        "result": result,
    }
