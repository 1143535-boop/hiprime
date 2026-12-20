from __future__ import annotations
from .invariants import require as _require
from .c11_checked_int import eval_checked_int64, validate_int64_argument

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any
import tempfile

from .own_language import FrontendReport, FunctionAst, ExprAst, StmtAst, parse_own_source
from .cfg_ssa import lower_typed_semantic_function, verify_cfg_ssa, eval_semantic_function, eval_cfg, CFGFunction
from .backend import lower_cfg_to_c, compile_c_artifact, run_compiled, available_c_compilers, BackendArtifact

E2E_CONTRACT = "OWN_LANGUAGE_END_TO_END_R1"


@dataclass
class E2EDiagnostic:
    code: str
    severity: str
    message: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class E2ECompileReport:
    source_name: str
    frontend: FrontendReport
    cfg: CFGFunction | None = None
    backend: BackendArtifact | None = None
    diagnostics: list[E2EDiagnostic] = field(default_factory=list)
    unsupported: list[dict[str, Any]] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return (
            self.frontend.accepted
            and self.cfg is not None
            and self.backend is not None
            and not self.unsupported
            and not any(d.severity == "error" for d in self.diagnostics)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract": E2E_CONTRACT,
            "source_name": self.source_name,
            "accepted": self.accepted,
            "frontend": self.frontend.to_dict(),
            "cfg": self.cfg.to_dict() if self.cfg else None,
            "backend": self.backend.to_dict() if self.backend else None,
            "diagnostics": [asdict(x) for x in self.diagnostics],
            "unsupported": self.unsupported,
        }


def _type_accepts(value: Any, typ: str) -> bool:
    if typ == "Int":
        return isinstance(value, int) and not isinstance(value, bool)
    if typ == "Bool":
        return isinstance(value, bool)
    if typ == "Void":
        return value is None
    return False


def _eval_ast_expr(expr: ExprAst, env: dict[str, Any]) -> Any:
    if expr.kind in {"int", "bool", "string"}:
        return expr.value
    if expr.kind == "var":
        return env[expr.name]
    if expr.kind == "binary":
        a = _eval_ast_expr(expr.args[0], env)
        b = _eval_ast_expr(expr.args[1], env)
        if expr.op == "add":
            return eval_checked_int64("add", a, b)
        if expr.op == "sub":
            return eval_checked_int64("sub", a, b)
        if expr.op == "mul":
            return eval_checked_int64("mul", a, b)
        if expr.op == "eq":
            return a == b
    raise RuntimeError(f"unsupported AST expression {expr.kind}:{expr.op}")


def eval_source_ast_function(fn: FunctionAst, args: dict[str, Any]) -> Any:
    """Independent source-level evaluator for the finite executable R1 subset."""
    env: dict[str, Any] = {}
    for p in fn.params:
        if p.name not in args:
            raise ValueError(f"missing argument {p.name}")
        if not _type_accepts(args[p.name], p.type_text):
            raise TypeError(f"argument {p.name} is not {p.type_text}")
        env[p.name] = validate_int64_argument(args[p.name]) if p.type_text == "Int" else args[p.name]

    def seq(stmts: list[StmtAst]) -> tuple[bool, Any]:
        for stmt in stmts:
            if stmt.kind == "decl":
                _require((stmt.expr is not None))
                env[stmt.name] = _eval_ast_expr(stmt.expr, env)
            elif stmt.kind == "assign":
                _require((stmt.expr is not None))
                env[stmt.name] = _eval_ast_expr(stmt.expr, env)
            elif stmt.kind == "if":
                _require((stmt.expr is not None))
                taken = stmt.then_body if _eval_ast_expr(stmt.expr, env) else stmt.else_body
                returned, value = seq(taken)
                if returned:
                    return True, value
            elif stmt.kind == "return":
                return True, None if stmt.expr is None else _eval_ast_expr(stmt.expr, env)
            else:
                raise RuntimeError(f"unsupported AST statement {stmt.kind}")
        return False, None

    returned, value = seq(fn.body)
    if fn.return_type != "Void" and not returned:
        raise RuntimeError("non-Void function did not return")
    return value


def _runtime_subset_checks(report: FrontendReport) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if report.module is None:
        return out
    if report.module.imports:
        out.append({
            "kind": "runtime_import_resolution",
            "imports": list(report.module.imports),
            "reason": "OWN_LANGUAGE_END_TO_END_R1 has no cross-file module linker yet",
        })
    if len(report.module.functions) != 1:
        out.append({
            "kind": "multi_function_program",
            "count": len(report.module.functions),
            "reason": "R1 process ABI compiles exactly one function; function calls/linking are deferred",
        })
    for fn in report.module.functions:
        if fn.effects:
            out.append({
                "kind": "runtime_effect_execution",
                "function": fn.name,
                "effects": list(fn.effects),
                "reason": "effect declarations are semantically modeled, but R1 executable MVP proves pure synchronous execution only",
            })
        if fn.capabilities:
            out.append({
                "kind": "runtime_capability_provider",
                "function": fn.name,
                "capabilities": list(fn.capabilities),
                "reason": "R1 executable MVP has no ambient capability provider",
            })
        if fn.domain != "cpu":
            out.append({
                "kind": "runtime_execution_domain",
                "function": fn.name,
                "domain": fn.domain,
                "reason": "R1 executable backend proves host CPU execution only",
            })
        types = {fn.return_type} | {p.type_text for p in fn.params}
        for typ in sorted(types):
            if typ not in {"Int", "Bool", "Void"}:
                out.append({
                    "kind": "runtime_type",
                    "function": fn.name,
                    "type": typ,
                    "reason": "portable C R1 executable ABI supports Int/Bool/Void only",
                })
    return out


def compile_own_source(source: str, source_name: str = "<memory>") -> E2ECompileReport:
    front = parse_own_source(source, source_name)
    report = E2ECompileReport(source_name, front)
    if not front.accepted:
        report.diagnostics.append(E2EDiagnostic("FRONTEND_REJECTED", "error", "source did not pass OWN_LANGUAGE_FRONTEND_R1"))
        return report

    report.unsupported.extend(_runtime_subset_checks(front))
    if report.unsupported:
        return report

    fn = front.semantic_functions[0]
    low = lower_typed_semantic_function(fn)
    if not low.accepted or low.function is None:
        report.diagnostics.append(E2EDiagnostic(
            "CFG_LOWERING_REJECTED", "error", "Typed Semantic IR did not lower to verified CFG/SSA",
            {"diagnostics": [asdict(x) for x in low.diagnostics], "unsupported": low.unsupported},
        ))
        return report
    verified = verify_cfg_ssa(low.function)
    if not verified["accepted"]:
        report.diagnostics.append(E2EDiagnostic("CFG_VERIFY_REJECTED", "error", "CFG/SSA verifier rejected lowered function", {"diagnostics": verified["diagnostics"]}))
        return report
    report.cfg = low.function

    back = lower_cfg_to_c(low.function)
    if not back.accepted or back.artifact is None:
        report.diagnostics.append(E2EDiagnostic(
            "BACKEND_LOWERING_REJECTED", "error", "verified CFG did not lower to portable C backend",
            {"diagnostics": [asdict(x) for x in back.diagnostics], "unsupported": back.unsupported},
        ))
        return report
    report.backend = back.artifact
    return report


def run_end_to_end_case(report: E2ECompileReport, args: dict[str, Any], compiler: str) -> dict[str, Any]:
    if not report.accepted or report.cfg is None or report.backend is None or report.frontend.module is None:
        return {"ok": False, "error": "compile_report_not_accepted"}
    source_fn = report.frontend.module.functions[0]
    sem_fn = report.frontend.semantic_functions[0]
    source_result = eval_source_ast_function(source_fn, args)
    semantic_result = eval_semantic_function(sem_fn, args)
    cfg_result = eval_cfg(report.cfg, args)
    with tempfile.TemporaryDirectory(prefix="own_language_e2e_") as td:
        compiled = compile_c_artifact(report.backend, compiler, Path(td))
        binary = run_compiled(compiled, report.backend, args)
    expected_effects: list[str] = []
    ok = (
        binary.get("ok") is True
        and source_result == semantic_result == cfg_result == binary.get("result")
        and binary.get("effects") == expected_effects
    )
    return {
        "ok": ok,
        "args": args,
        "source": source_result,
        "semantic_ir": semantic_result,
        "cfg": cfg_result,
        "executable": binary.get("result"),
        "effects": binary.get("effects"),
        "compiler": compiler,
        "binary_ok": binary.get("ok", False),
        "stderr": binary.get("stderr", ""),
    }


def available_e2e_compilers(limit: int = 2) -> list[str]:
    return available_c_compilers()[:limit]


def build_own_executable(source: str, output: Path, *, source_name: str = "<memory>", compiler: str | None = None, emit_c: Path | None = None) -> dict[str, Any]:
    """Materialize the finite R1 own-language executable MVP as a real file."""
    from .output_paths import output_error
    conflict = output_error((("output", output), ("emit_c", emit_c)))
    if conflict is not None:
        return conflict
    import shutil
    report = compile_own_source(source, source_name)
    if not report.accepted or report.backend is None:
        return {"ok": False, "report": report.to_dict(), "error": "source_not_in_executable_r1"}
    choices = available_c_compilers()
    selected = compiler or (choices[0] if choices else None)
    if selected is None:
        return {"ok": False, "report": report.to_dict(), "error": "no_c_compiler"}
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="own_language_build_") as td:
        compiled = compile_c_artifact(report.backend, selected, Path(td))
        if not compiled.get("ok"):
            return {"ok": False, "report": report.to_dict(), "error": "c_compile_failed", "stderr": compiled.get("stderr", ""), "compiler": selected}
        shutil.copy2(compiled["exe_path"], output)
        output.chmod(output.stat().st_mode | 0o111)
        if emit_c is not None:
            emit_c = Path(emit_c)
            emit_c.parent.mkdir(parents=True, exist_ok=True)
            emit_c.write_text(report.backend.source, encoding="utf-8")
    return {
        "ok": True,
        "contract": E2E_CONTRACT,
        "source_name": source_name,
        "compiler": selected,
        "output": str(output),
        "emit_c": str(emit_c) if emit_c is not None else None,
        "param_order": report.backend.param_order,
        "return_type": report.backend.return_type,
    }
