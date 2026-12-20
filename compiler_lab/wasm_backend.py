from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any
import json
import re
import shutil
import subprocess
import tempfile

from .cfg_ssa import CFGFunction, verify_cfg_ssa
from .own_language_program import ProgramReport, _function_symbols

CONTRACT = "GPC-08_PORTABLE_WASM_BACKEND_R1"
SUPPORTED_TYPES = {"Int", "Bool", "Void"}
SUPPORTED_OPS = {"const", "bind", "assign", "add", "sub", "mul", "div", "rem", "band", "bor", "bxor", "shl", "shr", "eq", "ne", "lt", "le", "gt", "ge", "phi", "call"}


@dataclass
class WasmDiagnostic:
    code: str
    severity: str
    message: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class WasmArtifact:
    contract: str
    target: str
    source_language: str
    llvm_ir: str
    entry: str
    export_name: str
    function_manifest: dict[str, Any]
    cfg_manifest: dict[str, Any]
    host_imports_required: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class WasmLoweringReport:
    artifact: WasmArtifact | None
    diagnostics: list[WasmDiagnostic] = field(default_factory=list)
    unsupported: list[dict[str, Any]] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return self.artifact is not None and not self.unsupported and not any(d.severity == "error" for d in self.diagnostics)

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract": CONTRACT,
            "accepted": self.accepted,
            "artifact": self.artifact.to_dict() if self.artifact else None,
            "diagnostics": [asdict(d) for d in self.diagnostics],
            "unsupported": self.unsupported,
        }


def _llvm_type(t: str) -> str:
    return {"Int": "i64", "Bool": "i1", "Void": "void"}[t]


def _mangle(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_]", "_", name)
    return "own_wasm_" + s


def _value_ref(v: str) -> str:
    return f"%{v}"


def _const_value(value: Any, typ: str) -> str:
    if typ == "Bool":
        return "true" if bool(value) else "false"
    if typ == "Int":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"invalid Int literal {value!r}")
        # LLVM i64 constants accept signed decimal notation.
        from .c11_checked_int import validate_int64
        return str(validate_int64(value))
    raise ValueError(typ)


def _copy_inst(result: str, arg: str, typ: str) -> str:
    if typ == "Int":
        return f"  %{result} = add i64 %{arg}, 0"
    if typ == "Bool":
        return f"  %{result} = or i1 %{arg}, false"
    raise ValueError(typ)


def _emit_function(canonical: str, fn: CFGFunction, mangles: dict[str, str], cfgs: dict[str, CFGFunction]) -> list[str]:
    ret = _llvm_type(fn.return_type)
    params = ", ".join(f"{_llvm_type(fn.values[v].type)} %{v}" for v in fn.params)
    lines = [f"define internal {ret} @{mangles[canonical]}({params}) {{"]
    block_ids = {b.id for b in fn.blocks}
    for b in fn.blocks:
        lines.append(f"{b.id}:")
        for ins in b.instructions:
            if ins.op == "phi":
                typ = _llvm_type(fn.values[ins.result].type)
                incoming = []
                for pred, val in ins.phi_inputs.items():
                    if pred not in block_ids:
                        raise ValueError(f"phi predecessor {pred} missing")
                    incoming.append(f"[ %{val}, %{pred} ]")
                lines.append(f"  %{ins.result} = phi {typ} " + ", ".join(incoming))
            elif ins.op == "const":
                typ = fn.values[ins.result].type
                lit = _const_value(ins.literal, typ)
                if typ == "Int":
                    lines.append(f"  %{ins.result} = add i64 0, {lit}")
                elif typ == "Bool":
                    lines.append(f"  %{ins.result} = or i1 false, {lit}")
            elif ins.op in {"bind", "assign"}:
                lines.append(_copy_inst(ins.result, ins.args[0], fn.values[ins.result].type))
            elif ins.op in {"add", "sub", "mul", "div", "rem", "shl", "shr"}:
                lines.append(f"  %{ins.result} = call i64 @prime_checked_{ins.op}(i64 %{ins.args[0]}, i64 %{ins.args[1]})")
            elif ins.op in {"band", "bor", "bxor"}:
                llop = {"band": "and", "bor": "or", "bxor": "xor"}[ins.op]
                lines.append(f"  %{ins.result} = {llop} i64 %{ins.args[0]}, %{ins.args[1]}")
            elif ins.op in {"eq", "ne", "lt", "le", "gt", "ge"}:
                at = fn.values[ins.args[0]].type
                lt = _llvm_type(at)
                pred = {
                    "eq": "eq", "ne": "ne", "lt": "slt", "le": "sle", "gt": "sgt", "ge": "sge",
                }[ins.op]
                lines.append(f"  %{ins.result} = icmp {pred} {lt} %{ins.args[0]}, %{ins.args[1]}")
            elif ins.op == "call":
                target = str(ins.literal)
                if target not in cfgs:
                    raise ValueError(f"call target {target} is not an internal CFG function")
                tf = cfgs[target]
                args = ", ".join(f"{_llvm_type(tf.values[p].type)} %{a}" for p, a in zip(tf.params, ins.args))
                rt = _llvm_type(tf.return_type)
                if rt == "void":
                    lines.append(f"  call void @{mangles[target]}({args})")
                else:
                    lines.append(f"  %{ins.result} = call {rt} @{mangles[target]}({args})")
            else:
                raise ValueError(f"unsupported wasm op {ins.op}")
        t = b.terminator
        if t is None:
            raise ValueError(f"block {b.id} missing terminator")
        if t.kind == "jump":
            lines.append(f"  br label %{t.target}")
        elif t.kind == "branch":
            lines.append(f"  br i1 %{t.cond}, label %{t.true}, label %{t.false}")
        elif t.kind == "return":
            if fn.return_type == "Void":
                lines.append("  ret void")
            else:
                lines.append(f"  ret {_llvm_type(fn.return_type)} %{t.value}")
        else:
            raise ValueError(f"unsupported terminator {t.kind}")
    lines += ["}", ""]
    return lines


def lower_program_to_wasm_llvm(report: ProgramReport) -> WasmLoweringReport:
    diagnostics: list[WasmDiagnostic] = []
    unsupported: list[dict[str, Any]] = []
    if not report.accepted or report.artifact is None:
        diagnostics.append(WasmDiagnostic("PROGRAM_NOT_ACCEPTED", "error", "Wasm lowering requires an accepted own-language program"))
        return WasmLoweringReport(None, diagnostics, unsupported)
    if report.entry not in report.cfg_functions:
        diagnostics.append(WasmDiagnostic("ENTRY_CFG_MISSING", "error", "entry CFG is missing", {"entry": report.entry}))
        return WasmLoweringReport(None, diagnostics, unsupported)

    entry_fn = report.cfg_functions[report.entry]
    # R1 JS/Wasm boundary intentionally uses only i64 parameters/results. Bool remains valid internally.
    if entry_fn.return_type != "Int" or any(entry_fn.values[v].type != "Int" for v in entry_fn.params):
        unsupported.append({"kind": "wasm_entry_abi", "reason": "GPC-08 R1 exports Int(...Int) only"})

    for canonical, sig in sorted(report.artifact.signature_manifest.items()):
        if sig.get("extern_abi") is not None:
            unsupported.append({"kind": "wasm_host_import", "function": canonical, "reason": "freestanding GPC-08 R1 has no host imports"})
        if sig.get("capabilities"):
            unsupported.append({"kind": "wasm_capability", "function": canonical, "capabilities": list(sig.get("capabilities", []))})
        if sig.get("effects"):
            unsupported.append({"kind": "wasm_effect", "function": canonical, "effects": list(sig.get("effects", [])), "reason": "GPC-08 R1 is pure CPU scalar code"})
        if sig.get("domain") not in {None, "cpu"}:
            unsupported.append({"kind": "wasm_domain", "function": canonical, "domain": sig.get("domain")})

    for canonical, fn in sorted(report.cfg_functions.items()):
        verified = verify_cfg_ssa(fn)
        if not verified["accepted"]:
            diagnostics.append(WasmDiagnostic("INVALID_CFG", "error", "Wasm lowering requires verified CFG/SSA", {"function": canonical, "cfg": verified["diagnostics"]}))
            continue
        for v in fn.values.values():
            if v.type not in SUPPORTED_TYPES:
                unsupported.append({"kind": "wasm_type", "function": canonical, "type": v.type})
        if fn.return_type not in SUPPORTED_TYPES:
            unsupported.append({"kind": "wasm_type", "function": canonical, "type": fn.return_type})
        for b in fn.blocks:
            for ins in b.instructions:
                if ins.op not in SUPPORTED_OPS:
                    unsupported.append({"kind": "wasm_instruction", "function": canonical, "op": ins.op})
                if ins.op == "call" and str(ins.literal) not in report.cfg_functions:
                    unsupported.append({"kind": "wasm_host_import", "function": canonical, "callee": str(ins.literal)})

    if unsupported or diagnostics:
        return WasmLoweringReport(None, diagnostics, unsupported)

    mangles = {c: "own_wasm_" + symbol[4:] for c, symbol in _function_symbols(report.artifact.signature_manifest, report.cfg_functions).items()}
    lines = [
        "; Generated by Compiler Lab; GPC-08_PORTABLE_WASM_BACKEND_R1",
        'target triple = "wasm32-unknown-unknown"',
        "",
    ]
    # Keep guards in separate functions so CFG predecessor labels stay intact.
    lines.append("declare void @llvm.trap()")
    for op in ("add", "sub", "mul"):
        intrinsic = f"llvm.s{op}.with.overflow.i64"
        lines.extend([
            f"declare {{ i64, i1 }} @{intrinsic}(i64, i64)",
            f"define internal i64 @prime_checked_{op}(i64 %a, i64 %b) {{",
            "entry:",
            f"  %pair = call {{ i64, i1 }} @{intrinsic}(i64 %a, i64 %b)",
            "  %value = extractvalue { i64, i1 } %pair, 0",
            "  %overflow = extractvalue { i64, i1 } %pair, 1",
            "  br i1 %overflow, label %fail, label %ok",
            "fail:", "  call void @llvm.trap()", "  unreachable",
            "ok:", "  ret i64 %value", "}", "",
        ])
    # REV90: / % trap on zero divisor and INT64_MIN/-1; shifts trap outside 0..63 (as native C11).
    for op, inst in (("div", "sdiv"), ("rem", "srem")):
        lines.extend([
            f"define internal i64 @prime_checked_{op}(i64 %a, i64 %b) {{",
            "entry:",
            "  %zero = icmp eq i64 %b, 0",
            "  %amin = icmp eq i64 %a, -9223372036854775808",
            "  %bneg = icmp eq i64 %b, -1",
            "  %ovf = and i1 %amin, %bneg",
            "  %bad = or i1 %zero, %ovf",
            "  br i1 %bad, label %fail, label %ok",
            "fail:", "  call void @llvm.trap()", "  unreachable",
            f"ok:", f"  %value = {inst} i64 %a, %b", "  ret i64 %value", "}", "",
        ])
    for op, inst in (("shl", "shl"), ("shr", "ashr")):
        lines.extend([
            f"define internal i64 @prime_checked_{op}(i64 %a, i64 %b) {{",
            "entry:",
            "  %bad = icmp ugt i64 %b, 63",
            "  br i1 %bad, label %fail, label %ok",
            "fail:", "  call void @llvm.trap()", "  unreachable",
            f"ok:", f"  %value = {inst} i64 %a, %b", "  ret i64 %value", "}", "",
        ])
    try:
        for canonical in sorted(report.cfg_functions):
            lines.extend(_emit_function(canonical, report.cfg_functions[canonical], mangles, report.cfg_functions))
    except ValueError as exc:
        diagnostics.append(WasmDiagnostic("LLVM_LOWERING_ERROR", "error", str(exc)))
        return WasmLoweringReport(None, diagnostics, unsupported)

    # Stable freestanding export wrapper. Keeping this separate from internal mangling makes
    # the wasm ABI intentionally tiny and independent of source/module names.
    eparams = ", ".join(f"i64 %arg{i}" for i, _ in enumerate(entry_fn.params))
    call_args = ", ".join(f"i64 %arg{i}" for i, _ in enumerate(entry_fn.params))
    lines += [
        f"define i64 @own_entry({eparams}) {{",
        "entry:",
        f"  %r = call i64 @{mangles[report.entry]}({call_args})",
        "  ret i64 %r",
        "}",
        "",
    ]

    function_manifest = {
        c: {
            "symbol": mangles[c],
            "return_type": fn.return_type,
            "params": [fn.values[v].type for v in fn.params],
            "effects": list(fn.function_effects),
        }
        for c, fn in sorted(report.cfg_functions.items())
    }
    cfg_manifest = {
        c: {
            "cfg_contract": fn.cfg_contract,
            "block_count": len(fn.blocks),
            "value_count": len(fn.values),
        }
        for c, fn in sorted(report.cfg_functions.items())
    }
    artifact = WasmArtifact(
        CONTRACT,
        "wasm32-unknown-unknown",
        "LLVM IR",
        "\n".join(lines),
        report.entry,
        "own_entry",
        function_manifest,
        cfg_manifest,
        [],
    )
    return WasmLoweringReport(artifact, diagnostics, unsupported)


def available_wasm_toolchain() -> dict[str, str] | None:
    clang = shutil.which("clang")
    node = shutil.which("node")
    if not clang or not node:
        return None
    return {"clang": clang, "node": node}


# Compiler-rt ABI helper for the specific freestanding wasm32 O2 lowering
# which introduces i128 multiplication. All intermediate arithmetic is unsigned;
# four 32-bit limbs give the low 128 bits without any i128 multiplication.
_WASM_MULTI3_C = r"""
typedef unsigned long long u64;
typedef unsigned __int128 u128;
_Static_assert(sizeof(unsigned int) * __CHAR_BIT__ == 32, "32-bit limb required");
_Static_assert(sizeof(u64) * __CHAR_BIT__ == 64, "64-bit limb required");
u128 __multi3(u128 a, u128 b) {
    u64 al = (u64)a, ah = (u64)(a >> 64);
    u64 bl = (u64)b, bh = (u64)(b >> 64);
    u64 a0 = (unsigned int)al, a1 = al >> 32;
    u64 b0 = (unsigned int)bl, b1 = bl >> 32;
    u64 p0 = a0 * b0;
    u64 p1 = a1 * b0 + (p0 >> 32);
    u64 p2 = a0 * b1 + (unsigned int)p1;
    u64 lo = (p2 << 32) | (unsigned int)p0;
    u64 hi = a1 * b1 + (p1 >> 32) + (p2 >> 32) + al * bh + ah * bl;
    return ((u128)hi << 64) | lo;
}
"""


def _compile_wasm_multi3_object(clang: str, workdir: Path) -> subprocess.CompletedProcess:
    source = workdir / "prime_multi3.c"
    source.write_text(_WASM_MULTI3_C, encoding="utf-8")
    return subprocess.run([clang, "--target=wasm32-unknown-unknown", "-std=c11",
                           "-ffreestanding", "-fno-builtin", "-O0", "-c", str(source),
                           "-o", str(workdir / "prime_multi3.o")],
                          capture_output=True, text=True, timeout=30)


def compile_wasm_artifact(artifact: WasmArtifact, out: Path, *, optimization: str = "0", clang: str | None = None) -> dict[str, Any]:
    tc = available_wasm_toolchain()
    cc = clang or (tc or {}).get("clang")
    if not cc:
        return {"ok": False, "error": "no_wasm_clang"}
    if optimization not in {"0", "2"}:
        return {"ok": False, "error": "unsupported_optimization", "optimization": optimization}
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="own_wasm_") as td:
        td = Path(td)
        ll = td / "program.ll"
        ll.write_text(artifact.llvm_ir, encoding="utf-8")
        cmd = [
            cc,
            "--target=wasm32-unknown-unknown",
            f"-O{optimization}",
            "-nostdlib",
            "-Wl,--no-entry",
            f"-Wl,--export={artifact.export_name}",
            "-Wl,--strip-all",
            str(ll),
            "-o",
            str(out),
        ]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        # Preserve the existing successful path. Retry only the known missing
        # runtime helper, never allow undefined imports or mask other failures.
        if (p.returncode != 0
                and re.search(r"undefined symbol: __multi3\s*$", p.stderr, re.MULTILINE)):
            helper = _compile_wasm_multi3_object(cc, td)
            if helper.returncode == 0:
                p = subprocess.run(cmd[:-2] + [str(td / "prime_multi3.o")] + cmd[-2:],
                                   capture_output=True, text=True, timeout=30)
    return {
        "ok": p.returncode == 0 and out.is_file(),
        "returncode": p.returncode,
        "stdout": p.stdout,
        "stderr": p.stderr,
        "optimization": optimization,
        "wasm": str(out),
        "bytes": out.stat().st_size if out.is_file() else 0,
    }


def run_wasm_cases(wasm_path: Path, cases: list[list[int]], *, node: str | None = None) -> dict[str, Any]:
    tc = available_wasm_toolchain()
    js = node or (tc or {}).get("node")
    if not js:
        return {"ok": False, "error": "no_node_runtime"}
    script = r'''
const fs = require('fs');
(async () => {
  const wasm = fs.readFileSync(process.argv[1]);
  const cases = JSON.parse(process.argv[2]);
  const mod = await WebAssembly.compile(wasm);
  const imports = WebAssembly.Module.imports(mod);
  const exportsMeta = WebAssembly.Module.exports(mod);
  const inst = await WebAssembly.instantiate(mod, {});
  const fn = inst.exports.own_entry;
  const results = cases.map(row => fn(...row.map(x => BigInt(x))).toString());
  process.stdout.write(JSON.stringify({results, imports, exports: exportsMeta}));
})().catch(e => { console.error(String(e && e.stack || e)); process.exit(2); });
'''
    from .c11_checked_int import validate_int64
    try:
        encoded_cases = [[str(validate_int64(x)) for x in row] for row in cases]
    except ValueError as exc:
        return {"ok": False, "error": "invalid_int64_argument", "detail": str(exc)}
    p = subprocess.run([js, "-e", script, str(wasm_path), json.dumps(encoded_cases)], capture_output=True, text=True, timeout=20)
    if p.returncode != 0:
        return {"ok": False, "returncode": p.returncode, "stdout": p.stdout, "stderr": p.stderr}
    try:
        obj = json.loads(p.stdout)
        obj["results"] = [int(x) for x in obj.get("results", [])]
    except Exception as exc:
        return {"ok": False, "error": "bad_node_output", "detail": repr(exc), "stdout": p.stdout}
    return {"ok": True, **obj, "stderr": p.stderr}


def build_own_program_wasm(sources: dict[str, str], entry: str, output: Path, *, optimization: str = "0", emit_llvm: Path | None = None) -> dict[str, Any]:
    from .own_language_program import compile_own_program

    from .output_paths import output_error
    conflict = output_error((("output", output), ("emit_llvm", emit_llvm)))
    if conflict is not None:
        return conflict
    report = compile_own_program(sources, entry)
    lowered = lower_program_to_wasm_llvm(report)
    if not lowered.accepted or lowered.artifact is None:
        return {"ok": False, "error": "program_not_in_wasm_subset", "lowering": lowered.to_dict(), "program": report.to_dict()}
    output = Path(output)
    comp = compile_wasm_artifact(lowered.artifact, output, optimization=optimization)
    if not comp.get("ok"):
        return {"ok": False, "error": "wasm_compile_failed", "compile": comp, "lowering": lowered.to_dict()}
    if emit_llvm is not None:
        emit_llvm = Path(emit_llvm)
        emit_llvm.parent.mkdir(parents=True, exist_ok=True)
        emit_llvm.write_text(lowered.artifact.llvm_ir, encoding="utf-8")
    return {
        "ok": True,
        "contract": CONTRACT,
        "entry": entry,
        "target": lowered.artifact.target,
        "export": lowered.artifact.export_name,
        "optimization": optimization,
        "wasm": str(output),
        "llvm_ir": str(emit_llvm) if emit_llvm else None,
        "host_imports_required": lowered.artifact.host_imports_required,
        "function_count": len(report.cfg_functions),
    }
