from __future__ import annotations

from dataclasses import dataclass, field, asdict
from copy import deepcopy
from typing import Any

from .cfg_ssa import CFGFunction, Instruction, verify_cfg_ssa

OPTIMIZER_CONTRACT = "GPC-09_VERIFIED_SSA_OPTIMIZER_R1"
PURE_OPS = {"const", "bind", "assign", "add", "sub", "mul", "div", "rem", "band", "bor", "bxor", "shl", "shr", "eq", "ne", "lt", "le", "gt", "ge", "phi"}
SCALAR_OPS = {"add", "sub", "mul", "div", "rem", "band", "bor", "bxor", "shl", "shr", "eq", "ne", "lt", "le", "gt", "ge"}
# REV89: checked Int64 add/sub/mul trap on overflow (REV67), so an unfolded one is an
# observable operation: it is never dead-eliminated and keeps its operands live.
TRAPPING_OPS = {"add", "sub", "mul", "div", "rem", "shl", "shr"}  # REV90: / and % trap on zero and INT64_MIN/-1
I64_MIN = -(1 << 63)
I64_MAX = (1 << 63) - 1


@dataclass
class OptimizationEvent:
    function: str
    block: str
    result: str
    before: str
    after: str
    reason: str


@dataclass
class OptimizationReport:
    original: CFGFunction
    optimized: CFGFunction | None
    events: list[OptimizationEvent] = field(default_factory=list)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    unsupported: list[dict[str, Any]] = field(default_factory=list)
    static_before: int = 0
    static_after: int = 0

    @property
    def accepted(self) -> bool:
        return self.optimized is not None and not self.unsupported and not self.diagnostics

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract": OPTIMIZER_CONTRACT,
            "accepted": self.accepted,
            "events": [asdict(x) for x in self.events],
            "diagnostics": self.diagnostics,
            "unsupported": self.unsupported,
            "static_before": self.static_before,
            "static_after": self.static_after,
            "static_reduction": self.static_before - self.static_after,
        }


def _const_eval(op: str, a: Any, b: Any, typ: str) -> Any | None:
    try:
        if op == "add": v = a + b
        elif op == "sub": v = a - b
        elif op == "mul": v = a * b
        elif op in {"div", "rem", "band", "bor", "bxor", "shl", "shr"}:
            from .c11_checked_int import eval_checked_int64
            v = eval_checked_int64(op, a, b)   # raises on DIV_ZERO / overflow -> not folded
        elif op == "eq": return a == b
        elif op == "ne": return a != b
        elif op == "lt": return a < b
        elif op == "le": return a <= b
        elif op == "gt": return a > b
        elif op == "ge": return a >= b
        else: return None
    except Exception:
        return None
    if typ == "Int" and (not isinstance(v, int) or isinstance(v, bool) or v < I64_MIN or v > I64_MAX):
        return None
    return v


def _rewrite_const(ins: Instruction, value: Any) -> None:
    ins.op = "const"
    ins.args = []
    ins.literal = value
    ins.phi_inputs = {}


def _rewrite_bind(ins: Instruction, source: str) -> None:
    ins.op = "bind"
    ins.args = [source]
    ins.literal = None
    ins.phi_inputs = {}


def _static_scalar_ops(fn: CFGFunction) -> int:
    return sum(1 for b in fn.blocks for ins in b.instructions if ins.op in SCALAR_OPS)


def optimize_cfg(fn: CFGFunction) -> OptimizationReport:
    base_check = verify_cfg_ssa(fn, include_maps=False)
    report = OptimizationReport(deepcopy(fn), None, static_before=_static_scalar_ops(fn))
    if not base_check.get("accepted"):
        report.diagnostics.append({"code": "INVALID_INPUT_CFG", "detail": base_check.get("diagnostics", [])})
        return report

    out = deepcopy(fn)
    known: dict[str, tuple[str, Any]] = {}

    # Deliberately local and conservative: calls/tasks/variants remain opaque barriers.
    for b in out.blocks:
        for ins in b.instructions:
            if not ins.result:
                continue
            typ = out.values[ins.result].type
            before = ins.op
            if ins.op == "const":
                known[ins.result] = (typ, ins.literal)
                continue
            if ins.op in {"bind", "assign"} and len(ins.args) == 1 and ins.args[0] in known:
                value = known[ins.args[0]][1]
                _rewrite_const(ins, value)
                known[ins.result] = (typ, value)
                report.events.append(OptimizationEvent(fn.name, b.id, ins.result, before, "const", "constant propagation through SSA copy"))
                continue
            if ins.op in SCALAR_OPS and len(ins.args) == 2:
                a, c = ins.args
                if a in known and c in known:
                    value = _const_eval(ins.op, known[a][1], known[c][1], typ)
                    if value is not None:
                        _rewrite_const(ins, value)
                        known[ins.result] = (typ, value)
                        report.events.append(OptimizationEvent(fn.name, b.id, ins.result, before, "const", "constant folding"))
                        continue
                # Safe identities for the current exact Int/Bool scalar contract.
                ka = known.get(a, (None, None))[1] if a in known else None
                kc = known.get(c, (None, None))[1] if c in known else None
                alias = None
                if ins.op == "add" and kc == 0: alias = a
                elif ins.op == "add" and ka == 0: alias = c
                elif ins.op == "sub" and kc == 0: alias = a
                elif ins.op == "mul" and kc == 1: alias = a
                elif ins.op == "mul" and ka == 1: alias = c
                elif ins.op == "mul" and (kc == 0 or ka == 0):
                    _rewrite_const(ins, 0)
                    known[ins.result] = (typ, 0)
                    report.events.append(OptimizationEvent(fn.name, b.id, ins.result, before, "const", "x*0 identity"))
                    continue
                elif a == c and ins.op in {"eq", "le", "ge"}:
                    _rewrite_const(ins, True)
                    known[ins.result] = (typ, True)
                    report.events.append(OptimizationEvent(fn.name, b.id, ins.result, before, "const", "reflexive comparison"))
                    continue
                elif a == c and ins.op in {"ne", "lt", "gt"}:
                    _rewrite_const(ins, False)
                    known[ins.result] = (typ, False)
                    report.events.append(OptimizationEvent(fn.name, b.id, ins.result, before, "const", "irreflexive comparison"))
                    continue
                if alias is not None:
                    _rewrite_bind(ins, alias)
                    if alias in known:
                        known[ins.result] = known[alias]
                    report.events.append(OptimizationEvent(fn.name, b.id, ins.result, before, "bind", "algebraic identity"))
                    continue
            if ins.op == "phi":
                vals = [known.get(v) for v in ins.phi_inputs.values()]
                if vals and all(x is not None and x == vals[0] for x in vals):
                    value = vals[0][1]
                    # Keep phi form: predecessor structure remains independently checkable.
                    known[ins.result] = (typ, value)

    # Mark live values backwards from control-flow outputs and all opaque/effectful operations.
    defs: dict[str, Instruction] = {}
    roots: set[str] = set()
    for b in out.blocks:
        for ins in b.instructions:
            if ins.result:
                defs[ins.result] = ins
            if ins.op not in PURE_OPS or ins.op in TRAPPING_OPS:
                roots.update(ins.args)
                roots.update(ins.phi_inputs.values())
                if ins.result:
                    roots.add(ins.result)
        t = b.terminator
        if t:
            if t.cond: roots.add(t.cond)
            if t.value: roots.add(t.value)

    live = set(roots)
    stack = list(roots)
    while stack:
        v = stack.pop()
        ins = defs.get(v)
        if ins is None:
            continue
        deps = list(ins.args) + list(ins.phi_inputs.values())
        for d in deps:
            if d not in live:
                live.add(d); stack.append(d)

    for b in out.blocks:
        kept = []
        for ins in b.instructions:
            if ins.result and ins.op in PURE_OPS and ins.op not in TRAPPING_OPS and ins.result not in live:
                report.events.append(OptimizationEvent(fn.name, b.id, ins.result, ins.op, "removed", "dead pure SSA value"))
                continue
            kept.append(ins)
        b.instructions = kept
        for i, ins in enumerate(b.instructions):
            if ins.result in out.values:
                out.values[ins.result].def_index = i
                out.values[ins.result].def_block = b.id

    final_check = verify_cfg_ssa(out, include_maps=False)
    if not final_check.get("accepted"):
        report.diagnostics.append({"code": "OPTIMIZED_CFG_INVALID", "detail": final_check.get("diagnostics", [])})
        return report
    report.optimized = out
    report.static_after = _static_scalar_ops(out)
    return report


def dynamic_scalar_cost(cfgs: dict[str, CFGFunction], entry: str, args: dict[str, Any]) -> tuple[Any, int]:
    cost = 0
    def call(can: str, values: dict[str, Any]):
        nonlocal cost
        fn = cfgs[can]; vals: dict[str, Any] = {}
        for vid in fn.params:
            vals[vid] = values[fn.values[vid].source_name]
        by = {b.id: b for b in fn.blocks}; cur = fn.entry; prev = None; steps = 0
        while True:
            steps += 1
            if steps > 100000: raise RuntimeError("optimizer cost evaluator step bound exceeded")
            b = by[cur]
            vals.update({ins.result: vals[ins.phi_inputs[prev]] for ins in b.instructions if ins.op == "phi"})
            for ins in b.instructions:
                if ins.op == "phi": continue
                elif ins.op == "const": vals[ins.result] = ins.literal
                elif ins.op in {"bind", "assign"}: vals[ins.result] = vals[ins.args[0]]
                elif ins.op in SCALAR_OPS:
                    cost += 1
                    a = vals[ins.args[0]]; c = vals[ins.args[1]]
                    if ins.op in {"div", "rem", "band", "bor", "bxor", "shl", "shr"}:
                        from .c11_checked_int import eval_checked_int64
                        vals[ins.result] = eval_checked_int64(ins.op, a, c); continue
                    vals[ins.result] = {
                        "add": lambda: a + c, "sub": lambda: a - c, "mul": lambda: a * c,
                        "eq": lambda: a == c, "ne": lambda: a != c, "lt": lambda: a < c,
                        "le": lambda: a <= c, "gt": lambda: a > c, "ge": lambda: a >= c,
                    }[ins.op]()
                elif ins.op == "call":
                    target = cfgs[str(ins.literal)]; argv = [vals[x] for x in ins.args]
                    vals[ins.result] = call(str(ins.literal), {target.values[v].source_name: a for v, a in zip(target.params, argv)})
                else:
                    raise RuntimeError(f"optimizer R1 cost model unsupported op {ins.op}")
            t = b.terminator
            if t.kind == "return": return (vals[t.value] if t.value else None)
            if t.kind == "branch": cost += 1
            prev = cur; cur = t.target if t.kind == "jump" else (t.true if vals[t.cond] else t.false)
    result = call(entry, args)
    return result, cost


def optimize_program_report(report):
    from .own_language_program import _build_artifact
    out = deepcopy(report)
    cfgs = {}
    summaries = {}
    for can, fn in report.cfg_functions.items():
        r = optimize_cfg(fn)
        summaries[can] = r.to_dict()
        if not r.accepted:
            return None, {"ok": False, "function": can, "optimization": r.to_dict()}
        cfgs[can] = r.optimized
    out.cfg_functions = cfgs
    signatures = report.artifact.signature_manifest if report.artifact is not None else {}
    out.artifact = _build_artifact(report.entry, signatures, cfgs, report.type_defs, report.generic_specializations, report.cleanup_manifest)
    return out, {"ok": True, "functions": summaries}


def build_optimized_program_executable(sources: dict[str, str], entry: str, output, *, compiler: str | None = None, emit_c=None, link_inputs=None, c_opt: str = "-O0"):
    from pathlib import Path
    import shutil, tempfile
    from .own_language_program import compile_own_program, available_program_compilers, compile_program_artifact
    from .output_paths import output_error
    conflict = output_error((("output", output), ("emit_c", emit_c)),
                            (("link_inputs", p) for p in (link_inputs or ())))
    if conflict is not None:
        return conflict
    report = compile_own_program(sources, entry)
    if not report.accepted or report.artifact is None:
        return {"ok": False, "error": "program_not_in_supported_subset", "report": report.to_dict()}
    optimized, meta = optimize_program_report(report)
    if optimized is None or optimized.artifact is None:
        return {"ok": False, "error": "optimization_failed", "optimization": meta}
    choices = available_program_compilers(3); selected = compiler or (choices[0] if choices else None)
    if selected is None: return {"ok": False, "error": "no_c_compiler"}
    links = [Path(x) for x in (link_inputs or [])]
    missing = [str(x) for x in links if not x.is_file()]
    if missing: return {"ok": False, "error": "missing_link_input", "missing": missing}
    output = Path(output); output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="own_program_opt_build_") as td:
        comp = compile_program_artifact(optimized.artifact, selected, Path(td), links, c_opt=c_opt)
        if not comp["ok"]:
            return {"ok": False, "error": "c_compile_failed", "compile": comp, "optimization": meta}
        shutil.copy2(comp["exe"], output)
    if emit_c is not None:
        emit_c = Path(emit_c); emit_c.parent.mkdir(parents=True, exist_ok=True); emit_c.write_text(optimized.artifact.source, encoding="utf-8")
    return {
        "ok": True,
        "contract": OPTIMIZER_CONTRACT,
        "entry": entry,
        "compiler": selected,
        "executable": str(output),
        "c_source": str(emit_c) if emit_c else None,
        "function_count": len(optimized.cfg_functions),
        "modules": sorted(optimized.modules),
        "link_inputs": [str(x) for x in links],
        "optimization": meta,
    }
