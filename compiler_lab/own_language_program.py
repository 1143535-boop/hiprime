from __future__ import annotations

from .c11_checked_int import checked_arithmetic, checked_division, checked_shift, BITWISE_C, c11_int_literal, eval_checked_int64, validate_int64_argument

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any
import errno
import re
import shutil
import subprocess
import tempfile
from copy import deepcopy
from contextvars import ContextVar

from .own_language import ModuleAst, FunctionAst, TypeAst, RecordAst, ExprAst, StmtAst, FrontendDiagnostic, parse_own_syntax
from .cfg_ssa import CFGFunction, lower_typed_semantic_function, verify_cfg_ssa, compute_dominators
from .pcr2_05c_collection_algorithms import expand_collection_algorithms

PROGRAM_CONTRACT = "OWN_LANGUAGE_PROGRAM_LINKING_R1"
SUPPORTED_TYPES = {"Int", "Bool", "Void"}
GPC03_CONTRACT = "GPC-03_ALGEBRAIC_DATA_OPTION_MATCH_R1"
GPC04_CONTRACT = "GPC-04_CONSTRAINED_GENERICS_R1"
GPC05_CONTRACT = "GPC-05_TYPED_ERRORS_CLEANUP_R1"
GPC06_CONTRACT = "GPC-06_STRUCTURED_CONCURRENCY_R1"
GPC07_CONTRACT = "GPC-07_FFI_ABI_LAYOUT_R1"
R2G01_CONTRACT = "PCR2-01_VALUE_RECORDS_FIXED_ARRAYS_R1"
PCR202C_CONTRACT = "PCR2-02C_VEC_SLICE_SOURCE_E2E_R1"
PCR203B_CONTRACT = "PCR2-03B_BYTES_TEXT_SOURCE_E2E_R1"
PCR204C_CONTRACT = "PCR2-04C_FILE_SOURCE_NATIVE_E2E_R1"
TEXT_BYTES_INLINE_CAPACITY = 64

# R1 generic constraints are compile-time capability sets, not class inheritance.
GENERIC_CONSTRAINT_CAPABILITIES = {
    "Value": {"value"},
    "Eq": {"value", "eq"},
    "Order": {"value", "eq", "order"},
    "Number": {"value", "eq", "order", "arith"},
}
GENERIC_CONSTRAINT_TYPES = {
    "Value": ("Int", "Bool"),
    "Eq": ("Int", "Bool"),
    "Order": ("Int",),
    "Number": ("Int",),
}


@dataclass
class ProgramDiagnostic:
    code: str
    severity: str
    message: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProgramArtifact:
    contract: str
    language: str
    c_standard: str
    source: str
    entry: str
    function_order: list[str]
    signature_manifest: dict[str, Any]
    cfg_manifest: dict[str, Any]
    type_manifest: dict[str, Any] = field(default_factory=dict)
    specialization_manifest: dict[str, Any] = field(default_factory=dict)
    cleanup_manifest: dict[str, Any] = field(default_factory=dict)
    abi_manifest: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProgramReport:
    entry: str
    modules: dict[str, ModuleAst] = field(default_factory=dict)
    semantic_functions: dict[str, dict[str, Any]] = field(default_factory=dict)
    cfg_functions: dict[str, CFGFunction] = field(default_factory=dict)
    artifact: ProgramArtifact | None = None
    diagnostics: list[ProgramDiagnostic] = field(default_factory=list)
    unsupported: list[dict[str, Any]] = field(default_factory=list)
    call_graph: dict[str, list[str]] = field(default_factory=dict)
    type_defs: dict[str, dict[str, Any]] = field(default_factory=dict)
    generic_specializations: dict[str, dict[str, Any]] = field(default_factory=dict)
    cleanup_manifest: dict[str, Any] = field(default_factory=dict)
    ffi_manifest: dict[str, Any] = field(default_factory=dict)

    @property
    def accepted(self) -> bool:
        return bool(self.modules) and self.artifact is not None and not self.unsupported and not any(d.severity == "error" for d in self.diagnostics)

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract": PROGRAM_CONTRACT,
            "entry": self.entry,
            "accepted": self.accepted,
            "modules": {k: asdict(v) for k, v in sorted(self.modules.items())},
            "semantic_functions": self.semantic_functions,
            "cfg_functions": {k: v.to_dict() for k, v in sorted(self.cfg_functions.items())},
            "artifact": self.artifact.to_dict() if self.artifact else None,
            "diagnostics": [asdict(x) for x in self.diagnostics],
            "unsupported": self.unsupported,
            "call_graph": self.call_graph,
            "type_defs": self.type_defs,
            "generic_specializations": self.generic_specializations,
            "cleanup_manifest": self.cleanup_manifest,
            "ffi_manifest": self.ffi_manifest,
        }


def _canonical(module: str, fn: str) -> str:
    return f"{module}.{fn}"


def _outcome_type(value_type: str, error_type: str) -> str:
    return f"Outcome<{value_type}, {error_type}>"


def _outcome_parts(t: str) -> tuple[str, str] | None:
    if not t.startswith("Outcome<") or not t.endswith(">"):
        return None
    body=t[len("Outcome<"):-1]
    depth=0
    for i,ch in enumerate(body):
        if ch=="<": depth+=1
        elif ch==">": depth-=1
        elif ch=="," and depth==0:
            a=body[:i].strip(); b=body[i+1:].strip()
            return (a,b) if a and b else None
    return None


def _throw_effects(effects: list[str] | tuple[str,...]) -> list[str]:
    return [e[len("throw:"):] for e in effects if e.startswith("throw:")]


def _throw_type_from_sig(sig: dict[str, Any]) -> str | None:
    xs=_throw_effects(sig.get("effects",[]))
    return xs[0] if len(xs)==1 else None


def _runtime_return_type(sig: dict[str, Any]) -> str:
    err=_throw_type_from_sig(sig)
    return _outcome_type(sig["return_type"], err) if err else sig["return_type"]


def _option_inner(t: str) -> str | None:
    if not t.startswith("Option<") or not t.endswith(">"):
        return None
    inner=t[len("Option<"):-1].strip()
    return inner or None


def _task_type(callee: str) -> str:
    return f"Task<{callee}>"


def _task_target(t: str) -> str | None:
    if not t.startswith("Task<") or not t.endswith(">"):
        return None
    inner=t[len("Task<"):-1].strip()
    return inner or None


def _normalize_type(t: str, module: str, type_defs: dict[str, dict[str, Any]]) -> str:
    if t in SUPPORTED_TYPES or t in {"Text","Bytes","File","FileError"}:
        return t
    parts=_split_generic_type(t)
    if parts is not None and parts[0] == "Array" and len(parts[1]) == 2:
        elem=_normalize_type(parts[1][0],module,type_defs)
        try: n=int(parts[1][1])
        except ValueError: return t
        return f"Array<{elem}, {n}>"
    if parts is not None and parts[0] in {"Vec","Slice","MutSlice"} and len(parts[1]) == 1:
        elem=_normalize_type(parts[1][0],module,type_defs)
        return f"{parts[0]}<{elem}>"
    outcome=_outcome_parts(t)
    if outcome is not None:
        return _outcome_type(_normalize_type(outcome[0],module,type_defs), _normalize_type(outcome[1],module,type_defs))
    inner=_option_inner(t)
    if inner is not None:
        return f"Option<{_normalize_type(inner,module,type_defs)}>"
    if t in type_defs:
        return t
    can=f"{module}.{t}"
    if can in type_defs:
        return can
    return t


def _variant_spec(t: str, type_defs: dict[str, dict[str, Any]]) -> list[dict[str, Any]] | None:
    outcome=_outcome_parts(t)
    if outcome is not None:
        return [
            {"name":"ok","payload_type":outcome[0],"tag":0},
            {"name":"err","payload_type":outcome[1],"tag":1},
        ]
    inner=_option_inner(t)
    if inner is not None:
        return [
            {"name":"none","payload_type":None,"tag":0},
            {"name":"some","payload_type":inner,"tag":1},
        ]
    row=type_defs.get(t)
    if row is None or row.get("kind","sum") != "sum":
        return None
    return list(row.get("variants",[]))


def _array_parts(t: str) -> tuple[str, int] | None:
    parts=_split_generic_type(t)
    if parts is None or parts[0] != "Array" or len(parts[1]) != 2:
        return None
    try: n=int(parts[1][1])
    except ValueError: return None
    return parts[1][0], n

def _unary_generic_inner(t: str, name: str) -> str | None:
    parts=_split_generic_type(t)
    if parts is None or parts[0] != name or len(parts[1]) != 1:
        return None
    return parts[1][0]

def _vec_inner(t: str) -> str | None:
    return _unary_generic_inner(t, "Vec")

def _bounded_vec_call(sig: dict[str, Any]) -> bool:
    """Finite synchronous internal Vec borrowing/transfer and owned return ABI."""
    return (sig.get("extern_abi") is None and not sig.get("generic_params")
            and not sig.get("effects") and not sig.get("capabilities")
            and sig.get("domain") == "cpu" and sig["return_type"] in {"Int", "Bool", "Vec<Int>"}
            and (sig["return_type"] == "Vec<Int>" or any(p["type"] == "Vec<Int>" for p in sig["params"]))
            and not (sig["return_type"] == "Vec<Int>" and sig.get("generic_origin"))
            and all((p["type"] == "Vec<Int>" and p["mode"] in {"read", "mut", "take"})
                    or (p["type"] in {"Int", "Bool"} and p["mode"] == "read")
                    for p in sig["params"]))


def _borrow_call_scalar(expr: ExprAst) -> bool:
    # No effectful argument evaluation across the borrow boundary. Arithmetic
    # and comparisons are still checked by the ordinary semantic lowerer.
    return (expr.kind in {"int", "bool", "var"}
            or (expr.kind == "binary" and all(_borrow_call_scalar(a) for a in expr.args)))


def _call_argument_resources(expr: ExprAst, env: dict[str, Any]) -> set[str]:
    """Conservative lexical owner references, including named slice aliases."""
    names: set[str] = set()
    name = expr.name or ""
    if expr.kind == "call" and "." in name:
        name = name.split(".", 1)[0]
    elif expr.kind != "var":
        name = ""
    if name in env:
        meta = env[name]
        if _vec_inner(meta.get("type", "")) is not None:
            names.add(name)
        if meta.get("slice_owner") is not None:
            names.add(meta["slice_owner"])
    for child in expr.args:
        names.update(_call_argument_resources(child, env))
    return names


def _slice_inner(t: str) -> str | None:
    return _unary_generic_inner(t, "Slice")

def _mut_slice_inner(t: str) -> str | None:
    return _unary_generic_inner(t, "MutSlice")


def _is_runtime_type(t: str, type_defs: dict[str, dict[str, Any]]) -> bool:
    if t in SUPPORTED_TYPES or t in {"Text","Bytes","File","FileError"}:
        return True
    arr=_array_parts(t)
    if arr is not None:
        elem,n=arr
        return 1 <= n <= 16 and elem in {"Int","Bool"}
    if t == "ReadIter<Int>":
        return True
    for kind,inner in (("Vec",_vec_inner(t)),("Slice",_slice_inner(t)),("MutSlice",_mut_slice_inner(t))):
        if inner is not None:
            return inner == "Int"
    outcome=_outcome_parts(t)
    if outcome is not None:
        return _is_runtime_type(outcome[0],type_defs) and _is_runtime_type(outcome[1],type_defs)
    inner=_option_inner(t)
    if inner is not None:
        return _is_runtime_type(inner,type_defs) and inner != "Void"
    row=type_defs.get(t)
    if row is None or row.get("generic_params"):
        return False
    if row.get("kind","sum") == "record":
        return 1 <= len(row.get("fields",[])) <= 8 and all(f.get("type") in {"Int","Bool"} for f in row.get("fields",[]))
    return all(v.get("payload_type") in {None,"Int","Bool"} for v in row.get("variants",[]))


def _constructor_info(raw: str, current_module: str, imports: set[str], type_defs: dict[str, dict[str, Any]], diags: list[ProgramDiagnostic]) -> tuple[str, dict[str, Any]] | None:
    if "." not in raw:
        return None
    prefix, variant = raw.rsplit(".",1)
    if prefix == "Option":
        return "Option<?>", {"name":variant}
    typ=_normalize_type(prefix,current_module,type_defs)
    if typ not in type_defs and "." in prefix:
        typ=prefix
    row=type_defs.get(typ)
    if row is None or row.get("kind","sum") != "sum":
        return None
    owner=row["module"]
    if owner != current_module:
        if owner not in imports:
            diags.append(ProgramDiagnostic("MODULE_NOT_IMPORTED","error",f"{owner} is not imported by {current_module}",{"module":owner,"caller_module":current_module}))
            return typ,{"name":variant,"invalid":True}
        if not row.get("exported"):
            diags.append(ProgramDiagnostic("TYPE_NOT_EXPORTED","error",f"{typ} is private",{"type":typ}))
            return typ,{"name":variant,"invalid":True}
    for v in row.get("variants",[]):
        if v["name"] == variant:
            return typ,v
    diags.append(ProgramDiagnostic("UNKNOWN_VARIANT","error",f"{variant} is not a variant of {typ}",{"type":typ,"variant":variant}))
    return typ,{"name":variant,"invalid":True}


def _record_constructor_info(raw: str, current_module: str, imports: set[str], type_defs: dict[str, dict[str, Any]], diags: list[ProgramDiagnostic]) -> tuple[str, dict[str, Any]] | None:
    typ=_normalize_type(raw,current_module,type_defs)
    if typ not in type_defs and "." in raw:
        typ=raw
    row=type_defs.get(typ)
    if row is None or row.get("kind") != "record":
        return None
    owner=row["module"]
    if owner != current_module:
        if owner not in imports:
            diags.append(ProgramDiagnostic("MODULE_NOT_IMPORTED","error",f"{owner} is not imported by {current_module}",{"module":owner,"caller_module":current_module}))
            return typ,{**row,"invalid":True}
        if not row.get("exported"):
            diags.append(ProgramDiagnostic("TYPE_NOT_EXPORTED","error",f"{typ} is private",{"type":typ}))
            return typ,{**row,"invalid":True}
    return typ,row


def _signature(module: str, fn: FunctionAst, type_defs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    effects=[]
    for e in fn.effects:
        if e.startswith("throw:"):
            effects.append("throw:"+_normalize_type(e[len("throw:"):],module,type_defs))
        else:
            effects.append(e)
    return {
        "canonical": _canonical(module, fn.name),
        "module": module,
        "name": fn.name,
        "params": [{"name": p.name, "type": _normalize_type(p.type_text,module,type_defs), "mode": p.mode} for p in fn.params],
        "return_type": _normalize_type(fn.return_type,module,type_defs),
        "effects": effects,
        "capabilities": list(fn.capabilities),
        "domain": fn.domain,
        "exported": fn.exported,
        "generic_params": list(fn.generic_params),
        "generic_constraints": dict(fn.generic_constraints),
        "extern_abi": fn.extern_abi,
        "extern_symbol": fn.extern_symbol,
    }



def _split_generic_type(t: str) -> tuple[str, list[str]] | None:
    t=t.strip()
    if "<" not in t or not t.endswith(">"):
        return None
    head,rest=t.split("<",1); inner=rest[:-1]
    depth=0; start=0; args=[]
    for i,ch in enumerate(inner):
        if ch=="<": depth+=1
        elif ch==">": depth-=1
        elif ch=="," and depth==0:
            args.append(inner[start:i].strip()); start=i+1
    args.append(inner[start:].strip())
    return head.strip(),args


def _substitute_type(t: str, mapping: dict[str,str]) -> str:
    t=t.strip()
    if t in mapping:
        return mapping[t]
    parts=_split_generic_type(t)
    if parts is None:
        return t
    head,args=parts
    return f"{head}<" + ", ".join(_substitute_type(a,mapping) for a in args) + ">"


def _type_has_var(t: str, vars_: set[str]) -> bool:
    if t in vars_: return True
    parts=_split_generic_type(t)
    return bool(parts and any(_type_has_var(a,vars_) for a in parts[1]))


def _unify_generic_type(pattern: str, actual: str, vars_: set[str], mapping: dict[str,str], diags: list[ProgramDiagnostic], *, callee: str) -> bool:
    if pattern in vars_:
        prior=mapping.get(pattern)
        if prior is None:
            mapping[pattern]=actual; return True
        if prior != actual:
            diags.append(ProgramDiagnostic("GENERIC_INFERENCE_CONFLICT","error",f"{callee} infers {pattern} as both {prior} and {actual}",{"callee":callee,"parameter":pattern,"first":prior,"second":actual}))
            return False
        return True
    pp=_split_generic_type(pattern); aa=_split_generic_type(actual)
    if pp is not None:
        if aa is None or pp[0] != aa[0] or len(pp[1]) != len(aa[1]):
            diags.append(ProgramDiagnostic("GENERIC_PATTERN_MISMATCH","error",f"{callee} expected {pattern}, got {actual}",{"callee":callee,"pattern":pattern,"actual":actual}))
            return False
        ok=True
        for p,a in zip(pp[1],aa[1]): ok=_unify_generic_type(p,a,vars_,mapping,diags,callee=callee) and ok
        return ok
    if pattern != actual and actual != "Unknown":
        diags.append(ProgramDiagnostic("CALL_TYPE_MISMATCH","error",f"{callee} expected {pattern}, got {actual}",{"callee":callee,"expected":pattern,"actual":actual}))
        return False
    return True


def _generic_op_capability(op: str) -> str | None:
    if op in {"add","sub","mul","div","rem","band","bor","bxor","shl","shr"}: return "arith"
    if op in {"lt","le","gt","ge"}: return "order"
    if op in {"eq","ne"}: return "eq"
    return None


def _validate_generic_template(fn: FunctionAst, canonical: str, diags: list[ProgramDiagnostic], unsupported: list[dict[str,Any]]) -> None:
    params=list(fn.generic_params)
    if not params: return
    if len(params) != 1:
        unsupported.append({"kind":"generic_parameter_count","function":canonical,"count":len(params),"reason":"GPC-04 R1 proves exactly one type parameter per generic function"})
        return
    g=params[0]; constraint=fn.generic_constraints.get(g)
    if constraint is None:
        diags.append(ProgramDiagnostic("GENERIC_CONSTRAINT_REQUIRED","error",f"generic parameter {g} of {canonical} requires an explicit constraint",{"function":canonical,"parameter":g}))
        return
    if constraint not in GENERIC_CONSTRAINT_CAPABILITIES:
        diags.append(ProgramDiagnostic("UNKNOWN_GENERIC_CONSTRAINT","error",f"unknown generic constraint {constraint}",{"function":canonical,"parameter":g,"constraint":constraint}))
        return
    if not any(_type_has_var(p.type_text,{g}) for p in fn.params):
        diags.append(ProgramDiagnostic("GENERIC_TYPE_NOT_INFERABLE","error",f"{canonical} cannot infer {g} from call arguments",{"function":canonical,"parameter":g}))
    if any(p.mode != "read" for p in fn.params):
        unsupported.append({"kind":"generic_nonread_parameter","function":canonical,"reason":"GPC-04 R1 keeps generic call boundaries read-only"})
    if fn.effects or fn.capabilities or fn.domain != "cpu":
        unsupported.append({"kind":"generic_runtime_boundary","function":canonical,"reason":"GPC-04 R1 generic templates are pure synchronous CPU"})
    allowed=GENERIC_CONSTRAINT_CAPABILITIES[constraint]

    def expr_type(e: ExprAst, env: dict[str,str]) -> str:
        if e.kind=="int": return "Int"
        if e.kind=="bool": return "Bool"
        if e.kind=="string": return "Text"
        if e.kind=="var": return env.get(e.name or "","Unknown")
        if e.kind=="binary":
            a=expr_type(e.args[0],env); b=expr_type(e.args[1],env); cap=_generic_op_capability(e.op or "")
            if (_type_has_var(a,{g}) or _type_has_var(b,{g})) and cap and cap not in allowed:
                diags.append(ProgramDiagnostic("GENERIC_OPERATION_NOT_ALLOWED","error",f"{canonical}: {e.op} on {g} requires capability {cap}, but {constraint} does not provide it",{"function":canonical,"parameter":g,"constraint":constraint,"required":cap,"op":e.op}))
            return "Bool" if e.op in {"eq","ne","lt","le","gt","ge"} else (a if a==b else "Unknown")
        if e.kind=="call":
            if e.name=="Option.some" and len(e.args)==1: return f"Option<{expr_type(e.args[0],env)}>"
            if e.name=="Option.none": return "Option<?>"
            # Generic-to-generic calls are deferred in R1 to keep instantiation graph finite and explicit.
            if any(_type_has_var(expr_type(a,env),{g}) for a in e.args):
                unsupported.append({"kind":"generic_template_nested_call","function":canonical,"callee":e.name,"reason":"GPC-04 R1 proves leaf generic templates plus calls from concrete functions"})
            return "Unknown"
        return "Unknown"

    def seq(stmts: list[StmtAst], env: dict[str,str]) -> None:
        for st in stmts:
            if st.kind=="decl":
                et=expr_type(st.expr,env) if st.expr else "Unknown"; env[st.name or ""]=st.type_text or et
            elif st.kind=="assign":
                if st.expr: expr_type(st.expr,env)
            elif st.kind=="return":
                if st.expr: expr_type(st.expr,env)
            elif st.kind=="if":
                expr_type(st.expr,env); seq(st.then_body,dict(env)); seq(st.else_body,dict(env))
            elif st.kind=="while":
                expr_type(st.expr,env); seq(st.loop_body,dict(env))
            elif st.kind=="for":
                unsupported.append({"kind":"generic_for","function":canonical,"reason":"PCR2-05B supports local Vec<Int> in concrete functions"})
            elif st.kind=="match":
                mt=expr_type(st.expr,env)
                payload=g if mt==f"Option<{g}>" else "Unknown"
                for arm in st.match_arms:
                    child=dict(env)
                    if arm.bind: child[arm.bind]=payload
                    seq(arm.body,child)
    seq(fn.body,{p.name:p.type_text for p in fn.params})


def _specialize_function_ast(fn: FunctionAst, mapping: dict[str,str], specialized_name: str) -> FunctionAst:
    out=deepcopy(fn); out.name=specialized_name; out.generic_params=[]; out.generic_constraints={}
    for p in out.params: p.type_text=_substitute_type(p.type_text,mapping)
    out.return_type=_substitute_type(out.return_type,mapping)
    def walk(stmts: list[StmtAst]) -> None:
        for st in stmts:
            if st.type_text: st.type_text=_substitute_type(st.type_text,mapping)
            walk(st.then_body); walk(st.else_body); walk(st.loop_body)
            for arm in st.match_arms: walk(arm.body)
    walk(out.body)
    return out


def _generic_specialization_name(callee: str, generic_params: list[str], mapping: dict[str,str]) -> tuple[str,str]:
    module,base=callee.rsplit(".",1)
    suffix="__".join(re.sub(r"[^A-Za-z0-9_]","_",mapping[p]) for p in generic_params)
    local=f"{base}$g${suffix}"
    return f"{module}.{local}",local

def _resolve_call(raw: str, current_module: str, imports: set[str], signatures: dict[str, dict[str, Any]], diags: list[ProgramDiagnostic]) -> str | None:
    if "." in raw:
        module, name = raw.rsplit(".", 1)
        if module != current_module and module not in imports:
            diags.append(ProgramDiagnostic("MODULE_NOT_IMPORTED", "error", f"{module} is not imported by {current_module}", {"module": module, "caller_module": current_module}))
            return None
        can = _canonical(module, name)
    else:
        can = _canonical(current_module, raw)
    sig = signatures.get(can)
    if sig is None:
        diags.append(ProgramDiagnostic("UNRESOLVED_FUNCTION", "error", f"unresolved function {raw}", {"caller_module": current_module, "name": raw}))
        return None
    if sig["module"] != current_module and not sig["exported"]:
        diags.append(ProgramDiagnostic("FUNCTION_NOT_EXPORTED", "error", f"{can} is private", {"callee": can}))
        return None
    return can


def _expr_type_ir(expr: ExprAst, env: dict[str, dict[str, Any]], current_module: str, imports: set[str], signatures: dict[str, dict[str, Any]], type_defs: dict[str, dict[str, Any]], diags: list[ProgramDiagnostic], unsupported: list[dict[str, Any]], calls: set[str], expected_type: str | None = None, specializer=None, call_mode: str = "normal", *, allow_take: bool = False) -> tuple[str, dict[str, Any]]:
    if expr.kind == "int":
        return "Int", {"op": "const", "value": expr.value, "type": "Int"}
    if expr.kind == "bool":
        return "Bool", {"op": "const", "value": expr.value, "type": "Bool"}
    if expr.kind == "string":
        try:
            raw = expr.value.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            diags.append(ProgramDiagnostic("INVALID_TEXT_LITERAL","error","Text literal is not valid Unicode scalar text"))
            return "Unknown", {"op":"text_const","bytes":[],"type":"Unknown"}
        if len(raw) > TEXT_BYTES_INLINE_CAPACITY:
            unsupported.append({"kind":"text_literal_capacity","bytes":len(raw),"limit":TEXT_BYTES_INLINE_CAPACITY,"reason":"PCR2-03B finite value backend uses bounded inline Text storage"})
        return "Text", {"op": "text_const", "bytes": list(raw), "type": "Text"}
    if expr.kind == "spawn":
        if len(expr.args)!=1 or expr.args[0].kind != "call":
            diags.append(ProgramDiagnostic("SPAWN_REQUIRES_CALL","error","spawn requires a direct function call"))
            return "Unknown", {"op":"unsupported","type":"Unknown"}
        call=expr.args[0]; raw=call.name or ""
        callee=_resolve_call(raw,current_module,imports,signatures,diags)
        if callee is None:
            return "Unknown", {"op":"spawn","callee":raw,"args":[],"type":"Unknown"}
        sig=signatures[callee]; effects=list(sig.get("effects",[])); throws=_throw_effects(effects)
        if "async" not in effects:
            diags.append(ProgramDiagnostic("SPAWN_NON_ASYNC","error",f"spawn requires an async function, got {callee}",{"callee":callee}))
        extra=[e for e in effects if e!="async" and not e.startswith("throw:")]
        if extra or sig.get("capabilities") or sig.get("domain")!="cpu":
            unsupported.append({"kind":"async_runtime_boundary","callee":callee,"effects":effects,"capabilities":sig.get("capabilities",[]),"domain":sig.get("domain"),"reason":"GPC-06 R1 proves pure CPU async tasks plus at most one typed throw"})
        if len(throws)>1:
            unsupported.append({"kind":"multiple_typed_errors","callee":callee,"effects":effects})
        if sig.get("generic_params"):
            unsupported.append({"kind":"generic_async_function","callee":callee,"reason":"GPC-06 R1 defers generic async specialization"})
        if any(p["mode"]!="read" for p in sig["params"]):
            unsupported.append({"kind":"async_ownership_mode","callee":callee,"reason":"GPC-06 R1 isolates tasks by copying read-only primitive arguments"})
        arg_rows=[]; arg_types=[]
        for i,a in enumerate(call.args):
            exp=sig["params"][i]["type"] if i < len(sig["params"]) else None
            t,ir=_expr_type_ir(a,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,exp,specializer)
            arg_types.append(t); arg_rows.append(ir)
        if len(arg_types)!=len(sig["params"]):
            diags.append(ProgramDiagnostic("CALL_ARITY_MISMATCH","error",f"{callee} expects {len(sig['params'])} args, got {len(arg_types)}",{"callee":callee}))
        else:
            for i,(actual,p) in enumerate(zip(arg_types,sig["params"])):
                if actual!=p["type"] and actual!="Unknown":
                    diags.append(ProgramDiagnostic("CALL_TYPE_MISMATCH","error",f"argument {i} to {callee} is {actual}, expected {p['type']}",{"callee":callee,"index":i,"actual":actual,"expected":p["type"]}))
                if p["type"] not in {"Int","Bool"}:
                    unsupported.append({"kind":"async_argument_type","callee":callee,"type":p["type"],"reason":"GPC-06 R1 copies only primitive task arguments"})
        runtime_ret=_runtime_return_type(sig)
        if sig["return_type"] not in {"Int","Bool"}:
            unsupported.append({"kind":"async_return_type","callee":callee,"type":sig["return_type"],"reason":"GPC-06 R1 proves Int|Bool task results"})
        calls.add(callee)
        task_t=_task_type(callee)
        return task_t,{"op":"spawn","callee":callee,"args":arg_rows,"type":task_t,"result_type":runtime_ret,"effects":[]}
    if expr.kind == "await":
        if len(expr.args)!=1 or expr.args[0].kind!="var":
            diags.append(ProgramDiagnostic("AWAIT_REQUIRES_TASK_BINDING","error","await requires a task binding"))
            return "Unknown", {"op":"unsupported","type":"Unknown"}
        name=expr.args[0].name
        if name not in env:
            diags.append(ProgramDiagnostic("UNRESOLVED_NAME","error",f"unresolved task {name}",{"name":name}))
            return "Unknown", {"op":"unsupported","type":"Unknown"}
        target=_task_target(env[name].get("type",""))
        if target is None:
            diags.append(ProgramDiagnostic("AWAIT_NON_TASK","error",f"{name} is not a task",{"name":name,"type":env[name].get("type")}))
            return "Unknown", {"op":"unsupported","type":"Unknown"}
        state=env[name].get("task_state","pending")
        if state!="pending":
            diags.append(ProgramDiagnostic("TASK_ALREADY_RESOLVED","error",f"task {name} is already {state}",{"name":name,"state":state}))
        env[name]["task_state"]="awaited"
        sig=signatures[target]; ret=_runtime_return_type(sig)
        if expected_type and expected_type!=ret and expected_type!="Unknown":
            diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"await {name} yields {ret}, expected {expected_type}"))
        return ret,{"op":"await","task":{"op":"var","name":name,"type":env[name]["type"]},"callee":target,"type":ret,"effects":[]}
    if expr.kind == "attempt":
        if len(expr.args)!=1 or expr.args[0].kind != "call":
            diags.append(ProgramDiagnostic("ATTEMPT_REQUIRES_CALL","error","attempt requires a direct function call"))
            return "Unknown", {"op":"unsupported","type":"Unknown"}
        return _expr_type_ir(expr.args[0], env, current_module, imports, signatures, type_defs, diags, unsupported, calls, expected_type, specializer, "attempt")
    if expr.kind == "var":
        if expr.name not in env:
            diags.append(ProgramDiagnostic("UNRESOLVED_NAME", "error", f"unresolved name {expr.name}", {"name": expr.name}))
            return "Unknown", {"op": "var", "name": expr.name}
        if env[expr.name].get("vec_moved"):
            diags.append(ProgramDiagnostic("VEC_USE_AFTER_MOVE","error",f"Vec {expr.name} was or may have been moved"))
        if env[expr.name].get("slice_released") or env[expr.name].get("slice_maybe_released"):
            diags.append(ProgramDiagnostic("SLICE_USE_AFTER_RELEASE","error",f"slice {expr.name} was already released",{"name":expr.name}))
        return env[expr.name]["type"], {"op": "var", "name": expr.name}
    if expr.kind == "array":
        if not expr.args:
            diags.append(ProgramDiagnostic("EMPTY_ARRAY_NEEDS_CONTEXT","error","empty array literal requires a future explicit element type; PCR2-01 keeps literals non-empty"))
            return "Unknown", {"op":"array","items":[],"type":"Unknown"}
        rows=[]; types=[]
        for a in expr.args:
            t,ir=_expr_type_ir(a,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,specializer=specializer)
            rows.append(ir); types.append(t)
        elem=types[0]
        if elem not in {"Int","Bool"} or any(t != elem for t in types):
            diags.append(ProgramDiagnostic("ARRAY_ELEMENT_TYPE_MISMATCH","error",f"fixed array literal requires one primitive element type, got {types}",{"types":types}))
            return "Unknown", {"op":"array","items":rows,"type":"Unknown"}
        if len(rows) > 16:
            unsupported.append({"kind":"fixed_array_length","length":len(rows),"reason":"PCR2-01 finite proof bounds inline arrays to 16 elements"})
        typ=f"Array<{elem}, {len(rows)}>"
        if expected_type and expected_type not in {typ,"Unknown"}:
            diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"array literal is {typ}, expected {expected_type}"))
        return typ,{"op":"array","items":rows,"type":typ,"element_type":elem,"length":len(rows)}
    if expr.kind == "field":
        bt,bir=_expr_type_ir(expr.args[0],env,current_module,imports,signatures,type_defs,diags,unsupported,calls,specializer=specializer)
        row=type_defs.get(bt)
        if row is None or row.get("kind") != "record":
            diags.append(ProgramDiagnostic("FIELD_ON_NON_RECORD","error",f"field access {expr.name} requires a record, got {bt}",{"type":bt,"field":expr.name}))
            return "Unknown", {"op":"field","base":bir,"field":expr.name,"type":"Unknown"}
        f=next((x for x in row.get("fields",[]) if x["name"]==expr.name),None)
        if f is None:
            diags.append(ProgramDiagnostic("UNKNOWN_RECORD_FIELD","error",f"{bt} has no field {expr.name}",{"type":bt,"field":expr.name}))
            return "Unknown", {"op":"field","base":bir,"field":expr.name,"type":"Unknown"}
        return f["type"],{"op":"field","base":bir,"record_type":bt,"field":f["name"],"field_index":f["index"],"type":f["type"]}
    if expr.kind == "index":
        bt,bir=_expr_type_ir(expr.args[0],env,current_module,imports,signatures,type_defs,diags,unsupported,calls,specializer=specializer)
        it,iir=_expr_type_ir(expr.args[1],env,current_module,imports,signatures,type_defs,diags,unsupported,calls,"Int",specializer)
        arr=_array_parts(bt)
        if it != "Int":
            diags.append(ProgramDiagnostic("INDEX_TYPE_MISMATCH","error",f"index must be Int, got {it}"))
        if arr is not None:
            elem,n=arr
            if expr.args[1].kind == "int" and not (0 <= int(expr.args[1].value) < n):
                diags.append(ProgramDiagnostic("STATIC_INDEX_OUT_OF_BOUNDS","error",f"index {expr.args[1].value} outside 0..{n-1}",{"index":expr.args[1].value,"length":n}))
            return elem,{"op":"index","base":bir,"index":iir,"length":n,"type":elem}
        elem=_vec_inner(bt)
        if elem is not None:
            if expr.args[0].kind=="var" and env.get(expr.args[0].name,{}).get("mut_borrow"):
                diags.append(ProgramDiagnostic("OWNER_READ_DURING_MUT_SLICE","error",f"owner {expr.args[0].name} cannot be indexed while a mutable slice is live"))
            return elem,{"op":"vec_index","base":bir,"index":iir,"type":elem}
        elem=_slice_inner(bt) or _mut_slice_inner(bt)
        if elem is not None:
            return elem,{"op":"slice_index","base":bir,"index":iir,"type":elem}
        diags.append(ProgramDiagnostic("INDEX_NON_ARRAY","error",f"indexing requires Array, Vec, or Slice; got {bt}",{"type":bt}))
        return "Unknown", {"op":"index","base":bir,"index":iir,"type":"Unknown"}
    if expr.kind == "binary":
        at, air = _expr_type_ir(expr.args[0], env, current_module, imports, signatures, type_defs, diags, unsupported, calls, specializer=specializer)
        bt, bir = _expr_type_ir(expr.args[1], env, current_module, imports, signatures, type_defs, diags, unsupported, calls, specializer=specializer)
        if expr.op in {"eq", "ne"}:
            if at != bt or at == "Unknown" or at not in {"Int","Bool"}:
                diags.append(ProgramDiagnostic("TYPE_MISMATCH", "error", f"equality requires equal primitive operands, got {at} vs {bt}"))
            return "Bool", {"op": expr.op, "args": [air, bir], "type": "Bool"}
        if expr.op in {"lt", "le", "gt", "ge"}:
            if at != "Int" or bt != "Int":
                diags.append(ProgramDiagnostic("TYPE_MISMATCH", "error", f"{expr.op} requires Int operands, got {at} and {bt}"))
            return "Bool", {"op": expr.op, "args": [air, bir], "type": "Bool"}
        if at != "Int" or bt != "Int":
            diags.append(ProgramDiagnostic("TYPE_MISMATCH", "error", f"{expr.op} requires Int operands, got {at} and {bt}"))
            return "Unknown", {"op": expr.op, "args": [air, bir], "type": "Unknown"}
        return "Int", {"op": expr.op, "args": [air, bir], "type": "Int"}
    if expr.kind == "call":
        raw=expr.name or ""
        # PCR2-04C: one owned File resource with explicit typed I/O outcomes.
        if raw in {"File.openRead","File.openWrite"}:
            if len(expr.args)!=1:
                diags.append(ProgramDiagnostic("METHOD_ARITY","error",f"{raw} expects one Text path"))
            arg=expr.args[0] if expr.args else ExprAst("string",value="")
            at,air=_expr_type_ir(arg,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,"Text",specializer)
            if at not in {"Text","Unknown"}:
                diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"{raw} expects Text, got {at}"))
            return "Outcome<File, FileError>", {"op":"file_open_read" if raw.endswith("openRead") else "file_open_write","path":air,"type":"Outcome<File, FileError>"}
        if "." in raw:
            owner,method=raw.split(".",1)
            if owner in env and env[owner].get("type") == "File":
                base={"op":"var","name":owner}
                if method=="readAll":
                    if expr.args: diags.append(ProgramDiagnostic("METHOD_ARITY","error","File.readAll expects no arguments"))
                    return "Outcome<Bytes, FileError>", {"op":"file_read_all","file":base,"type":"Outcome<Bytes, FileError>"}
                if method=="writeAll":
                    if len(expr.args)!=1: diags.append(ProgramDiagnostic("METHOD_ARITY","error","File.writeAll expects one Bytes value"))
                    arg=expr.args[0] if expr.args else ExprAst("call",name="Bytes",args=[])
                    at,air=_expr_type_ir(arg,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,"Bytes",specializer)
                    if at not in {"Bytes","Unknown"}: diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"File.writeAll expects Bytes, got {at}"))
                    return "Outcome<Int, FileError>", {"op":"file_write_all","file":base,"bytes":air,"type":"Outcome<Int, FileError>"}
                diags.append(ProgramDiagnostic("UNKNOWN_FILE_METHOD","error",f"File has no PCR2-04C method {method}"))
                return "Unknown", {"op":"unsupported","type":"Unknown"}
        # PCR2-03B: explicit raw Bytes and validated UTF-8 Text surface.
        if raw == "Bytes":
            rows=[]
            if len(expr.args) > TEXT_BYTES_INLINE_CAPACITY:
                unsupported.append({"kind":"bytes_capacity","length":len(expr.args),"limit":TEXT_BYTES_INLINE_CAPACITY,"reason":"PCR2-03B finite value backend bounds inline Bytes"})
            for a in expr.args:
                t,ir=_expr_type_ir(a,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,"Int",specializer)
                if t not in {"Int","Unknown"}:
                    diags.append(ProgramDiagnostic("BYTE_VALUE_TYPE","error",f"Bytes elements must be Int, got {t}"))
                if a.kind=="int" and not (0 <= int(a.value) <= 255):
                    diags.append(ProgramDiagnostic("BYTE_VALUE_RANGE","error",f"byte literal {a.value} outside 0..255"))
                rows.append(ir)
            return "Bytes", {"op":"bytes_new","items":rows,"type":"Bytes","capacity":TEXT_BYTES_INLINE_CAPACITY}
        if raw == "Text.fromBytes":
            if len(expr.args)!=1:
                diags.append(ProgramDiagnostic("METHOD_ARITY","error","Text.fromBytes expects one Bytes value"))
            arg=expr.args[0] if expr.args else ExprAst("int",value=0)
            at,air=_expr_type_ir(arg,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,"Bytes",specializer)
            if at not in {"Bytes","Unknown"}:
                diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"Text.fromBytes expects Bytes, got {at}"))
            return "Option<Text>", {"op":"text_from_bytes","bytes":air,"type":"Option<Text>"}
        if "." in raw:
            owner,method=raw.split(".",1)
            if owner in env and env[owner].get("type") in {"Bytes","Text"}:
                ot=env[owner]["type"]; base={"op":"var","name":owner}
                if method=="byteLen":
                    if expr.args: diags.append(ProgramDiagnostic("METHOD_ARITY","error",f"{ot}.byteLen expects no arguments"))
                    return "Int", {"op":"bytes_len" if ot=="Bytes" else "text_byte_len","base":base,"type":"Int"}
                if ot=="Bytes" and method=="byteAt":
                    if len(expr.args)!=1: diags.append(ProgramDiagnostic("METHOD_ARITY","error","Bytes.byteAt expects one index"))
                    arg=expr.args[0] if expr.args else ExprAst("int",value=0)
                    it,iir=_expr_type_ir(arg,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,"Int",specializer)
                    if it not in {"Int","Unknown"}: diags.append(ProgramDiagnostic("INDEX_TYPE_MISMATCH","error",f"Bytes.byteAt index must be Int, got {it}"))
                    return "Int", {"op":"bytes_at","base":base,"index":iir,"type":"Int"}
                if ot=="Text" and method=="scalarLen":
                    if expr.args: diags.append(ProgramDiagnostic("METHOD_ARITY","error","Text.scalarLen expects no arguments"))
                    return "Int", {"op":"text_scalar_len","base":base,"type":"Int"}
                if ot=="Text" and method=="scalarAt":
                    if len(expr.args)!=1: diags.append(ProgramDiagnostic("METHOD_ARITY","error","Text.scalarAt expects one scalar index"))
                    arg=expr.args[0] if expr.args else ExprAst("int",value=0)
                    it,iir=_expr_type_ir(arg,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,"Int",specializer)
                    if it not in {"Int","Unknown"}: diags.append(ProgramDiagnostic("INDEX_TYPE_MISMATCH","error",f"Text.scalarAt index must be Int, got {it}"))
                    return "Int", {"op":"text_scalar_at","base":base,"index":iir,"type":"Int"}
                if ot=="Text" and method=="toBytes":
                    if expr.args: diags.append(ProgramDiagnostic("METHOD_ARITY","error","Text.toBytes expects no arguments"))
                    return "Bytes", {"op":"text_to_bytes","base":base,"type":"Bytes"}
                diags.append(ProgramDiagnostic("UNKNOWN_TEXT_BYTES_METHOD","error",f"{ot} has no PCR2-03B method {method}"))
                return "Unknown", {"op":"unsupported","type":"Unknown"}
        # PCR2-02C: one owned growable collection plus borrowed slice views.
        if raw == "Vec":
            exp_inner=_vec_inner(expected_type or "")
            rows=[]; types=[]
            for a in expr.args:
                t,ir=_expr_type_ir(a,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,exp_inner,specializer)
                types.append(t); rows.append(ir)
            inner=exp_inner or (types[0] if types else None)
            if inner is None:
                diags.append(ProgramDiagnostic("VEC_EMPTY_NEEDS_CONTEXT","error","Vec() requires an explicit Vec<T> type"))
                return "Unknown", {"op":"vec_new","items":rows,"type":"Unknown"}
            if inner != "Int":
                unsupported.append({"kind":"vec_element_type","type":inner,"reason":"PCR2-02C finite executable subset proves Vec<Int> only"})
            if any(t not in {inner,"Unknown"} for t in types):
                diags.append(ProgramDiagnostic("VEC_ELEMENT_TYPE_MISMATCH","error",f"Vec elements must be {inner}, got {types}"))
            typ=f"Vec<{inner}>"
            if expected_type and expected_type not in {typ,"Unknown"}:
                diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"Vec constructor produces {typ}, expected {expected_type}"))
            return typ,{"op":"vec_new","items":rows,"type":typ,"element_type":inner}
        if "." in raw:
            owner,method=raw.split(".",1)
            if owner in env:
                meta=env[owner]; ot=meta.get("type","Unknown"); owner_ir={"op":"var","name":owner}
                vi=_vec_inner(ot); si=_slice_inner(ot); mi=_mut_slice_inner(ot)
                if vi is not None and meta.get("vec_moved"):
                    diags.append(ProgramDiagnostic("VEC_USE_AFTER_MOVE","error",f"Vec {owner} was or may have been moved"))
                if method in {"push","pop","slice","sliceMut"} and vi is None:
                    diags.append(ProgramDiagnostic("METHOD_ON_NON_VEC","error",f"{method} requires Vec<T>, got {ot}",{"receiver":owner,"type":ot}))
                    return "Unknown", {"op":"unsupported","type":"Unknown"}
                if method=="set" and vi is None and mi is None:
                    diags.append(ProgramDiagnostic("METHOD_ON_NON_VEC","error",f"{method} requires Vec<T>, got {ot}",{"receiver":owner,"type":ot}))
                    return "Unknown", {"op":"unsupported","type":"Unknown"}
                if method in {"push","pop","set"} and vi is not None:
                    if not meta.get("mutable"):
                        diags.append(ProgramDiagnostic("MUTATE_IMMUTABLE","error",f"Vec {owner} must be declared mut for {method}"))
                    if meta.get("shared_borrows") or meta.get("mut_borrow"):
                        diags.append(ProgramDiagnostic("VEC_MUTATE_WHILE_BORROWED","error",f"cannot {method} {owner} while a slice borrow is live"))
                if method=="push":
                    if len(expr.args)!=1: diags.append(ProgramDiagnostic("METHOD_ARITY","error","Vec.push expects one value"))
                    at,air=_expr_type_ir(expr.args[0],env,current_module,imports,signatures,type_defs,diags,unsupported,calls,vi,specializer) if expr.args else ("Unknown",{"op":"unsupported"})
                    if at not in {vi,"Unknown"}: diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"Vec.push expects {vi}, got {at}"))
                    return "Void",{"op":"vec_push","vec":owner_ir,"value":air,"type":"Void","element_type":vi}
                if method=="pop":
                    if expr.args: diags.append(ProgramDiagnostic("METHOD_ARITY","error","Vec.pop expects no arguments"))
                    return vi,{"op":"vec_pop","vec":owner_ir,"type":vi}
                if method=="set" and vi is not None:
                    if len(expr.args)!=2: diags.append(ProgramDiagnostic("METHOD_ARITY","error","Vec.set expects index,value"))
                    iir={"op":"const","value":0,"type":"Int"}; vir={"op":"const","value":0,"type":vi or "Int"}
                    if len(expr.args)>=1:
                        it,iir=_expr_type_ir(expr.args[0],env,current_module,imports,signatures,type_defs,diags,unsupported,calls,"Int",specializer)
                        if it not in {"Int","Unknown"}: diags.append(ProgramDiagnostic("INDEX_TYPE_MISMATCH","error",f"Vec.set index must be Int, got {it}"))
                    if len(expr.args)>=2:
                        vt,vir=_expr_type_ir(expr.args[1],env,current_module,imports,signatures,type_defs,diags,unsupported,calls,vi,specializer)
                        if vt not in {vi,"Unknown"}: diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"Vec.set expects {vi}, got {vt}"))
                    return "Void",{"op":"vec_set","vec":owner_ir,"index":iir,"value":vir,"type":"Void","element_type":vi}
                if method in {"slice","sliceMut"}:
                    if len(expr.args)!=2: diags.append(ProgramDiagnostic("METHOD_ARITY","error",f"Vec.{method} expects start,length"))
                    if method=="sliceMut":
                        if not meta.get("mutable"): diags.append(ProgramDiagnostic("MUTATE_IMMUTABLE","error",f"Vec {owner} must be mut for sliceMut"))
                        if meta.get("shared_borrows") or meta.get("mut_borrow"):
                            diags.append(ProgramDiagnostic("SLICE_BORROW_CONFLICT","error",f"mutable slice of {owner} requires exclusive access"))
                    elif meta.get("mut_borrow"):
                        diags.append(ProgramDiagnostic("SLICE_BORROW_CONFLICT","error",f"read slice of {owner} conflicts with mutable slice"))
                    args=[]
                    for a in expr.args[:2]:
                        t,ir=_expr_type_ir(a,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,"Int",specializer); args.append(ir)
                        if t not in {"Int","Unknown"}: diags.append(ProgramDiagnostic("INDEX_TYPE_MISMATCH","error",f"slice range requires Int, got {t}"))
                    while len(args)<2: args.append({"op":"const","value":0,"type":"Int"})
                    typ=f"{'MutSlice' if method=='sliceMut' else 'Slice'}<{vi}>"
                    return typ,{"op":"slice_borrow","vec":owner_ir,"start":args[0],"length":args[1],"mode":"mut" if method=="sliceMut" else "read","owner":owner,"type":typ,"element_type":vi}
                if method in {"len", "set"} and (si is not None or mi is not None) and (meta.get("slice_released") or meta.get("slice_maybe_released")):
                    diags.append(ProgramDiagnostic("SLICE_USE_AFTER_RELEASE", "error", f"slice {owner} may already be released"))
                if method=="len" and (vi is not None or si is not None or mi is not None):
                    if expr.args: diags.append(ProgramDiagnostic("METHOD_ARITY","error","len expects no arguments"))
                    return "Int",{"op":"collection_len","base":owner_ir,"type":"Int"}
                if method=="release" and (si is not None or mi is not None):
                    if expr.args: diags.append(ProgramDiagnostic("METHOD_ARITY","error","Slice.release expects no arguments"))
                    if meta.get("slice_released") or meta.get("slice_maybe_released"):
                        diags.append(ProgramDiagnostic("SLICE_DOUBLE_RELEASE","error",f"slice {owner} already released"))
                    return "Void",{"op":"slice_release","slice":owner_ir,"slice_name":owner,"owner":meta.get("slice_owner"),"mode":meta.get("slice_mode"),"type":"Void"}
                if method=="set" and mi is not None:
                    if len(expr.args)!=2: diags.append(ProgramDiagnostic("METHOD_ARITY","error","MutSlice.set expects index,value"))
                    iir={"op":"const","value":0,"type":"Int"}; vir={"op":"const","value":0,"type":mi}
                    if len(expr.args)>=1:
                        _,iir=_expr_type_ir(expr.args[0],env,current_module,imports,signatures,type_defs,diags,unsupported,calls,"Int",specializer)
                    if len(expr.args)>=2:
                        vt,vir=_expr_type_ir(expr.args[1],env,current_module,imports,signatures,type_defs,diags,unsupported,calls,mi,specializer)
                        if vt not in {mi,"Unknown"}: diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"MutSlice.set expects {mi}, got {vt}"))
                    return "Void",{"op":"slice_set","slice":owner_ir,"index":iir,"value":vir,"type":"Void","element_type":mi}
        record_ctor=_record_constructor_info(raw,current_module,imports,type_defs,diags)
        if record_ctor is not None:
            typ,row=record_ctor
            if row.get("invalid"):
                return "Unknown", {"op":"record","type":"Unknown","fields":[]}
            fields=list(row.get("fields",[]))
            if len(expr.args) != len(fields):
                diags.append(ProgramDiagnostic("RECORD_CONSTRUCTOR_ARITY_MISMATCH","error",f"{typ} expects {len(fields)} fields, got {len(expr.args)}",{"type":typ}))
            items=[]
            for i,a in enumerate(expr.args):
                exp=fields[i]["type"] if i < len(fields) else None
                at,air=_expr_type_ir(a,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,exp,specializer)
                if exp is not None and at not in {exp,"Unknown"}:
                    diags.append(ProgramDiagnostic("RECORD_FIELD_TYPE_MISMATCH","error",f"field {fields[i]['name']} of {typ} expects {exp}, got {at}",{"type":typ,"field":fields[i]["name"],"expected":exp,"actual":at}))
                items.append(air)
            if expected_type and expected_type not in {typ,"Unknown"}:
                diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"record constructor produces {typ}, expected {expected_type}"))
            return typ,{"op":"record","type":typ,"fields":[f["name"] for f in fields],"args":items}
        ctor=_constructor_info(raw,current_module,imports,type_defs,diags)
        if ctor is not None:
            typ,v=ctor
            if v.get("invalid"):
                return "Unknown", {"op":"variant","type":"Unknown","variant":v.get("name")}
            if typ == "Option<?>":
                variant=v["name"]
                if variant not in {"none","some"}:
                    diags.append(ProgramDiagnostic("UNKNOWN_VARIANT","error",f"{variant} is not an Option variant"))
                    return "Unknown", {"op":"variant","type":"Unknown","variant":variant}
                if variant == "none":
                    if expr.args:
                        diags.append(ProgramDiagnostic("CONSTRUCTOR_ARITY_MISMATCH","error","Option.none expects no payload"))
                    inner=_option_inner(expected_type or "")
                    if inner is None:
                        diags.append(ProgramDiagnostic("OPTION_NONE_NEEDS_CONTEXT","error","Option.none() requires an expected Option<T> type"))
                        return "Unknown", {"op":"variant","type":"Unknown","variant":"none","tag":0}
                    typ=f"Option<{inner}>"; payload_type=None; payload_ir=None; tag=0
                else:
                    if len(expr.args)!=1:
                        diags.append(ProgramDiagnostic("CONSTRUCTOR_ARITY_MISMATCH","error","Option.some expects one payload"))
                        return "Unknown", {"op":"variant","type":"Unknown","variant":"some","tag":1}
                    exp_inner=_option_inner(expected_type or "")
                    at,air=_expr_type_ir(expr.args[0],env,current_module,imports,signatures,type_defs,diags,unsupported,calls,exp_inner,specializer)
                    if at not in {"Int","Bool"}:
                        unsupported.append({"kind":"option_payload_type","type":at,"reason":"GPC-03 executable subset proves Option<Int|Bool> only"})
                    if exp_inner is not None and at != exp_inner and at != "Unknown":
                        diags.append(ProgramDiagnostic("CONSTRUCTOR_TYPE_MISMATCH","error",f"Option.some payload is {at}, expected {exp_inner}"))
                    inner=exp_inner or at; typ=f"Option<{inner}>"; payload_type=inner; payload_ir=air; tag=1
                if expected_type and expected_type != typ and expected_type != "Unknown":
                    diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"constructor produces {typ}, expected {expected_type}"))
                row={"op":"variant","adt":typ,"variant":variant,"tag":tag,"type":typ,"payload_type":payload_type}
                if payload_ir is not None: row["payload"]=payload_ir
                return typ,row
            variants=_variant_spec(typ,type_defs) or []
            spec=next((x for x in variants if x["name"]==v["name"]),None)
            if spec is None:
                return "Unknown", {"op":"variant","type":"Unknown","variant":v["name"]}
            payload_type=spec.get("payload_type")
            if payload_type is None:
                if expr.args:
                    diags.append(ProgramDiagnostic("CONSTRUCTOR_ARITY_MISMATCH","error",f"{raw} expects no payload"))
                payload_ir=None
            else:
                if len(expr.args)!=1:
                    diags.append(ProgramDiagnostic("CONSTRUCTOR_ARITY_MISMATCH","error",f"{raw} expects one payload"))
                    payload_ir=None
                else:
                    at,payload_ir=_expr_type_ir(expr.args[0],env,current_module,imports,signatures,type_defs,diags,unsupported,calls,payload_type,specializer)
                    if at != payload_type and at != "Unknown":
                        diags.append(ProgramDiagnostic("CONSTRUCTOR_TYPE_MISMATCH","error",f"{raw} payload is {at}, expected {payload_type}"))
            if expected_type and expected_type != typ and expected_type != "Unknown":
                diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"constructor produces {typ}, expected {expected_type}"))
            row={"op":"variant","adt":typ,"variant":spec["name"],"tag":spec["tag"],"type":typ,"payload_type":payload_type}
            if payload_ir is not None: row["payload"]=payload_ir
            return typ,row

        callee = _resolve_call(raw, current_module, imports, signatures, diags)
        if callee is None:
            arg_rows=[]
            for a in expr.args:
                _,ir=_expr_type_ir(a,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,specializer=specializer)
                arg_rows.append(ir)
            return "Unknown", {"op": "call", "callee": expr.name, "args": arg_rows, "type": "Unknown"}
        sig = signatures[callee]
        if sig.get("extern_abi") is not None:
            calls.add(callee)
            if call_mode != "normal":
                diags.append(ProgramDiagnostic("FFI_ATTEMPT_UNSUPPORTED","error",f"extern call {callee} cannot be used with attempt in GPC-07 R1",{"callee":callee}))
            if sig.get("extern_abi") != "c":
                unsupported.append({"kind":"extern_abi","callee":callee,"abi":sig.get("extern_abi"),"reason":"GPC-07 R1 proves only C ABI"})
            if sig.get("generic_params"):
                unsupported.append({"kind":"generic_extern","callee":callee,"reason":"GPC-07 R1 extern declarations are concrete"})
            if any(p["mode"]!="read" for p in sig["params"]):
                unsupported.append({"kind":"ffi_ownership_mode","callee":callee,"reason":"GPC-07 R1 crosses FFI by-value read-only Int scalars only"})
            for t in [sig["return_type"]] + [p["type"] for p in sig["params"]]:
                if t != "Int":
                    unsupported.append({"kind":"ffi_abi_type","callee":callee,"type":t,"reason":"GPC-07 R1 proves exact-width Int/int64_t scalar ABI only"})
            arg_rows=[]; arg_types=[]
            for i,a in enumerate(expr.args):
                exp=sig["params"][i]["type"] if i < len(sig["params"]) else None
                t,ir=_expr_type_ir(a,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,exp,specializer)
                arg_types.append(t); arg_rows.append(ir)
            if len(arg_types) != len(sig["params"]):
                diags.append(ProgramDiagnostic("CALL_ARITY_MISMATCH","error",f"{callee} expects {len(sig['params'])} args, got {len(arg_types)}",{"callee":callee}))
            else:
                for i,(actual,p) in enumerate(zip(arg_types,sig["params"])):
                    if actual != p["type"] and actual != "Unknown":
                        diags.append(ProgramDiagnostic("CALL_TYPE_MISMATCH","error",f"argument {i} to {callee} is {actual}, expected {p['type']}",{"callee":callee,"index":i,"actual":actual,"expected":p["type"]}))
            if expected_type and sig["return_type"] != expected_type and expected_type != "Unknown":
                diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"extern call {callee} returns {sig['return_type']}, expected {expected_type}"))
            return sig["return_type"], {"op":"call","callee":callee,"args":arg_rows,"type":sig["return_type"],"effects":[],"ffi":{"abi":sig.get("extern_abi"),"symbol":sig.get("extern_symbol")}}
        if sig["generic_params"] and (_throw_effects(sig.get("effects",[])) or call_mode=="attempt"):
            unsupported.append({"kind":"generic_typed_error","callee":callee,"reason":"GPC-05 R1 keeps typed-error functions non-generic; composition with GPC-04 is deferred"})
            return "Unknown", {"op":"call","callee":callee,"args":[],"type":"Unknown"}
        if sig["return_type"] == "Vec<Int>" and (not allow_take or sig.get("generic_params")):
            unsupported.append({"kind":"vec_return_context","callee":callee,"reason":"owned Vec results require a direct initializer, reinitialization or return in a concrete function"})
        if sig["generic_params"]:
            # GPC-04 R1 infers type arguments from concrete call arguments only, then
            # rewrites the call to a monomorphized internal function.
            arg_rows=[]; arg_types=[]; deferred=[]
            vars_=set(sig["generic_params"]); mapping: dict[str,str]={}; ok=True
            for i,a in enumerate(expr.args):
                formal=sig["params"][i]["type"] if i < len(sig["params"]) else None
                is_none=(a.kind=="call" and a.name=="Option.none" and formal is not None and _type_has_var(formal,vars_))
                if is_none:
                    arg_types.append("Deferred"); arg_rows.append(None); deferred.append(i); continue
                t,ir=_expr_type_ir(a,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,specializer=specializer)
                arg_types.append(t); arg_rows.append(ir)
            if len(arg_types) != len(sig["params"]):
                diags.append(ProgramDiagnostic("CALL_ARITY_MISMATCH","error",f"{callee} expects {len(sig['params'])} args, got {len(arg_types)}",{"callee":callee}))
                return "Unknown", {"op":"call","callee":callee,"args":[x for x in arg_rows if x is not None],"type":"Unknown"}
            for i,(actual,p) in enumerate(zip(arg_types,sig["params"])):
                if i in deferred: continue
                ok=_unify_generic_type(p["type"],actual,vars_,mapping,diags,callee=callee) and ok
            for i in deferred:
                formal=sig["params"][i]["type"]; concrete=_substitute_type(formal,mapping)
                if _type_has_var(concrete,vars_):
                    continue
                t,ir=_expr_type_ir(expr.args[i],env,current_module,imports,signatures,type_defs,diags,unsupported,calls,concrete,specializer)
                arg_types[i]=t; arg_rows[i]=ir
                ok=_unify_generic_type(formal,t,vars_,mapping,diags,callee=callee) and ok
            for g in sig["generic_params"]:
                if g not in mapping:
                    diags.append(ProgramDiagnostic("GENERIC_TYPE_NOT_INFERRED","error",f"cannot infer {g} for {callee} from arguments",{"callee":callee,"parameter":g})); ok=False; continue
                constraint=sig.get("generic_constraints",{}).get(g)
                allowed=GENERIC_CONSTRAINT_TYPES.get(constraint or "",())
                if mapping[g] not in allowed:
                    diags.append(ProgramDiagnostic("GENERIC_CONSTRAINT_VIOLATION","error",f"{mapping[g]} does not satisfy {constraint} for {callee}",{"callee":callee,"parameter":g,"constraint":constraint,"actual":mapping[g]})); ok=False
            if not ok or specializer is None:
                if specializer is None:
                    unsupported.append({"kind":"generic_specializer_missing","callee":callee})
                return "Unknown", {"op":"call","callee":callee,"args":arg_rows,"type":"Unknown"}
            spec_can,spec_sig=specializer(callee,mapping)
            calls.add(spec_can)
            ret=spec_sig["return_type"]
            if expected_type and ret != expected_type and ret != "Unknown":
                diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"call {callee}<{mapping}> returns {ret}, expected {expected_type}"))
            return ret,{"op":"call","callee":spec_can,"generic_origin":callee,"type_args":dict(mapping),"args":[x for x in arg_rows if x is not None],"type":ret,"effects":list(spec_sig["effects"])}

        calls.add(callee)
        throw_types=_throw_effects(sig.get("effects",[]))
        other_effects=[e for e in sig.get("effects",[]) if not e.startswith("throw:")]
        if "async" in other_effects:
            diags.append(ProgramDiagnostic("ASYNC_CALL_REQUIRES_SPAWN","error",f"async call {callee} requires spawn",{"callee":callee}))
            other_effects=[e for e in other_effects if e!="async"]
        if len(throw_types)>1:
            unsupported.append({"kind":"multiple_typed_errors","callee":callee,"effects":sig["effects"],"reason":"GPC-05 R1 proves exactly one typed throw effect per function"})
        if other_effects or sig["capabilities"] or sig["domain"] != "cpu":
            unsupported.append({"kind": "runtime_call_boundary", "callee": callee, "effects": sig["effects"], "capabilities": sig["capabilities"], "domain": sig["domain"], "reason": "GPC-05 R1 permits typed throw only; other runtime effects/capabilities/domains remain deferred"})
        if throw_types and call_mode != "attempt":
            diags.append(ProgramDiagnostic("THROWING_CALL_REQUIRES_ATTEMPT","error",f"throwing call {callee} requires attempt",{"callee":callee,"error_type":throw_types[0]}))
        if call_mode == "attempt" and not throw_types:
            diags.append(ProgramDiagnostic("ATTEMPT_NON_THROWING","error",f"attempt requires a throwing function, got {callee}",{"callee":callee}))
        nonread = [p for p in sig["params"] if p["mode"] != "read"]
        bounded_vec_call = _bounded_vec_call(sig)
        if nonread and not bounded_vec_call:
            unsupported.append({"kind": "call_ownership_mode", "callee": callee, "modes": [p["mode"] for p in nonread], "reason": "general interprocedural mut/take transfer remains deferred"})
        transferred: set[str] = set()
        named_vec_args = {a.name for a, p in zip(expr.args, sig["params"])
                          if p["type"] == "Vec<Int>" and a.kind == "var" and a.name in env}
        if bounded_vec_call:
            borrowed: dict[str, str] = {}
            if any(p["mode"] == "take" for p in sig["params"]) and not allow_take:
                unsupported.append({"kind":"nested_vec_take","callee":callee,"reason":"Vec take calls require a direct initializer, assignment or return"})
            for a, p in zip(expr.args, sig["params"]):
                if p["type"] != "Vec<Int>":
                    if not _borrow_call_scalar(a) and (not allow_take or _call_argument_resources(a, env) & named_vec_args):
                        unsupported.append({"kind":"borrow_call_scalar_argument","callee":callee,"reason":"composed scalar arguments require a direct call and must not reference another named Vec argument"})
                    continue
                # Fresh owners may coexist with other arguments, but evaluating
                # one must not mutate/move a named owner captured by this call.
                if allow_take and p["mode"] == "take" and a.kind == "call":
                    if _call_argument_resources(a, env) & named_vec_args:
                        diags.append(ProgramDiagnostic("VEC_CALL_ALIAS_CONFLICT","error",f"fresh argument to {callee} references a named Vec argument"))
                    continue
                if a.kind != "var" or a.name not in env:
                    diags.append(ProgramDiagnostic("VEC_CALL_REQUIRES_BINDING","error",f"{callee} requires a named Vec argument for {p['name']}"))
                    continue
                meta = env[a.name]
                mode = p["mode"]
                if meta.get("mut_borrow") or (mode in {"mut", "take"} and meta.get("shared_borrows")):
                    diags.append(ProgramDiagnostic("VEC_CALL_BORROW_CONFLICT","error",f"cannot {mode}-borrow {a.name} for {callee} while an incompatible borrow is live"))
                if mode == "mut" and not meta.get("mutable"):
                    diags.append(ProgramDiagnostic("MUTATE_IMMUTABLE","error",f"Vec {a.name} must be mutable for {callee}"))
                if mode == "take":
                    if not meta.get("vec_owned"):
                        diags.append(ProgramDiagnostic("VEC_TAKE_REQUIRES_OWNER","error",f"cannot transfer borrowed or non-owning Vec {a.name}"))
                    transferred.add(a.name)
                if a.name in borrowed and (mode != "read" or borrowed[a.name] != "read"):
                    diags.append(ProgramDiagnostic("VEC_CALL_ALIAS_CONFLICT","error",f"exclusive Vec argument {a.name} aliases another argument to {callee}"))
                borrowed[a.name] = mode
        if sig["return_type"] == "Void":
            unsupported.append({"kind": "void_call_expression", "callee": callee, "reason": "R1 has no standalone call statement yet"})
        arg_rows=[]; arg_types=[]
        for i,a in enumerate(expr.args):
            exp=sig["params"][i]["type"] if i < len(sig["params"]) else None
            fresh_take = (bounded_vec_call and allow_take and i < len(sig["params"])
                          and sig["params"][i]["mode"] == "take" and exp == "Vec<Int>" and a.kind == "call")
            nested_scalar = (bounded_vec_call and allow_take and exp in {"Int", "Bool"}
                             and a.kind == "call" and not (_call_argument_resources(a, env) & named_vec_args))
            t,ir=_expr_type_ir(a,env,current_module,imports,signatures,type_defs,diags,unsupported,calls,exp,specializer,allow_take=fresh_take or nested_scalar)
            if fresh_take and (t != "Vec<Int>" or ir.get("op") not in {"vec_new", "call"}):
                diags.append(ProgramDiagnostic("VEC_CALL_REQUIRES_BINDING","error",f"{callee} requires a fresh owned Vec or named owner"))
            arg_types.append(t); arg_rows.append(ir)
        if len(arg_types) != len(sig["params"]):
            diags.append(ProgramDiagnostic("CALL_ARITY_MISMATCH", "error", f"{callee} expects {len(sig['params'])} args, got {len(arg_types)}", {"callee": callee}))
        else:
            for i,(actual,p) in enumerate(zip(arg_types,sig["params"])):
                if actual != p["type"] and actual != "Unknown":
                    diags.append(ProgramDiagnostic("CALL_TYPE_MISMATCH", "error", f"argument {i} to {callee} is {actual}, expected {p['type']}", {"callee": callee, "index": i, "actual": actual, "expected": p["type"]}))
        for name in transferred:
            env[name]["vec_moved"] = True
        actual_return=_runtime_return_type(sig) if call_mode=="attempt" and throw_types else sig["return_type"]
        if expected_type and actual_return != expected_type and actual_return != "Unknown":
            diags.append(ProgramDiagnostic("TYPE_MISMATCH","error",f"call {callee} returns {actual_return}, expected {expected_type}"))
        return actual_return, {"op": "call", "callee": callee, "args": arg_rows, "type": actual_return, "effects": [], "captured_effects": list(sig["effects"]), "attempt": call_mode=="attempt"}
    diags.append(ProgramDiagnostic("UNSUPPORTED_EXPRESSION", "error", f"unsupported expression {expr.kind}"))
    return "Unknown", {"op": "unsupported", "type": "Unknown"}


def _borrow_join(env, paths):
    # Track possible release independently from possible live ownership.
    for name, meta in env.items():
        if "slice_owner" not in meta:
            continue
        states = [path[name] for path in paths]
        meta["slice_released"] = all(x.get("slice_released", False) for x in states)
        meta["slice_maybe_released"] = any(x.get("slice_released") or x.get("slice_maybe_released") for x in states) and not meta["slice_released"]
    for name, meta in env.items():
        if _vec_inner(meta.get("type", "")) is None:
            continue
        meta["vec_moved"] = any(path[name].get("vec_moved", False) for path in paths)
        live = [x for x in env.values() if x.get("slice_owner") == name and not x.get("slice_released")]
        # Only bindings visible after the join can retain a borrow. Iterator
        # borrows are tracked separately because they have no slice binding.
        meta["shared_borrows"] = int(meta.get("iterator_borrows", 0)) + sum(x.get("slice_mode") == "read" for x in live)
        meta["mut_borrow"] = any(x.get("slice_mode") == "mut" for x in live)



def _borrow_child(env):
    return {name: dict(meta) for name, meta in env.items()}


def _borrow_loop_check(env, child, diags):
    for name, meta in env.items():
        if bool(meta.get("vec_moved")) != bool(child[name].get("vec_moved")):
            diags.append(ProgramDiagnostic("VEC_LOOP_MOVE_STATE_CHANGE","error",f"loop moves outer Vec {name}"))
        if "slice_owner" in meta and any(bool(meta.get(k)) != bool(child[name].get(k)) for k in ("slice_released", "slice_maybe_released")):
            diags.append(ProgramDiagnostic("SLICE_LOOP_STATE_CHANGE", "error", f"loop changes release state of outer slice {name}"))


def _lower_seq(stmts: list[StmtAst], env: dict[str, dict[str, Any]], ret: str, module: str, imports: set[str], signatures: dict[str, dict[str, Any]], type_defs: dict[str, dict[str, Any]], diags: list[ProgramDiagnostic], unsupported: list[dict[str, Any]], calls: set[str], *, nested: bool = False, specializer=None, throw_type: str | None = None, runtime_ret: str | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for s in stmts:
        # REV89: scan bindings only before control flow (same diagnostic, no per-statement O(env) scan).
        pending_tasks=sorted(name for name,meta in env.items() if meta.get("task_state")=="pending") if s.kind in {"if","while","for","match","throw","return"} else []
        if pending_tasks:
            diags.append(ProgramDiagnostic("TASKS_PENDING_ACROSS_CONTROL_FLOW","error",f"resolve tasks before {s.kind}: {', '.join(pending_tasks)}",{"tasks":pending_tasks,"statement":s.kind}))
        if s.kind == "decl":
            if s.name in env:
                diags.append(ProgramDiagnostic("DUPLICATE_BINDING", "error", f"binding {s.name} already exists")); continue
            declared=_normalize_type(s.type_text,module,type_defs) if s.type_text else None
            actual, ir = _expr_type_ir(s.expr, env, module, imports, signatures, type_defs, diags, unsupported, calls, declared, specializer, allow_take=True)
            typ = declared or actual
            if typ != actual and actual != "Unknown":
                diags.append(ProgramDiagnostic("TYPE_MISMATCH", "error", f"initializer for {s.name} is {actual}, declared {typ}"))
            if typ == "File" and isinstance(ir,dict) and ir.get("op") == "var":
                diags.append(ProgramDiagnostic("FILE_COPY_FORBIDDEN","error","File is single-owner; bind it from an Outcome match payload instead of copying"))
            if _vec_inner(typ) is not None and ir.get("op") not in {"vec_new", "call"}:
                diags.append(ProgramDiagnostic("VEC_COPY_FORBIDDEN","error","Vec is single-owner; copying requires an explicit ownership operation"))
            if (_slice_inner(typ) is not None or _mut_slice_inner(typ) is not None) and ir.get("op") != "slice_borrow":
                diags.append(ProgramDiagnostic("SLICE_COPY_FORBIDDEN","error","Slice bindings must originate from a tracked borrow"))
            meta={"type":typ,"mutable":s.mutable}
            if _vec_inner(typ) is not None and ir.get("op") in {"vec_new", "call"}:
                meta["vec_owned"] = True
            if isinstance(ir,dict) and ir.get("op")=="slice_borrow":
                owner=ir.get("owner"); mode=ir.get("mode")
                meta.update({"slice_owner":owner,"slice_mode":mode,"slice_released":False})
                if owner in env:
                    if mode=="read": env[owner]["shared_borrows"]=int(env[owner].get("shared_borrows",0))+1
                    else: env[owner]["mut_borrow"]=True
            task_target=_task_target(typ)
            if task_target is not None:
                if s.mutable:
                    diags.append(ProgramDiagnostic("MUTABLE_TASK_HANDLE","error",f"task handle {s.name} is move-only/immutable in GPC-06 R1"))
                meta.update({"task_state":"pending","task_target":task_target})
            env[s.name]=meta
            out.append({"op": "let", "name": s.name, "type": typ, "ownership": "task" if task_target else "owned", "effects": [], "value": ir})
        elif s.kind == "expr":
            actual,ir=_expr_type_ir(s.expr,env,module,imports,signatures,type_defs,diags,unsupported,calls,"Void",specializer)
            if actual not in {"Void","Unknown"}:
                diags.append(ProgramDiagnostic("UNUSED_VALUE_EXPRESSION","error",f"standalone expression returns {actual}; only side-effect methods are allowed"))
            if isinstance(ir,dict) and ir.get("op")=="slice_release":
                slice_name=ir.get("slice_name"); owner=ir.get("owner"); mode=ir.get("mode")
                if slice_name in env:
                    env[slice_name]["slice_released"]=True
                if owner in env:
                    if mode=="read": env[owner]["shared_borrows"]=max(0,int(env[owner].get("shared_borrows",0))-1)
                    elif mode=="mut": env[owner]["mut_borrow"]=False
            out.append({"op":"expr","value":ir})
        elif s.kind == "assign":
            if s.name not in env:
                diags.append(ProgramDiagnostic("UNRESOLVED_NAME", "error", f"assignment to unresolved {s.name}")); continue
            if _task_target(env[s.name].get("type","")) is not None:
                diags.append(ProgramDiagnostic("TASK_HANDLE_ASSIGNMENT","error",f"task handle {s.name} cannot be reassigned")); continue
            if not env[s.name]["mutable"]:
                diags.append(ProgramDiagnostic("MUTATE_IMMUTABLE", "error", f"{s.name} is immutable")); continue
            expected = env[s.name]["type"]
            if _vec_inner(expected) is not None and (env[s.name].get("shared_borrows") or env[s.name].get("mut_borrow")):
                diags.append(ProgramDiagnostic("VEC_MUTATE_WHILE_BORROWED","error",f"cannot assign {s.name} while an iterator/slice borrow is live"))
            actual, ir = _expr_type_ir(s.expr, env, module, imports, signatures, type_defs, diags, unsupported, calls, expected, specializer, allow_take=expected in {"Int", "Bool", "Vec<Int>"})
            # A mutable local owner may receive a fresh constructor or owned
            # result, whether live or moved. Evaluate RHS before disposing of the
            # previous value; keep the storage slot (no affine SSA copy/phi).
            meta = env[s.name]
            reinit = (expected == "Vec<Int>" and meta.get("vec_owned")
                      and not meta.get("shared_borrows")
                      and not meta.get("mut_borrow") and actual == expected
                      and ir.get("op") in {"vec_new", "call"})
            if reinit:
                meta["vec_moved"] = False
                out.append({"op":"vec_reinit", "name":s.name, "type":expected, "value":ir})
                continue
            if _vec_inner(expected) is not None or _slice_inner(expected) is not None or _mut_slice_inner(expected) is not None:
                diags.append(ProgramDiagnostic("COLLECTION_ASSIGNMENT_UNSUPPORTED","error","Collection reassignment requires explicit ownership and lifetime lowering"))
            if expected == "File":
                diags.append(ProgramDiagnostic("FILE_ASSIGNMENT_FORBIDDEN","error","File ownership cannot be reassigned in PCR2-04C"))
            if actual != expected and actual != "Unknown":
                diags.append(ProgramDiagnostic("TYPE_MISMATCH", "error", f"assignment to {s.name} is {actual}, expected {expected}"))
            out.append({"op": "assign", "name": s.name, "type": expected, "ownership": "owned", "effects": [], "value": ir})
        elif s.kind == "if":
            ct, cir = _expr_type_ir(s.expr, env, module, imports, signatures, type_defs, diags, unsupported, calls, "Bool", specializer)
            if ct != "Bool":
                diags.append(ProgramDiagnostic("NON_BOOL_BRANCH", "error", f"if condition is {ct}, expected Bool"))
            then_env = _borrow_child(env)
            else_env = _borrow_child(env)
            then_ir = _lower_seq(s.then_body, then_env, ret, module, imports, signatures, type_defs, diags, unsupported, calls, nested=True, specializer=specializer, throw_type=throw_type, runtime_ret=runtime_ret)
            else_ir = _lower_seq(s.else_body, else_env, ret, module, imports, signatures, type_defs, diags, unsupported, calls, nested=True, specializer=specializer, throw_type=throw_type, runtime_ret=runtime_ret)
            _borrow_join(env, [then_env, else_env])
            out.append({"op": "if", "cond": cir, "then": then_ir, "else": else_ir})
        elif s.kind == "while":
            ct, cir = _expr_type_ir(s.expr, env, module, imports, signatures, type_defs, diags, unsupported, calls, "Bool", specializer)
            if ct != "Bool":
                diags.append(ProgramDiagnostic("NON_BOOL_LOOP", "error", f"while condition is {ct}, expected Bool"))
            child = _borrow_child(env)
            body_ir = _lower_seq(s.loop_body, child, ret, module, imports, signatures, type_defs, diags, unsupported, calls, nested=True, specializer=specializer, throw_type=throw_type, runtime_ret=runtime_ret)
            _borrow_loop_check(env, child, diags)
            out.append({"op": "while", "cond": cir, "body": body_ir})
        elif s.kind == "for":
            owner=s.expr.name if s.expr is not None and s.expr.kind=="var" else None
            typ=env.get(owner,{}).get("type") if owner else None
            if typ != "Vec<Int>":
                diags.append(ProgramDiagnostic("FOR_REQUIRES_VEC","error",f"for requires a named Vec<Int>, got {typ or 'expression'}"))
                continue
            if s.name in env:
                diags.append(ProgramDiagnostic("DUPLICATE_BINDING","error",f"for item {s.name} shadows an existing binding"))
                continue
            if env[owner].get("vec_moved"):
                diags.append(ProgramDiagnostic("VEC_USE_AFTER_MOVE","error",f"Vec {owner} was or may have been moved"))
                continue
            if env[owner].get("mut_borrow"):
                diags.append(ProgramDiagnostic("SLICE_BORROW_CONFLICT","error",f"for over {owner} conflicts with a mutable slice"))
                continue
            if _for_has_early_exit(s.loop_body):
                diags.append(ProgramDiagnostic("FOR_EARLY_EXIT_UNSUPPORTED","error","return/throw/cancel inside for is deferred until early borrow release is implemented"))
                continue
            # The iterator is a temporary shared borrow. It is not a copy of
            # the collection and becomes exhausted on the first Option.none.
            env[owner]["shared_borrows"]=int(env[owner].get("shared_borrows",0))+1
            env[owner]["iterator_borrows"]=int(env[owner].get("iterator_borrows",0))+1
            try:
                child=_borrow_child(env)
                child[s.name]={"type":"Int","mutable":False}
                body_ir=_lower_seq(s.loop_body,child,ret,module,imports,signatures,type_defs,diags,unsupported,calls,nested=True,specializer=specializer,throw_type=throw_type,runtime_ret=runtime_ret)
                _borrow_loop_check(env, child, diags)
            finally:
                env[owner]["shared_borrows"]=max(0,int(env[owner].get("shared_borrows",0))-1)
                env[owner]["iterator_borrows"]-=1
            out.append({"op":"for","item":s.name,"owner":owner,
                        "iter":{"op":"iter_start","vec":{"op":"var","name":owner,"type":typ},"type":"ReadIter<Int>"},
                        "body":body_ir})
        elif s.kind == "match":
            mt, mir = _expr_type_ir(s.expr, env, module, imports, signatures, type_defs, diags, unsupported, calls, specializer=specializer)
            variants=_variant_spec(mt,type_defs)
            if variants is None:
                diags.append(ProgramDiagnostic("MATCH_NON_ALGEBRAIC", "error", f"match requires an algebraic value, got {mt}"))
                continue
            by_name={v["name"]:v for v in variants}; seen=set(); arms=[]; paths=[]
            for arm in s.match_arms:
                if arm.variant in seen:
                    diags.append(ProgramDiagnostic("DUPLICATE_MATCH_ARM","error",f"duplicate match arm {arm.variant}")); continue
                seen.add(arm.variant)
                spec=by_name.get(arm.variant)
                if spec is None:
                    diags.append(ProgramDiagnostic("UNKNOWN_MATCH_VARIANT","error",f"{arm.variant} is not a variant of {mt}")); continue
                payload_type=spec.get("payload_type")
                child=_borrow_child(env)
                if payload_type is None and arm.bind is not None:
                    diags.append(ProgramDiagnostic("MATCH_BIND_ON_EMPTY_VARIANT","error",f"{arm.variant} has no payload"))
                if payload_type is not None:
                    if arm.bind is None:
                        diags.append(ProgramDiagnostic("MATCH_PAYLOAD_NOT_BOUND","error",f"{arm.variant} payload must be bound explicitly in R1"))
                    elif arm.bind in child:
                        diags.append(ProgramDiagnostic("DUPLICATE_BINDING","error",f"match binding {arm.bind} shadows a visible name"))
                    else:
                        child[arm.bind]={"type":payload_type,"mutable":False}
                body=_lower_seq(arm.body,child,ret,module,imports,signatures,type_defs,diags,unsupported,calls,nested=True,specializer=specializer,throw_type=throw_type,runtime_ret=runtime_ret)
                paths.append(child)
                arms.append({"variant":arm.variant,"tag":spec["tag"],"bind":arm.bind,"payload_type":payload_type,"body":body})
            missing=sorted(set(by_name)-seen)
            extra=sorted(seen-set(by_name))
            if missing:
                diags.append(ProgramDiagnostic("NON_EXHAUSTIVE_MATCH","error",f"match on {mt} misses {', '.join(missing)}",{"missing":missing}))
            if extra:
                diags.append(ProgramDiagnostic("UNKNOWN_MATCH_VARIANT","error",f"unknown variants in match: {extra}"))
            if paths:
                _borrow_join(env, paths)
            out.append({"op":"match","value":mir,"type":mt,"arms":arms})
        elif s.kind == "cancel":
            if nested:
                unsupported.append({"kind":"nested_task_control","operation":"cancel","name":s.name,"reason":"GPC-06 R1 keeps task lifecycle linear in the function body"})
                continue
            if s.name not in env:
                diags.append(ProgramDiagnostic("UNRESOLVED_NAME","error",f"cancel of unresolved task {s.name}")); continue
            target=_task_target(env[s.name].get("type",""))
            if target is None:
                diags.append(ProgramDiagnostic("CANCEL_NON_TASK","error",f"{s.name} is not a task")); continue
            state=env[s.name].get("task_state","pending")
            if state!="pending":
                diags.append(ProgramDiagnostic("TASK_ALREADY_RESOLVED","error",f"task {s.name} is already {state}")); continue
            env[s.name]["task_state"]="cancelled"
            out.append({"op":"task_cancel","name":s.name,"task":{"op":"var","name":s.name,"type":env[s.name]["type"]},"callee":target})
        elif s.kind == "throw":
            if throw_type is None:
                diags.append(ProgramDiagnostic("THROW_WITHOUT_EFFECT","error","throw is only valid in a function declaring 'with throw E'"))
                continue
            actual, ir = _expr_type_ir(s.expr, env, module, imports, signatures, type_defs, diags, unsupported, calls, throw_type, specializer)
            if actual != throw_type and actual != "Unknown":
                diags.append(ProgramDiagnostic("THROW_TYPE_MISMATCH","error",f"throw value is {actual}, declared error type is {throw_type}"))
            out.append({"op":"return","value":{"op":"variant","adt":runtime_ret,"variant":"err","tag":1,"type":runtime_ret,"payload_type":throw_type,"payload":ir},"exit_kind":"throw"})
        elif s.kind == "return":
            if s.expr is None:
                actual, ir = "Void", None
            else:
                actual, ir = _expr_type_ir(s.expr, env, module, imports, signatures, type_defs, diags, unsupported, calls, ret, specializer, allow_take=True)
            if actual != ret and actual != "Unknown":
                diags.append(ProgramDiagnostic("RETURN_TYPE_MISMATCH", "error", f"return type {actual}, expected {ret}"))
            if ret == "Vec<Int>" and actual == ret and ir is not None:
                if ir.get("op") == "var":
                    name = ir["name"]
                    meta = env.get(name, {})
                    if not meta.get("vec_owned"):
                        diags.append(ProgramDiagnostic("VEC_RETURN_REQUIRES_OWNER","error",f"cannot return borrowed Vec {name}"))
                    if meta.get("shared_borrows") or meta.get("mut_borrow"):
                        diags.append(ProgramDiagnostic("VEC_RETURN_BORROW_CONFLICT","error",f"cannot return Vec {name} with a live borrow"))
                elif ir.get("op") not in {"vec_new", "call"}:
                    diags.append(ProgramDiagnostic("VEC_RETURN_REQUIRES_OWNER","error","return requires an owned Vec binding, constructor or call"))
            row = {"op": "return", "exit_kind":"return"}
            if throw_type is not None:
                ok={"op":"variant","adt":runtime_ret,"variant":"ok","tag":0,"type":runtime_ret,"payload_type":ret}
                if ir is not None: ok["payload"]=ir
                row["value"]=ok
            elif ir is not None:
                row["value"] = ir
            out.append(row)
    return out


def _for_has_early_exit(stmts: list[StmtAst]) -> bool:
    for st in stmts:
        if st.kind in {"return","throw","cancel"}:
            return True
        if _for_has_early_exit(st.then_body) or _for_has_early_exit(st.else_body) or _for_has_early_exit(st.loop_body):
            return True
        if any(_for_has_early_exit(arm.body) for arm in st.match_arms):
            return True
    return False


def _expr_task_ops(e: ExprAst | None) -> set[str]:
    if e is None: return set()
    out={e.kind} if e.kind in {"spawn","await"} else set()
    for a in e.args: out |= _expr_task_ops(a)
    return out


def _nested_task_ops(stmts: list[StmtAst], depth: int = 0) -> list[dict[str,Any]]:
    out=[]
    for st in stmts:
        ops=_expr_task_ops(st.expr)
        if depth>0 and ops:
            out.append({"kind":"nested_task_control","operations":sorted(ops),"reason":"GPC-06 R1 keeps spawn/await/cancel in the linear function-body scope"})
        if depth>0 and st.kind=="cancel":
            out.append({"kind":"nested_task_control","operations":["cancel"],"reason":"GPC-06 R1 keeps spawn/await/cancel in the linear function-body scope"})
        if st.kind=="if":
            out += _nested_task_ops(st.then_body,depth+1); out += _nested_task_ops(st.else_body,depth+1)
        elif st.kind in {"while","for"}: out += _nested_task_ops(st.loop_body,depth+1)
        elif st.kind=="match":
            for arm in st.match_arms: out += _nested_task_ops(arm.body,depth+1)
    return out


def _cleanup_plan_ast(fn: FunctionAst) -> list[dict[str, Any]]:
    events=[]
    def walk(stmts: list[StmtAst], inherited: list[str], path: str):
        locals_: list[str]=[]
        for i,st in enumerate(stmts):
            p=f"{path}.{i}"
            if st.kind=="decl":
                locals_.append(st.name or "?")
            elif st.kind in {"return","throw"}:
                events.append({"path":p,"exit":st.kind,"cleanup":list(reversed(inherited+locals_))})
            elif st.kind=="if":
                walk(st.then_body,inherited+locals_,p+".then")
                walk(st.else_body,inherited+locals_,p+".else")
            elif st.kind in {"while","for"}:
                walk(st.loop_body,inherited+locals_,p+".body")
            elif st.kind=="match":
                for j,a in enumerate(st.match_arms): walk(a.body,inherited+locals_,p+f".arm{j}")
        if locals_:
            events.append({"path":path+".end","exit":"scope","cleanup":list(reversed(locals_))})
    walk(fn.body,[],"body")
    return events


def _cleanup_plan_semantic(fn: dict[str, Any]) -> list[dict[str, Any]]:
    events=[]
    def walk(stmts: list[dict[str,Any]], inherited: list[str], path: str):
        locals_: list[str]=[]
        for i,st in enumerate(stmts):
            p=f"{path}.{i}"; op=st.get("op")
            if op=="let":
                locals_.append(st.get("name") or "?")
            elif op=="return":
                events.append({"path":p,"exit":st.get("exit_kind","return"),"cleanup":list(reversed(inherited+locals_))})
            elif op=="if":
                walk(st.get("then",[]),inherited+locals_,p+".then")
                walk(st.get("else",[]),inherited+locals_,p+".else")
            elif op in {"while","for"}:
                walk(st.get("body",[]),inherited+locals_,p+".body")
            elif op=="match":
                for j,a in enumerate(st.get("arms",[])): walk(a.get("body",[]),inherited+locals_,p+f".arm{j}")
        if locals_:
            events.append({"path":path+".end","exit":"scope","cleanup":list(reversed(locals_))})
    walk(fn.get("body",[]),[],"body")
    return events


def _build_cleanup_manifest(ast_functions: dict[str, FunctionAst], semantic_functions: dict[str, dict[str, Any]]) -> dict[str, Any]:
    ast={k:_cleanup_plan_ast(v) for k,v in sorted(ast_functions.items()) if k in semantic_functions}
    sem={k:_cleanup_plan_semantic(semantic_functions[k]) for k in sorted(semantic_functions)}
    return {"contract":"LEXICAL_CLEANUP_PLAN_R1","ast":ast,"semantic":sem,"equivalent":ast==sem,"runtime_destructors":False}


def _detect_cycle(graph: dict[str, list[str]]) -> list[str] | None:
    state: dict[str, int] = {}
    stack: list[str] = []
    def visit(n: str) -> list[str] | None:
        state[n] = 1; stack.append(n)
        for m in graph.get(n, []):
            if state.get(m, 0) == 0:
                c = visit(m)
                if c: return c
            elif state.get(m) == 1:
                i = stack.index(m)
                return stack[i:] + [m]
        stack.pop(); state[n] = 2
        return None
    for n in graph:
        if state.get(n, 0) == 0:
            c = visit(n)
            if c: return c
    return None


_C_TYPE_SYMBOLS: ContextVar[dict[str, str] | None] = ContextVar("c_type_symbols", default=None)
_C_RUNNER_SYMBOLS: ContextVar[dict[str, str] | None] = ContextVar("c_runner_symbols", default=None)


def _runner_symbol(callee: str) -> str:
    return (_C_RUNNER_SYMBOLS.get() or {}).get(callee, "own_task_run_" + re.sub(r"[^A-Za-z0-9_]", "_", callee))


def _ctype(t: str) -> str:
    return (_C_TYPE_SYMBOLS.get() or {}).get(t, _legacy_ctype(t))


def _legacy_ctype(t: str) -> str:
    if t == "Int": return "int64_t"
    if t == "Bool": return "int"
    if t == "Void": return "void"
    target=_task_target(t)
    if target is not None: return "own_task_" + re.sub(r"[^A-Za-z0-9_]", "_", target)
    return "own_type_" + re.sub(r"[^A-Za-z0-9_]", "_", t)


def _lit(v: Any, t: str) -> str:
    if t == "Bool": return "1" if bool(v) else "0"
    if t == "Int": return c11_int_literal(v)
    raise ValueError(t)


def _mangle(canonical: str) -> str:
    return "own_" + re.sub(r"[^A-Za-z0-9_]", "_", canonical)


def _function_symbols(signatures, cfgs):
    """Keep public ABI names; disambiguate private functions deterministically."""
    legacy = {c: _mangle(c) for c in cfgs}
    foreign = {str(s.get("extern_symbol")): c for c, s in signatures.items()
               if s.get("extern_abi") is not None}
    owners = dict(foreign)
    result = {}
    for c in sorted(legacy):
        if not signatures[c].get("exported"):
            continue
        symbol = legacy[c]
        if symbol in owners:
            raise ValueError(f"C_SYMBOL_COLLISION: {owners[symbol]} and {c} map to {symbol}")
        owners[symbol] = c
        result[c] = symbol
    reserved = set(legacy.values()) | set(foreign)
    for c in sorted(legacy):
        if c in result:
            continue
        symbol = legacy[c]
        if symbol in owners:
            symbol = "own_private_" + c.encode("utf-8").hex()
            while symbol in reserved or symbol in owners:
                symbol += "_"
        owners[symbol] = c
        result[c] = symbol
    return result


def _collect_runtime_type_manifest(signatures: dict[str, dict[str, Any]], cfgs: dict[str, CFGFunction], type_defs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    used=set()
    for sig in signatures.values():
        if sig.get("generic_params"):
            continue
        used.add(sig["return_type"]); used.update(p["type"] for p in sig["params"])
    for fn in cfgs.values():
        used.update(v.type for v in fn.values.values())
    manifest={}
    pending=list(sorted(used))
    seen=set()
    while pending:
        t=pending.pop(0)
        if t in seen: continue
        seen.add(t)
        if t == "ReadIter<Int>":
            manifest[t]={"kind":"read_iter","element_type":"Int","borrowed":True,"exhaustion":"Option.none"}
            continue
        if t == "File":
            manifest[t]={"kind":"file","owned":True,"single_owner":True,"finalizer":"fclose","modes":["read","write"]}
            pending.extend(["Text","Bytes","FileError","Outcome<File, FileError>","Outcome<Bytes, FileError>","Outcome<Int, FileError>"])
            continue
        if t == "FileError":
            row=type_defs.get("FileError")
            manifest[t]={"kind":"sum","variants":list(row.get("variants",[])) if row else [],"predeclared":True,"file_error":True}
            continue
        if t == "Bytes":
            manifest[t]={"kind":"bytes","capacity":TEXT_BYTES_INLINE_CAPACITY,"owned":True,"validated_utf8":False,"indexing":"byteAt"}
            continue
        if t == "Text":
            manifest[t]={"kind":"text","capacity":TEXT_BYTES_INLINE_CAPACITY,"owned":True,"validated_utf8":True,"indexing":"scalarAt"}
            continue
        arr=_array_parts(t)
        if arr is not None:
            elem,n=arr
            manifest[t]={"kind":"array","element_type":elem,"length":n,"inline":True,"bounds_checked":True}
            if elem not in SUPPORTED_TYPES: pending.append(elem)
            continue
        vi=_vec_inner(t); si=_slice_inner(t); mi=_mut_slice_inner(t)
        if vi is not None:
            manifest[t]={"kind":"vec","element_type":vi,"owned":True,"growable":True,"bounds_checked":True,"allocator":"system-realloc-with-OOM-guard"}
            if vi not in SUPPORTED_TYPES: pending.append(vi)
            continue
        if si is not None or mi is not None:
            elem=si or mi
            manifest[t]={"kind":"slice","element_type":elem,"mutable":mi is not None,"owned":False,"borrowed":True,"bounds_checked":True}
            if elem not in SUPPORTED_TYPES: pending.append(elem)
            continue
        outcome=_outcome_parts(t)
        if outcome is not None:
            manifest[t]={"kind":"sum","variants":[{"name":"ok","payload_type":outcome[0],"tag":0},{"name":"err","payload_type":outcome[1],"tag":1}],"predeclared":True,"typed_error_outcome":True}
            pending.extend([outcome[0],outcome[1]])
            continue
        inner=_option_inner(t)
        if inner is not None:
            manifest[t]={"kind":"sum","variants":[{"name":"none","payload_type":None,"tag":0},{"name":"some","payload_type":inner,"tag":1}],"predeclared":True}
            pending.append(inner)
        elif t in type_defs:
            row=type_defs[t]
            if row.get("kind","sum") == "record":
                manifest[t]={"kind":"record","fields":list(row.get("fields",[])),"predeclared":False,"value_semantics":True}
                pending.extend(f.get("type") for f in row.get("fields",[]) if f.get("type"))
            else:
                manifest[t]={"kind":"sum","variants":list(row["variants"]),"predeclared":False}
                pending.extend(v.get("payload_type") for v in row["variants"] if v.get("payload_type"))
    return manifest


def _emit_type_defs(type_manifest: dict[str, Any]) -> list[str]:
    lines=[]
    emitted=set()
    def emit_one(t: str):
        if t in emitted or t not in type_manifest: return
        row=type_manifest[t]; kind=row.get("kind")
        deps=[]
        if kind=="sum": deps=[v.get("payload_type") for v in row.get("variants",[]) if v.get("payload_type")]
        elif kind=="record": deps=[f.get("type") for f in row.get("fields",[]) if f.get("type")]
        elif kind in {"array","vec","slice"}: deps=[row.get("element_type")]
        for dep in deps:
            if dep in type_manifest: emit_one(dep)
        c=_ctype(t)
        if kind == "file":
            lines.append(f"typedef struct {c} {{ FILE *fp; int live; int mode; }} {c};")
            lines.append("")
        elif kind in {"bytes","text"}:
            lines.append(f"typedef struct {c} {{ uint8_t data[{int(row.get('capacity',TEXT_BYTES_INLINE_CAPACITY))}]; int64_t len; }} {c};")
            lines.append("")
        elif kind=="array":
            lines.append(f"typedef struct {c} {{ {_ctype(row['element_type'])} data[{int(row['length'])}]; }} {c};")
            lines.append("")
        elif kind=="vec":
            lines.append(f"typedef struct {c} {{ {_ctype(row['element_type'])} *data; int64_t len; int64_t cap; }} {c};")
            lines.append("")
        elif kind=="slice":
            lines.append(f"typedef struct {c} {{ {_ctype(row['element_type'])} *data; int64_t len; }} {c};")
            lines.append("")
        elif kind=="read_iter":
            lines.append(f"typedef struct {c} {{ int64_t *data; int64_t len; int64_t pos; int exhausted; }} {c};")
            lines.append("")
        elif kind=="record":
            lines.append(f"typedef struct {c} {{")
            for f in row.get("fields",[]): lines.append(f"  {_ctype(f['type'])} {f['name']};")
            lines.append(f"}} {c};"); lines.append("")
        else:
            lines.append(f"typedef struct {c} {{")
            lines.append("  int tag;")
            payloads=[v for v in row["variants"] if v.get("payload_type") is not None]
            lines.append("  union {")
            if not payloads:
                lines.append("    char _empty;")
            else:
                for v in payloads:
                    pt=v['payload_type']
                    if pt == "Void": lines.append(f"    char p{v['tag']};")
                    else: lines.append(f"    {_ctype(pt)} p{v['tag']};")
            lines.append("  } data;")
            lines.append(f"}} {c};"); lines.append("")
        emitted.add(t)
    for t in sorted(type_manifest): emit_one(t)
    return lines


def _collect_task_specs(cfgs: dict[str, CFGFunction]) -> dict[str, dict[str, Any]]:
    specs={}
    for fn in cfgs.values():
        for b in fn.blocks:
            for ins in b.instructions:
                if ins.op!="spawn": continue
                callee=str(ins.literal); target=cfgs.get(callee)
                if target is None: continue
                specs[callee]={
                    "task_type":_task_type(callee),
                    "return_type":target.return_type,
                    "params":[{"type":target.values[v].type,"source_name":target.values[v].source_name or v} for v in target.params],
                }
    return specs



def _threads_include_lines(uses_tasks: bool = True) -> list[str]:
    """REV89: C11 <threads.h> is absent from Apple libc. Off macOS the emitted text is
    byte-identical to REV88; on macOS a pthread-backed shim provides the two calls used
    (thrd_create/thrd_join), and the real header is still preferred when present."""
    import sys as _sys
    if _sys.platform != "darwin":
        return ["#include <threads.h>"]
    if not uses_tasks:
        return []  # macOS programs without spawn need no thread header or shim
    return [
        "#if defined(__has_include)",
        "#if __has_include(<threads.h>)",
        "#define PRIME_HAVE_C11_THREADS 1",
        "#endif",
        "#endif",
        "#ifdef PRIME_HAVE_C11_THREADS",
        "#include <threads.h>",
        "#else",
        "#include <pthread.h>",
        "typedef pthread_t thrd_t;",
        "typedef int (*thrd_start_t)(void *);",
        "enum { thrd_success = 0, thrd_error = 2 };",
        "typedef struct prime_thrd_box { thrd_start_t fn; void *arg; } prime_thrd_box;",
        "static void *prime_thrd_tramp(void *raw) { prime_thrd_box b = *(prime_thrd_box *)raw; free(raw); return (void *)(intptr_t)b.fn(b.arg); }",
        "static int thrd_create(thrd_t *t, thrd_start_t fn, void *arg) { prime_thrd_box *b = (prime_thrd_box *)malloc(sizeof *b); if (!b) return thrd_error; b->fn = fn; b->arg = arg; if (pthread_create(t, NULL, prime_thrd_tramp, b) != 0) { free(b); return thrd_error; } return thrd_success; }",
        "static int thrd_join(thrd_t t, int *res) { void *r = NULL; if (pthread_join(t, &r) != 0) return thrd_error; if (res) *res = (int)(intptr_t)r; return thrd_success; }",
        "#endif",
    ]

def _emit_task_defs(task_specs: dict[str,dict[str,Any]], mangles: dict[str,str]) -> list[str]:
    lines=[]
    for callee,spec in sorted(task_specs.items()):
        ctype=_ctype(spec["task_type"]); runner=_runner_symbol(callee)
        lines.append(f"typedef struct {ctype} {{")
        lines.append("  thrd_t thread;"); lines.append("  int joined;"); lines.append("  int cancelled;")
        for i,p in enumerate(spec["params"]): lines.append(f"  {_ctype(p['type'])} a{i};")
        lines.append(f"  {_ctype(spec['return_type'])} result;")
        lines.append(f"}} {ctype};")
        lines.append(f"static int {runner}(void *raw);")
        lines.append("")
    return lines


def _emit_task_runners(task_specs: dict[str,dict[str,Any]], mangles: dict[str,str]) -> list[str]:
    lines=[]
    for callee,spec in sorted(task_specs.items()):
        ctype=_ctype(spec["task_type"]); runner=_runner_symbol(callee)
        args=", ".join(f"t->a{i}" for i,_ in enumerate(spec["params"]))
        lines.append(f"static int {runner}(void *raw) {{")
        lines.append(f"  {ctype} *t = ({ctype}*)raw;")
        lines.append(f"  t->result = {mangles[callee]}({args});")
        lines.append("  return 0;")
        lines.append("}"); lines.append("")
    return lines


def _c_mut_vec_parameter(meta) -> bool:
    return meta.type == "Vec<Int>" and meta.ownership == "mut"


def _c_take_vec_parameter(meta) -> bool:
    return meta.type == "Vec<Int>" and meta.ownership == "take"


def _c_parameter_type(meta) -> str:
    return _ctype(meta.type) + (" *" if _c_mut_vec_parameter(meta) else "")


def _emit_c_function(canonical: str, fn: CFGFunction, mangles: dict[str, str], extern_symbols: dict[str, str] | None = None, cfgs: dict[str, CFGFunction] | None = None) -> list[str]:
    extern_symbols = extern_symbols or {}
    cfgs = cfgs or {}
    params = [{"ssa": vid, "name": fn.values[vid].source_name or vid, "type": fn.values[vid].type} for vid in fn.params]
    sig = ", ".join(f"{_c_parameter_type(fn.values[p['ssa']])} p_{p['ssa']}" for p in params) or "void"
    lines = [f"static {_ctype(fn.return_type)} {mangles[canonical]}({sig}) {{", "  int __pred = -1;"]
    for vid, meta in sorted(fn.values.items(), key=lambda x: int(x[0][1:])):
        if meta.type != "Void":
            init=" = 0;" if meta.type in {"Int","Bool"} else " = {0};"
            lines.append(f"  {_ctype(meta.type)} {vid}{init}")
    for p in params:
        vid = p['ssa']
        deref = "*" if _c_mut_vec_parameter(fn.values[vid]) else ""
        lines.append(f"  {vid} = {deref}p_{vid};")
    lines.append(f"  goto L_{mangles[canonical]}_{fn.entry};")
    block_index = {b.id: i for i, b in enumerate(fn.blocks)}
    dominators = compute_dominators(fn)
    for b in fn.blocks:
        lines.append(f"L_{mangles[canonical]}_{b.id}: ;")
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
            elif ins.op == "const": lines.append(f"  {ins.result} = {_lit(ins.literal, fn.values[ins.result].type)};")
            elif ins.op in {"bind", "assign"}:
                if ins.op == "bind" and _vec_inner(fn.values[ins.result].type) is not None:
                    lines.append(f"  free({ins.result}.data);")
                    lines.append(f"  {ins.result} = {ins.args[0]};")
                    lines.append(f"  {ins.args[0]}.data = NULL; {ins.args[0]}.len = 0; {ins.args[0]}.cap = 0;")
                else:
                    lines.append(f"  {ins.result} = {ins.args[0]};")
            elif ins.op in {"add", "sub", "mul"}:
                lines.extend(checked_arithmetic(ins.op, ins.result, *ins.args))
            elif ins.op in {"div", "rem"}:
                lines.extend(checked_division(ins.op, ins.result, *ins.args))
            elif ins.op in {"shl", "shr"}:
                lines.extend(checked_shift(ins.op, ins.result, *ins.args))
            elif ins.op in BITWISE_C:
                lines.append(f"  {ins.result} = {ins.args[0]} {BITWISE_C[ins.op]} {ins.args[1]};")
            elif ins.op in {"eq", "ne", "lt", "le", "gt", "ge"}:
                sym = {"eq":"==", "ne":"!=", "lt":"<", "le":"<=", "gt":">", "ge":">="}[ins.op]
                lines.append(f"  {ins.result} = ({ins.args[0]} {sym} {ins.args[1]}) ? 1 : 0;")
            elif ins.op == "spawn":
                target=str(ins.literal); runner=_runner_symbol(target)
                lines.append(f"  {ins.result}.joined = 0; {ins.result}.cancelled = 0;")
                for i,arg in enumerate(ins.args): lines.append(f"  {ins.result}.a{i} = {arg};")
                lines.append(f"  if (thrd_create(&{ins.result}.thread, {runner}, &{ins.result}) != thrd_success) abort();")
            elif ins.op == "await":
                task=ins.args[0]
                lines.append(f"  if (!{task}.joined) {{ thrd_join({task}.thread, NULL); {task}.joined = 1; }}")
                lines.append(f"  {ins.result} = {task}.result;")
            elif ins.op == "task_cancel":
                task=ins.args[0]
                lines.append(f"  {task}.cancelled = 1;")
                lines.append(f"  if (!{task}.joined) {{ thrd_join({task}.thread, NULL); {task}.joined = 1; }}")
            elif ins.op == "call":
                target = str(ins.literal)
                target_cfg = cfgs.get(target)
                if target_cfg is not None:
                    if len(ins.args) != len(target_cfg.params):
                        raise ValueError(f"call argument count mismatch for {target}")
                    args = ", ".join(("&" if _c_mut_vec_parameter(target_cfg.values[p]) else "") + a
                                     for a, p in zip(ins.args, target_cfg.params))
                else:
                    args = ", ".join(ins.args)
                cname = mangles.get(target) or extern_symbols.get(target)
                if cname is None:
                    raise ValueError(f"unknown call target {target}")
                if _vec_inner(fn.values[ins.result].type) is not None:
                    # A call result is a fresh owner slot, possibly reused on a loop back edge.
                    lines.append(f"  free({ins.result}.data);")
                lines.append(f"  {ins.result} = {cname}({args});")
                if target_cfg is not None:
                    for arg, param in zip(ins.args, target_cfg.params):
                        if _c_take_vec_parameter(target_cfg.values[param]):
                            lines.append(f"  {arg}.data = NULL; {arg}.len = 0; {arg}.cap = 0;")
            elif ins.op == "record":
                fields=list((ins.literal or {}).get("fields",[]))
                for field,arg in zip(fields,ins.args): lines.append(f"  {ins.result}.{field} = {arg};")
            elif ins.op == "field":
                field=str((ins.literal or {}).get("field")); lines.append(f"  {ins.result} = {ins.args[0]}.{field};")
            elif ins.op == "array":
                for i,arg in enumerate(ins.args): lines.append(f"  {ins.result}.data[{i}] = {arg};")
            elif ins.op == "index":
                n=int((ins.literal or {}).get("length",0)); idxv=ins.args[1]
                lines.append(f"  if ({idxv} < 0 || {idxv} >= {n}) {{ fprintf(stderr, \"INDEX_ERROR\\n\"); abort(); }}")
                lines.append(f"  {ins.result} = {ins.args[0]}.data[{idxv}];")
            elif ins.op == "text_const":
                raw=list(ins.literal or [])
                lines.append(f"  {ins.result}.len = {len(raw)};")
                for i,bv in enumerate(raw): lines.append(f"  {ins.result}.data[{i}] = {int(bv)};")
            elif ins.op == "bytes_new":
                lines.append(f"  {ins.result}.len = {len(ins.args)};")
                for i,arg in enumerate(ins.args):
                    lines.append(f"  if ({arg} < 0 || {arg} > 255) {{ fprintf(stderr, \"BYTE_ERROR\\n\"); abort(); }}")
                    lines.append(f"  {ins.result}.data[{i}] = (uint8_t){arg};")
            elif ins.op in {"bytes_len","text_byte_len"}:
                lines.append(f"  {ins.result} = {ins.args[0]}.len;")
            elif ins.op == "bytes_at":
                base,idxv=ins.args
                lines.append(f"  if ({idxv} < 0 || {idxv} >= {base}.len) {{ fprintf(stderr, \"INDEX_ERROR\\n\"); abort(); }}")
                lines.append(f"  {ins.result} = (int64_t){base}.data[{idxv}];")
            elif ins.op == "text_scalar_len":
                lines.append(f"  {ins.result} = own_utf8_scalar_len({ins.args[0]}.data, {ins.args[0]}.len);")
            elif ins.op == "text_scalar_at":
                lines.append(f"  {ins.result} = own_utf8_scalar_at({ins.args[0]}.data, {ins.args[0]}.len, {ins.args[1]});")
            elif ins.op == "text_to_bytes":
                lines.append(f"  {ins.result}.len = {ins.args[0]}.len;")
                lines.append(f"  for (int64_t __i=0; __i<{ins.args[0]}.len; ++__i) {ins.result}.data[__i] = {ins.args[0]}.data[__i];")
            elif ins.op == "text_from_bytes":
                lines.append(f"  if (own_utf8_valid({ins.args[0]}.data, {ins.args[0]}.len)) {{")
                lines.append(f"    {ins.result}.tag = 1; {ins.result}.data.p1.len = {ins.args[0]}.len;")
                lines.append(f"    for (int64_t __i=0; __i<{ins.args[0]}.len; ++__i) {ins.result}.data.p1.data[__i] = {ins.args[0]}.data[__i];")
                lines.append("  } else {")
                lines.append(f"    {ins.result}.tag = 0;")
                lines.append("  }")
            elif ins.op == "file_open_read":
                lines.append(f"  {ins.result} = own_file_open({ins.args[0]}, 1);")
            elif ins.op == "file_open_write":
                lines.append(f"  {ins.result} = own_file_open({ins.args[0]}, 2);")
            elif ins.op == "file_read_all":
                lines.append(f"  {ins.result} = own_file_read_all({ins.args[0]});")
            elif ins.op == "file_write_all":
                lines.append(f"  {ins.result} = own_file_write_all({ins.args[0]}, {ins.args[1]});")
            elif ins.op == "file_finalize":
                lines.append(f"  if ({ins.args[0]}.live && {ins.args[0]}.fp) {{ fclose({ins.args[0]}.fp); {ins.args[0]}.fp = NULL; {ins.args[0]}.live = 0; }}")
            elif ins.op == "vec_new":
                n=len(ins.args); cap=0 if n==0 else 4
                while cap < n: cap *= 2
                lines.append(f"  free({ins.result}.data);")
                lines.append(f"  {ins.result}.len = {n}; {ins.result}.cap = {cap}; {ins.result}.data = NULL;")
                if cap:
                    lines.append(f"  {ins.result}.data = ({_ctype(fn.values[ins.result].type)}.data ? NULL : NULL);") if False else None
                    elem_t=_vec_inner(fn.values[ins.result].type) or "Int"
                    lines.append(f"  if ((uintmax_t){cap} > SIZE_MAX / sizeof({_ctype(elem_t)})) {{ fprintf(stderr, \"OOM_ERROR\\n\"); abort(); }}")
                    lines.append(f"  {ins.result}.data = ({_ctype(elem_t)}*)malloc(sizeof({_ctype(elem_t)}) * {cap});")
                    lines.append(f"  if (!{ins.result}.data) {{ fprintf(stderr, \"OOM_ERROR\\n\"); abort(); }}")
                    for i,arg in enumerate(ins.args): lines.append(f"  {ins.result}.data[{i}] = {arg};")
            elif ins.op == "vec_reinit":
                dst,src=ins.args
                lines.append(f"  free({dst}.data);")
                lines.append(f"  {dst} = {src};")
                lines.append(f"  {src}.data = NULL; {src}.len = 0; {src}.cap = 0;")
            elif ins.op == "vec_push":
                vec,val=ins.args
                elem_t=_vec_inner(fn.values[vec].type) or "Int"
                lines.append(f"  if ({vec}.len == {vec}.cap) {{")
                lines.append(f"    if ({vec}.cap > INT64_MAX / 2) {{ fprintf(stderr, \"OOM_ERROR\\n\"); abort(); }}")
                lines.append(f"    int64_t nc = {vec}.cap ? {vec}.cap * 2 : 4;")
                lines.append(f"    if ((uintmax_t)nc > SIZE_MAX / sizeof({_ctype(elem_t)})) {{ fprintf(stderr, \"OOM_ERROR\\n\"); abort(); }}")
                lines.append(f"    void *np = realloc({vec}.data, sizeof({_ctype(elem_t)}) * (size_t)nc);")
                lines.append(f"    if (!np) {{ fprintf(stderr, \"OOM_ERROR\\n\"); abort(); }}")
                lines.append(f"    {vec}.data = ({_ctype(elem_t)}*)np; {vec}.cap = nc;")
                lines.append("  }")
                lines.append(f"  {vec}.data[{vec}.len++] = {val};")
            elif ins.op == "vec_pop":
                vec=ins.args[0]
                lines.append(f"  if ({vec}.len <= 0) {{ fprintf(stderr, \"INDEX_ERROR\\n\"); abort(); }}")
                lines.append(f"  {ins.result} = {vec}.data[--{vec}.len];")
            elif ins.op == "vec_set":
                vec,idxv,val=ins.args
                lines.append(f"  if ({idxv} < 0 || {idxv} >= {vec}.len) {{ fprintf(stderr, \"INDEX_ERROR\\n\"); abort(); }}")
                lines.append(f"  {vec}.data[{idxv}] = {val};")
            elif ins.op == "slice_borrow":
                vec,startv,lenv=ins.args
                lines.append(f"  if ({startv} < 0 || {lenv} < 0 || {startv} > {vec}.len || {lenv} > {vec}.len - {startv}) {{ fprintf(stderr, \"INDEX_ERROR\\n\"); abort(); }}")
                lines.append(f"  {ins.result}.data = {startv} ? {vec}.data + {startv} : {vec}.data; {ins.result}.len = {lenv};")
            elif ins.op == "slice_release":
                lines.append("  /* lexical borrow release: no runtime ownership action */")
            elif ins.op == "slice_set":
                sl,idxv,val=ins.args
                lines.append(f"  if ({idxv} < 0 || {idxv} >= {sl}.len) {{ fprintf(stderr, \"INDEX_ERROR\\n\"); abort(); }}")
                lines.append(f"  {sl}.data[{idxv}] = {val};")
            elif ins.op == "iter_start":
                vec=ins.args[0]
                lines.append(f"  {ins.result}.data = {vec}.data; {ins.result}.len = {vec}.len;")
                lines.append(f"  {ins.result}.pos = 0; {ins.result}.exhausted = 0;")
            elif ins.op == "iter_next":
                it=ins.args[0]
                lines.append(f"  if ({it}.exhausted || {it}.pos >= {it}.len) {{")
                lines.append(f"    {it}.exhausted = 1; {ins.result}.tag = 0;")
                lines.append("  } else {")
                lines.append(f"    {ins.result}.tag = 1; {ins.result}.data.p1 = {it}.data[{it}.pos++];")
                lines.append("  }")
            elif ins.op == "collection_len":
                lines.append(f"  {ins.result} = {ins.args[0]}.len;")
            elif ins.op in {"vec_index","slice_index"}:
                base,idxv=ins.args
                lines.append(f"  if ({idxv} < 0 || {idxv} >= {base}.len) {{ fprintf(stderr, \"INDEX_ERROR\\n\"); abort(); }}")
                lines.append(f"  {ins.result} = {base}.data[{idxv}];")
            elif ins.op == "variant":
                tag=int(ins.literal["tag"])
                lines.append(f"  {ins.result}.tag = {tag};")
                if ins.args:
                    lines.append(f"  {ins.result}.data.p{tag} = {ins.args[0]};")
            elif ins.op == "variant_is":
                lines.append(f"  {ins.result} = ({ins.args[0]}.tag == {int(ins.literal)}) ? 1 : 0;")
            elif ins.op == "variant_payload":
                lines.append(f"  {ins.result} = {ins.args[0]}.data.p{int(ins.literal)};")
            else: raise ValueError(f"unsupported program backend op {ins.op}")
        t = b.terminator
        if t is None: raise ValueError("missing terminator")
        if t.kind == "jump": lines.append(f"  __pred = {block_index[b.id]}; goto L_{mangles[canonical]}_{t.target};")
        elif t.kind == "branch": lines.append(f"  __pred = {block_index[b.id]}; if ({t.cond}) goto L_{mangles[canonical]}_{t.true}; else goto L_{mangles[canonical]}_{t.false};")
        elif t.kind == "return":
            owned_vecs=[vid for vid in fn.params if _c_take_vec_parameter(fn.values[vid])]
            for block in fn.blocks:
                for instruction in block.instructions:
                    if instruction.op in {"vec_new", "bind", "call"} and instruction.result is not None and _vec_inner(fn.values[instruction.result].type) is not None:
                        owned_vecs.append(instruction.result)
            for vid in sorted(set(owned_vecs), key=lambda x:int(x[1:]), reverse=True):
                if fn.return_type == "Vec<Int>" and vid == t.value:
                    continue  # Transfer the sole owner to the caller.
                lines.append(f"  free({vid}.data); {vid}.data = NULL; {vid}.len = 0; {vid}.cap = 0;")
            for vid in fn.params:
                if _c_mut_vec_parameter(fn.values[vid]):
                    lines.append(f"  *p_{vid} = {vid};")
            lines.append("  return;" if fn.return_type == "Void" else f"  return {t.value};")
    lines += ["}", ""]
    return lines


def _build_artifact(entry: str, signatures: dict[str, dict[str, Any]], cfgs: dict[str, CFGFunction], type_defs: dict[str, dict[str, Any]], specialization_manifest: dict[str,Any] | None = None, cleanup_manifest: dict[str,Any] | None = None) -> ProgramArtifact:
    types = _collect_runtime_type_manifest(signatures, cfgs, type_defs)
    tasks = _collect_task_specs(cfgs)
    occupied = set(_function_symbols(signatures, cfgs).values())
    occupied.update(str(v["extern_symbol"]) for v in signatures.values() if v.get("extern_abi") is not None)
    type_names = set(types) | {v["task_type"] for v in tasks.values()}
    candidates = [("type", t, _legacy_ctype(t)) for t in sorted(type_names)]
    candidates += [("runner", c, "own_task_run_" + re.sub(r"[^A-Za-z0-9_]", "_", c)) for c in sorted(tasks)]
    reserved = occupied | {name for _, _, name in candidates}
    maps = {"type": {}, "runner": {}}
    for kind, identity, name in candidates:
        if name in occupied:
            name = "own_internal_" + kind + "_" + identity.encode("utf-8").hex()
            while name in reserved or name in occupied:
                name += "_"
        occupied.add(name)
        maps[kind][identity] = name
    type_token = _C_TYPE_SYMBOLS.set(maps["type"])
    runner_token = _C_RUNNER_SYMBOLS.set(maps["runner"])
    try:
        return _build_artifact_scoped(entry, signatures, cfgs, type_defs, specialization_manifest, cleanup_manifest)
    finally:
        _C_RUNNER_SYMBOLS.reset(runner_token)
        _C_TYPE_SYMBOLS.reset(type_token)


def _build_artifact_scoped(entry, signatures, cfgs, type_defs, specialization_manifest=None, cleanup_manifest=None):
    order = sorted(cfgs)
    extern_sigs={c:s for c,s in signatures.items() if s.get("extern_abi") is not None}
    extern_symbols={c:str(s.get("extern_symbol")) for c,s in extern_sigs.items()}
    mangles = _function_symbols(signatures, cfgs)
    type_manifest=_collect_runtime_type_manifest(signatures,cfgs,type_defs)
    task_specs=_collect_task_specs(cfgs)
    # C typedefs and function symbols share the ordinary identifier namespace.
    owners = {symbol: canonical for canonical, symbol in mangles.items()}
    owners.update({symbol: canonical for canonical, symbol in extern_symbols.items()})
    def reserve(symbol, identity):
        if symbol in owners:
            raise ValueError(f"C_SYMBOL_COLLISION: {owners[symbol]} and {identity} map to {symbol}")
        owners[symbol] = identity
    for t in sorted(type_manifest):
        reserve(_ctype(t), f"type {t}")
    for callee, spec in sorted(task_specs.items()):
        reserve(_ctype(spec["task_type"]), f"task {callee}")
        reserve(_runner_symbol(callee), f"runner {callee}")
    abi_manifest={
        "contract":"GPC-07_FFI_ABI_LAYOUT_R1",
        "abi":"c",
        "scalar_layout":{
            "Int":{"c_type":"int64_t","bits":64,"signed":True,"passing":"by_value","alignment":"target _Alignof(int64_t)"},
        },
        "extern_functions":{
            c:{
                "abi":s.get("extern_abi"),
                "symbol":s.get("extern_symbol"),
                "params":[{"name":p["name"],"type":p["type"],"c_type":"int64_t"} for p in s["params"]],
                "return_type":s["return_type"],
                "return_c_type":"int64_t",
                "requires_capability":"unsafe",
            } for c,s in sorted(extern_sigs.items())
        },
    }
    lines = [
        "/* Generated by Compiler Lab; GPC07 C-ABI scalar FFI backend */",
        "#include <stdint.h>", "#include <inttypes.h>", "#include <stdio.h>", "#include <stdlib.h>", "#include <errno.h>", *_threads_include_lines(bool(task_specs)), "#include <string.h>",
        "_Static_assert(sizeof(int64_t) == 8, \"GPC07 requires 64-bit int64_t\");", "",
    ]
    lines += _emit_type_defs(type_manifest)
    if "Text" in type_manifest or "Bytes" in type_manifest:
        lines += [
            "static int own_utf8_next(const uint8_t *d, int64_t n, int64_t *i, int64_t *cp) {",
            "  if (*i >= n) return 0; uint8_t b0=d[(*i)++];",
            "  if (b0 <= 0x7F) { *cp=b0; return 1; }",
            "  if (b0 >= 0xC2 && b0 <= 0xDF) { if (*i>=n) return -1; uint8_t b1=d[(*i)++]; if (b1<0x80||b1>0xBF) return -1; *cp=((b0&0x1F)<<6)|(b1&0x3F); return 1; }",
            "  if (b0 >= 0xE0 && b0 <= 0xEF) { if (*i+1>=n) return -1; uint8_t b1=d[(*i)++],b2=d[(*i)++]; if(b1<0x80||b1>0xBF||b2<0x80||b2>0xBF) return -1; if(b0==0xE0&&b1<0xA0) return -1; if(b0==0xED&&b1>0x9F) return -1; *cp=((b0&0x0F)<<12)|((b1&0x3F)<<6)|(b2&0x3F); return 1; }",
            "  if (b0 >= 0xF0 && b0 <= 0xF4) { if (*i+2>=n) return -1; uint8_t b1=d[(*i)++],b2=d[(*i)++],b3=d[(*i)++]; if(b1<0x80||b1>0xBF||b2<0x80||b2>0xBF||b3<0x80||b3>0xBF) return -1; if(b0==0xF0&&b1<0x90) return -1; if(b0==0xF4&&b1>0x8F) return -1; *cp=((b0&7)<<18)|((b1&0x3F)<<12)|((b2&0x3F)<<6)|(b3&0x3F); return 1; }",
            "  return -1;",
            "}",
            "static int own_utf8_valid(const uint8_t *d, int64_t n) { int64_t i=0,cp=0; while(i<n){ if(own_utf8_next(d,n,&i,&cp)!=1) return 0; } return 1; }",
            "static int64_t own_utf8_scalar_len(const uint8_t *d, int64_t n) { int64_t i=0,cp=0,c=0; while(i<n){ if(own_utf8_next(d,n,&i,&cp)!=1) abort(); ++c; } return c; }",
            "static int64_t own_utf8_scalar_at(const uint8_t *d, int64_t n, int64_t target) { if(target<0){ fprintf(stderr, \"INDEX_ERROR\\n\"); abort(); } int64_t i=0,cp=0,c=0; while(i<n){ if(own_utf8_next(d,n,&i,&cp)!=1) abort(); if(c==target) return cp; ++c; } fprintf(stderr, \"INDEX_ERROR\\n\"); abort(); }",
            "",
        ]
    if "File" in type_manifest:
        file_t=_ctype("File"); ferr_t=_ctype("FileError")
        out_file=_ctype("Outcome<File, FileError>"); out_bytes=_ctype("Outcome<Bytes, FileError>"); out_int=_ctype("Outcome<Int, FileError>"); text_t=_ctype("Text"); bytes_t=_ctype("Bytes")
        lines += [
            f"static {ferr_t} own_file_err(int tag) {{ {ferr_t} e={{0}}; e.tag=tag; return e; }}",
            f"static int own_path_cstr({text_t} p, char out[65]) {{ if(p.len < 0 || p.len > 64) return 0; for(int64_t i=0;i<p.len;++i){{ if(p.data[i]==0) return 0; out[i]=(char)p.data[i]; }} out[p.len]='\\0'; return 1; }}",
            f"static {out_file} own_file_open({text_t} path, int mode) {{",
            f"  {out_file} o={{0}}; char p[65]; if(!own_path_cstr(path,p)) {{ o.tag=1; o.data.p1=own_file_err(3); return o; }}",
            '  FILE *fp=fopen(p, mode==1 ? "rb" : "wb");',
            "  if(!fp){ int tag=(errno==ENOENT)?0:(errno==EACCES?1:3); o.tag=1; o.data.p1=own_file_err(tag); return o; }",
            "  o.tag=0; o.data.p0.fp=fp; o.data.p0.live=1; o.data.p0.mode=mode; return o;",
            "}",
            f"static {out_int} own_file_write_all({file_t} f, {bytes_t} b) {{",
            f"  {out_int} o={{0}}; if(!f.live || !f.fp || f.mode!=2) {{ o.tag=1; o.data.p1=own_file_err(2); return o; }}",
            "  size_t n=fwrite(b.data,1,(size_t)b.len,f.fp);",
            "  if(n!=(size_t)b.len || fflush(f.fp)!=0){ o.tag=1; o.data.p1=own_file_err(3); return o; }",
            "  o.tag=0; o.data.p0=(int64_t)n; return o;",
            "}",
            f"static {out_bytes} own_file_read_all({file_t} f) {{",
            f"  {out_bytes} o={{0}}; if(!f.live || !f.fp || f.mode!=1) {{ o.tag=1; o.data.p1=own_file_err(2); return o; }}",
            "  uint8_t tmp[65]; size_t n=fread(tmp,1,65,f.fp); if(ferror(f.fp)){ o.tag=1; o.data.p1=own_file_err(3); return o; }",
            "  if(n>64 || !feof(f.fp)){ o.tag=1; o.data.p1=own_file_err(3); return o; }",
            "  o.tag=0; o.data.p0.len=(int64_t)n; for(size_t i=0;i<n;++i) o.data.p0.data[i]=tmp[i]; return o;",
            "}",
            "",
        ]
    lines += _emit_task_defs(task_specs,mangles)
    for c,s in sorted(extern_sigs.items()):
        ps=", ".join("int64_t" for _ in s["params"]) or "void"
        lines.append(f"extern int64_t {extern_symbols[c]}({ps});")
    if extern_sigs: lines.append("")
    for c in order:
        fn = cfgs[c]
        ps = ", ".join(_c_parameter_type(fn.values[v]) for v in fn.params) or "void"
        lines.append(f"static {_ctype(fn.return_type)} {mangles[c]}({ps});")
    lines.append("")
    lines += _emit_task_runners(task_specs,mangles)
    for c in order: lines += _emit_c_function(c, cfgs[c], mangles, extern_symbols, cfgs)
    ef = cfgs[entry]
    params = [{"ssa": v, "name": ef.values[v].source_name or v, "type": ef.values[v].type} for v in ef.params]
    lines += [
        "static int parse_i64(const char *s, int64_t *out) { char *end=NULL; errno=0; long long v=strtoll(s,&end,10); if(errno||!end||end==s||*end!='\\0') return 0; *out=(int64_t)v; return 1; }",
        "static int parse_bool(const char *s, int *out) { if(s[0]=='0'&&s[1]=='\\0'){*out=0;return 1;} if(s[0]=='1'&&s[1]=='\\0'){*out=1;return 1;} return 0; }",
        "int main(int argc, char **argv) {",
        f"  if (argc != {len(params)+1}) {{ fprintf(stderr, \"ARG_ERROR\\n\"); return 64; }}",
    ]
    for i, p in enumerate(params, 1):
        if p["type"] == "Int": lines.append(f"  int64_t a_{p['ssa']}; if(!parse_i64(argv[{i}],&a_{p['ssa']})) return 65;")
        elif p["type"] == "Bool": lines.append(f"  int a_{p['ssa']}; if(!parse_bool(argv[{i}],&a_{p['ssa']})) return 65;")
        else: raise ValueError(f"unsupported entry ABI type {p['type']}")
    args = ", ".join(f"a_{p['ssa']}" for p in params)
    lines.append('  printf("EFFECTS:\\n");')
    if ef.return_type == "Int":
        lines += [f"  int64_t r={mangles[entry]}({args});", '  printf("RESULT:I:%" PRId64 "\\n", r);']
    elif ef.return_type == "Bool":
        lines += [f"  int r={mangles[entry]}({args});", '  printf("RESULT:B:%d\\n", r?1:0);']
    elif ef.return_type == "Void":
        lines += [f"  {mangles[entry]}({args});", '  printf("RESULT:V\\n");']
    elif _outcome_parts(ef.return_type) == ("Int", "FileError"):
        rt=_ctype(ef.return_type)
        lines += [f"  {rt} r={mangles[entry]}({args});", '  if(r.tag!=0){ fprintf(stderr,"FILE_ERROR:%d\\n", r.data.p1.tag); return 74; }', '  printf("RESULT:I:%" PRId64 "\\n", r.data.p0);']
    elif _outcome_parts(ef.return_type) == ("Bool", "FileError"):
        rt=_ctype(ef.return_type)
        lines += [f"  {rt} r={mangles[entry]}({args});", '  if(r.tag!=0){ fprintf(stderr,"FILE_ERROR:%d\\n", r.data.p1.tag); return 74; }', '  printf("RESULT:B:%d\\n", r.data.p0?1:0);']
    else: raise ValueError(f"unsupported entry return ABI type {ef.return_type}")
    lines += ["  return 0;", "}", ""]
    sig_manifest = {k: signatures[k] for k in sorted(signatures)}
    cfg_manifest = {k: {"cfg_contract": cfgs[k].cfg_contract, "return_type": cfgs[k].return_type, "effects": list(cfgs[k].function_effects)} for k in sorted(cfgs)}
    return ProgramArtifact(PROGRAM_CONTRACT, "C", "C11", "\n".join(lines), entry, order, sig_manifest, cfg_manifest, type_manifest, dict(specialization_manifest or {}), dict(cleanup_manifest or {}), abi_manifest)


def compile_own_program(sources: dict[str, str], entry: str) -> ProgramReport:
    report = ProgramReport(entry)
    module_sources: dict[str, str] = {}
    for source_name, text in sorted(sources.items()):
        mod, diags = parse_own_syntax(text, source_name)
        for d in diags:
            report.diagnostics.append(ProgramDiagnostic(d.code, d.severity, d.message, {"source": source_name}))
        if mod is None:
            continue
        if not mod.name:
            report.diagnostics.append(ProgramDiagnostic("MODULE_REQUIRED", "error", f"{source_name} has no module declaration")); continue
        if mod.name in report.modules:
            report.diagnostics.append(ProgramDiagnostic("DUPLICATE_MODULE", "error", f"duplicate module {mod.name}")); continue
        report.modules[mod.name] = mod
        module_sources[mod.name] = source_name
    for name, mod in report.modules.items():
        for code, message in expand_collection_algorithms(mod, report.modules):
            report.diagnostics.append(ProgramDiagnostic(code, "error", message, {"source": module_sources[name]}))
    if any(d.severity == "error" for d in report.diagnostics):
        return report

    # Build nominal value-type registry before normalizing function signatures.
    # FileError is a predeclared closed ADT for PCR2-04B/04C typed external failures.
    report.type_defs["FileError"]={"canonical":"FileError","module":"<prelude>","name":"FileError","kind":"sum","exported":True,"generic_params":[],"predeclared":True,"variants":[
        {"name":"notFound","payload_type":None,"tag":0},
        {"name":"permissionDenied","payload_type":None,"tag":1},
        {"name":"invalidMode","payload_type":None,"tag":2},
        {"name":"ioFailure","payload_type":None,"tag":3},
    ]}
    # Closed sums remain GPC-03; records are PCR2-01. The namespace is shared.
    for module, mod in sorted(report.modules.items()):
        seen_types=set()
        for td in mod.types:
            if td.name in {"FileError","File"}:
                report.diagnostics.append(ProgramDiagnostic("RESERVED_TYPE_NAME","error",f"{td.name} is reserved by the prelude")); continue
            if td.name in seen_types:
                report.diagnostics.append(ProgramDiagnostic("DUPLICATE_TYPE","error",f"duplicate type {module}.{td.name}")); continue
            seen_types.add(td.name)
            can=f"{module}.{td.name}"
            report.type_defs[can]={"canonical":can,"module":module,"name":td.name,"kind":"sum","exported":td.exported,"generic_params":list(td.generic_params),"variants":[]}
        for rd in mod.records:
            if rd.name in {"FileError","File"}:
                report.diagnostics.append(ProgramDiagnostic("RESERVED_TYPE_NAME","error",f"{rd.name} is reserved by the prelude")); continue
            if rd.name in seen_types:
                report.diagnostics.append(ProgramDiagnostic("DUPLICATE_TYPE","error",f"duplicate type {module}.{rd.name}")); continue
            seen_types.add(rd.name)
            can=f"{module}.{rd.name}"
            report.type_defs[can]={"canonical":can,"module":module,"name":rd.name,"kind":"record","exported":rd.exported,"generic_params":[],"fields":[]}
    for module, mod in sorted(report.modules.items()):
        for td in mod.types:
            can=f"{module}.{td.name}"
            row=report.type_defs.get(can)
            if row is None: continue
            if td.generic_params:
                report.unsupported.append({"kind":"generic_data_type","type":can,"params":list(td.generic_params),"reason":"GPC-04 R1 proves constrained generic functions only; user-defined generic data families remain deferred; Option<T> remains the predeclared sum family"})
            seen_variants=set(); variants=[]
            for tag,v in enumerate(td.variants):
                if v.name in seen_variants:
                    report.diagnostics.append(ProgramDiagnostic("DUPLICATE_VARIANT","error",f"duplicate variant {can}.{v.name}")); continue
                seen_variants.add(v.name)
                payload=_normalize_type(v.payload_type,module,report.type_defs) if v.payload_type else None
                variants.append({"name":v.name,"payload_type":payload,"tag":tag})
                if payload not in {None,"Int","Bool"}:
                    report.unsupported.append({"kind":"adt_payload_type","type":can,"variant":v.name,"payload_type":payload,"reason":"GPC-03 executable proof supports zero/one Int|Bool payload per variant"})
            if not variants:
                report.diagnostics.append(ProgramDiagnostic("EMPTY_ALGEBRAIC_TYPE","error",f"type {can} has no variants"))
            row["variants"]=variants
        for rd in mod.records:
            can=f"{module}.{rd.name}"; row=report.type_defs.get(can)
            if row is None: continue
            fields=[]; seen_fields=set()
            for index,f in enumerate(rd.fields):
                if f.name in seen_fields:
                    report.diagnostics.append(ProgramDiagnostic("DUPLICATE_RECORD_FIELD","error",f"duplicate field {can}.{f.name}")); continue
                seen_fields.add(f.name); ft=_normalize_type(f.type_text,module,report.type_defs)
                fields.append({"name":f.name,"type":ft,"index":index})
                if ft not in {"Int","Bool"}:
                    report.unsupported.append({"kind":"record_field_type","type":can,"field":f.name,"field_type":ft,"reason":"PCR2-01 finite executable subset proves value records with Int|Bool fields"})
            if not fields:
                report.diagnostics.append(ProgramDiagnostic("EMPTY_RECORD","error",f"record {can} has no fields"))
            if len(fields) > 8:
                report.unsupported.append({"kind":"record_field_count","type":can,"count":len(fields),"reason":"PCR2-01 finite proof bounds records to at most 8 fields"})
            row["fields"]=fields

    signatures: dict[str, dict[str, Any]] = {}
    ast_functions: dict[str, FunctionAst] = {}
    for module, mod in sorted(report.modules.items()):
        seen: set[str] = set()
        for fn in mod.functions:
            if fn.name in seen:
                report.diagnostics.append(ProgramDiagnostic("DUPLICATE_FUNCTION", "error", f"duplicate function {module}.{fn.name}")); continue
            seen.add(fn.name)
            can = _canonical(module, fn.name)
            signatures[can] = _signature(module, fn, report.type_defs)
            ast_functions[can] = fn

    # GPC-07 finite FFI declaration contract: C ABI, exact Int/int64_t scalars,
    # read-only by-value parameters, concrete non-throwing declarations.
    seen_foreign_symbols: dict[str, str] = {}
    for can, sig in sorted(signatures.items()):
        if sig.get("extern_abi") is None:
            continue
        sym=str(sig.get("extern_symbol") or "")
        if sig.get("extern_abi") != "c":
            report.unsupported.append({"kind":"extern_abi","function":can,"abi":sig.get("extern_abi"),"reason":"GPC-07 R1 proves only C ABI"})
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", sym):
            report.diagnostics.append(ProgramDiagnostic("INVALID_EXTERN_SYMBOL","error",f"invalid C symbol {sym!r}",{"function":can,"symbol":sym}))
        prior=seen_foreign_symbols.get(sym)
        if prior is not None and signatures[prior]["params"] != sig["params"]:
            report.diagnostics.append(ProgramDiagnostic("EXTERN_SYMBOL_SIGNATURE_CONFLICT","error",f"C symbol {sym} declared with conflicting signatures",{"first":prior,"second":can}))
        else:
            seen_foreign_symbols[sym]=can
        if sig.get("generic_params"):
            report.unsupported.append({"kind":"generic_extern","function":can,"reason":"GPC-07 R1 extern declarations are concrete"})
        if sig.get("effects") or sig.get("capabilities") or sig.get("domain") != "cpu":
            report.unsupported.append({"kind":"extern_decl_runtime_contract","function":can,"reason":"extern c declaration itself is a pure signature; unsafe authority is required at the caller"})
        if any(p["mode"] != "read" for p in sig["params"]):
            report.unsupported.append({"kind":"ffi_ownership_mode","function":can,"reason":"GPC-07 R1 crosses FFI by-value read-only Int scalars only"})
        for t in [sig["return_type"]] + [p["type"] for p in sig["params"]]:
            if t != "Int":
                report.unsupported.append({"kind":"ffi_abi_type","function":can,"type":t,"reason":"GPC-07 R1 proves exact-width Int/int64_t scalar ABI only"})
    for module, mod in sorted(report.modules.items()):
        for imp in mod.imports:
            if imp not in report.modules:
                report.diagnostics.append(ProgramDiagnostic("UNRESOLVED_IMPORT", "error", f"module {module} imports missing {imp}", {"module": module, "import": imp}))
    if entry not in signatures:
        report.diagnostics.append(ProgramDiagnostic("ENTRY_NOT_FOUND", "error", f"entry function {entry} not found"))
    if any(d.severity == "error" for d in report.diagnostics):
        return report

    # Validate generic templates once, then lower only concrete functions and
    # on-demand monomorphized specializations. Generic templates never become runtime functions.
    source_ast_functions=dict(ast_functions)
    for can,fn in sorted(source_ast_functions.items()):
        if fn.extern_abi is None and fn.generic_params:
            _validate_generic_template(fn,can,report.diagnostics,report.unsupported)
    if entry in signatures and signatures[entry].get("generic_params"):
        report.unsupported.append({"kind":"generic_entry","function":entry,"reason":"GPC-04 R1 requires a concrete process entry ABI"})
    if entry in signatures and _throw_effects(signatures[entry].get("effects",[])):
        ets=_throw_effects(signatures[entry].get("effects",[]))
        if not (ets == ["FileError"] and "io" in signatures[entry].get("effects",[]) and "filesystem" in signatures[entry].get("capabilities",[])):
            report.unsupported.append({"kind":"throwing_entry","function":entry,"reason":"GPC-05 R1 normally requires process entry to handle typed errors; PCR2-04C additionally permits FileError for direct filesystem entry proof"})
    if entry in signatures and "async" in signatures[entry].get("effects",[]):
        report.unsupported.append({"kind":"async_entry","function":entry,"reason":"GPC-06 R1 keeps the process entry synchronous and uses explicit spawn inside it"})
    if entry in signatures and signatures[entry].get("extern_abi") is not None:
        report.unsupported.append({"kind":"extern_entry","function":entry,"reason":"GPC-07 R1 requires an own-language process entry; extern declarations are callees only"})

    queue=[can for can in sorted(source_ast_functions) if not signatures[can].get("generic_params") and signatures[can].get("extern_abi") is None]
    queued=set(queue)

    def specialize(callee: str, mapping: dict[str,str]):
        base_sig=signatures[callee]; base_fn=source_ast_functions[callee]
        spec_can,local_name=_generic_specialization_name(callee,base_sig["generic_params"],mapping)
        while spec_can in signatures and (signatures[spec_can].get("generic_origin") != callee or signatures[spec_can].get("type_args") != mapping):
            spec_can += "$"
            local_name += "$"
        if spec_can not in signatures:
            spec_fn=_specialize_function_ast(base_fn,mapping,local_name)
            spec_sig=_signature(base_sig["module"],spec_fn,report.type_defs)
            spec_sig["generic_origin"]=callee; spec_sig["type_args"]=dict(mapping)
            signatures[spec_can]=spec_sig; ast_functions[spec_can]=spec_fn
            report.generic_specializations[spec_can]={
                "origin":callee,
                "type_args":dict(mapping),
                "constraints":dict(base_sig.get("generic_constraints",{})),
                "strategy":"monomorphized",
                "runtime_dispatch":False,
            }
            if spec_can not in queued:
                queue.append(spec_can); queued.add(spec_can)
        return spec_can,signatures[spec_can]

    graph: dict[str, list[str]] = {}
    qpos=0
    while qpos < len(queue):
        can=queue[qpos]; qpos+=1
        fn=ast_functions[can]; sig=signatures[can]; module=sig["module"]; imports=set(report.modules[module].imports)
        throw_types=_throw_effects(sig.get("effects",[])); other_effects=[e for e in sig.get("effects",[]) if not e.startswith("throw:")]
        is_async="async" in other_effects
        unsupported_effects=[e for e in other_effects if e not in {"async","io"}]
        if len(throw_types)>1:
            report.unsupported.append({"kind":"multiple_typed_errors","function":can,"effects":sig["effects"],"reason":"GPC-05 R1 permits exactly one typed throw effect"})
        unsupported_caps=[c for c in sig["capabilities"] if c not in {"unsafe","filesystem"}]
        if unsupported_effects or unsupported_caps or sig["domain"] != "cpu":
            report.unsupported.append({"kind":"runtime_function_boundary","function":can,"effects":sig["effects"],"capabilities":unsupported_caps,"domain":sig["domain"],"reason":"GPC-07/PCR2-04C permit unsafe FFI or explicit filesystem+io authority; other runtime effects/capabilities remain deferred"})
        if is_async:
            if sig.get("generic_params"):
                report.unsupported.append({"kind":"generic_async_function","function":can,"reason":"generic async functions are deferred beyond GPC-06 R1"})
            if sig["return_type"] not in {"Int","Bool"}:
                report.unsupported.append({"kind":"async_return_type","function":can,"type":sig["return_type"],"reason":"GPC-06 R1 proves Int|Bool task results"})
            if any(p["mode"]!="read" for p in sig["params"]):
                report.unsupported.append({"kind":"async_ownership_mode","function":can,"reason":"task isolation R1 copies read-only primitive arguments"})
            for p in sig["params"]:
                if p["type"] not in {"Int","Bool"}:
                    report.unsupported.append({"kind":"async_argument_type","function":can,"type":p["type"],"reason":"GPC-06 R1 copies only primitive task arguments"})
        throw_type=throw_types[0] if len(throw_types)==1 else None
        runtime_ret=_runtime_return_type(sig)
        if throw_type is not None:
            if sig["generic_params"]:
                report.unsupported.append({"kind":"generic_typed_error","function":can,"reason":"generic throwing functions are deferred beyond GPC-05 R1"})
            if sig["return_type"] not in {"Int","Bool"}:
                report.unsupported.append({"kind":"throwing_return_type","function":can,"type":sig["return_type"],"reason":"GPC-05 executable proof covers Int|Bool successful values"})
            if not _is_runtime_type(throw_type,report.type_defs) or throw_type in SUPPORTED_TYPES or _option_inner(throw_type) is not None:
                report.unsupported.append({"kind":"typed_error_type","function":can,"type":throw_type,"reason":"GPC-05/PCR2-04C require a closed ADT error type"})
        for t in [runtime_ret] + [p["type"] for p in sig["params"]]:
            if not _is_runtime_type(t,report.type_defs):
                report.unsupported.append({"kind":"runtime_type","function":can,"type":t})
            if (_vec_inner(t) is not None or _slice_inner(t) is not None or _mut_slice_inner(t) is not None) and not (t == "Vec<Int>" and _bounded_vec_call(sig)):
                report.unsupported.append({"kind":"collection_signature_boundary","function":can,"type":t,"reason":"only bounded internal read/mut/take Vec<Int> parameters and owned Vec<Int> returns are supported; other collection signatures remain deferred"})
            if t == "File":
                report.unsupported.append({"kind":"file_signature_boundary","function":can,"type":t,"reason":"PCR2-04C keeps File local to one lexical function scope; interprocedural resource transfer is deferred"})
        env: dict[str, dict[str, Any]]={}
        for p_ast,p_sig in zip(fn.params,sig["params"]):
            if p_ast.name in env:
                report.diagnostics.append(ProgramDiagnostic("DUPLICATE_PARAMETER","error",f"duplicate parameter {can}.{p_ast.name}"))
            env[p_ast.name]={"type":p_sig["type"],"mutable":p_ast.mode=="mut",
                             "vec_owned":p_sig["type"]=="Vec<Int>" and p_ast.mode=="take"}
        for issue in _nested_task_ops(fn.body):
            report.unsupported.append({**issue,"function":can})
        calls:set[str]=set()
        body=_lower_seq(fn.body,env,sig["return_type"],module,imports,signatures,report.type_defs,report.diagnostics,report.unsupported,calls,specializer=specialize,throw_type=throw_type,runtime_ret=runtime_ret)
        def _contains_file_ops(rows):
            for row in rows:
                if not isinstance(row,dict): continue
                stack=[row]
                while stack:
                    x=stack.pop()
                    if not isinstance(x,dict): continue
                    if x.get("op") in {"file_open_read","file_open_write","file_read_all","file_write_all"}: return True
                    for v in x.values():
                        if isinstance(v,dict): stack.append(v)
                        elif isinstance(v,list): stack.extend(y for y in v if isinstance(y,dict))
            return False
        uses_file=_contains_file_ops(body)
        if uses_file:
            if "filesystem" not in sig.get("capabilities",[]): report.diagnostics.append(ProgramDiagnostic("MISSING_FILESYSTEM_CAPABILITY","error",f"function {can} performs File I/O without requires filesystem"))
            if "io" not in sig.get("effects",[]): report.diagnostics.append(ProgramDiagnostic("MISSING_IO_EFFECT","error",f"function {can} performs File I/O without with io"))
            if "throw:FileError" not in sig.get("effects",[]): report.diagnostics.append(ProgramDiagnostic("MISSING_FILE_ERROR_EFFECT","error",f"function {can} performs File I/O without throw FileError authority"))
        extern_calls=sorted(c for c in calls if signatures.get(c,{}).get("extern_abi") is not None)
        if extern_calls and "unsafe" not in sig.get("capabilities",[]):
            report.diagnostics.append(ProgramDiagnostic("FFI_REQUIRES_UNSAFE","error",f"function {can} calls extern C without requires unsafe",{"function":can,"extern_calls":extern_calls}))
        if "unsafe" in sig.get("capabilities",[]) and not extern_calls:
            report.diagnostics.append(ProgramDiagnostic("UNUSED_UNSAFE_CAPABILITY","warning",f"function {can} declares unsafe but has no direct extern C call",{"function":can}))
        pending=[name for name,meta in env.items() if meta.get("task_state")=="pending"]
        if pending:
            report.diagnostics.append(ProgramDiagnostic("UNRESOLVED_TASKS_AT_SCOPE_EXIT","error",f"function {can} leaves tasks unresolved: {', '.join(sorted(pending))}",{"function":can,"tasks":sorted(pending)}))
        sem={
            "name":can,
            "params":[{"name":p["name"],"type":p["type"],"mode":p["mode"],"ownership":p["mode"]} for p in sig["params"]],
            "return_type":runtime_ret,"source_return_type":sig["return_type"],"effects":list(sig["effects"]),"capabilities":list(fn.capabilities),"domain":fn.domain,
            "exported":fn.exported,"module":module,"body":body,
        }
        if "generic_origin" in sig:
            sem["generic_origin"]=sig["generic_origin"]; sem["type_args"]=dict(sig.get("type_args",{}))
        report.semantic_functions[can]=sem; graph[can]=sorted(calls)
    report.call_graph = graph
    cycle = _detect_cycle(graph)
    if cycle:
        report.unsupported.append({"kind": "recursive_call_cycle", "cycle": cycle, "reason": "R1 linked proof is acyclic; recursion requires termination/stack policy"})
    # The command-line executable ABI remains primitive in GPC-03; ADTs may flow internally.
    if entry in signatures:
        es=signatures[entry]
        for t in [es["return_type"]]+[p["type"] for p in es["params"]]:
            if t not in SUPPORTED_TYPES:
                report.unsupported.append({"kind":"entry_abi_type","type":t,"reason":"GPC-03 proof keeps process arguments/results primitive while ADTs are internal values"})
    if report.unsupported or any(d.severity == "error" for d in report.diagnostics):
        return report

    for can, sem in sorted(report.semantic_functions.items()):
        low = lower_typed_semantic_function(sem)
        if not low.accepted or low.function is None:
            report.diagnostics.append(ProgramDiagnostic("CFG_LOWERING_REJECTED", "error", f"{can} failed CFG lowering", {"unsupported": low.unsupported, "diagnostics": [asdict(x) for x in low.diagnostics]})); continue
        v = verify_cfg_ssa(low.function, include_maps=False)
        if not v["accepted"]:
            report.diagnostics.append(ProgramDiagnostic("CFG_VERIFY_REJECTED", "error", f"{can} failed CFG verification", {"diagnostics": v["diagnostics"]})); continue
        report.cfg_functions[can] = low.function
    if any(d.severity == "error" for d in report.diagnostics):
        return report
    report.ffi_manifest={
        "contract":GPC07_CONTRACT,
        "abi":"c",
        "scalar_layout":{"Int":{"c_type":"int64_t","bits":64,"signed":True,"passing":"by_value","alignment":"target _Alignof(int64_t)"}},
        "extern_functions":{
            can:{
                "symbol":sig.get("extern_symbol"),
                "abi":sig.get("extern_abi"),
                "params":[{"name":p["name"],"type":p["type"],"mode":p["mode"]} for p in sig["params"]],
                "return_type":sig["return_type"],
                "requires_capability":"unsafe",
            }
            for can,sig in sorted(signatures.items()) if sig.get("extern_abi") is not None
        },
    }
    report.cleanup_manifest=_build_cleanup_manifest(ast_functions,report.semantic_functions)
    if not report.cleanup_manifest.get("equivalent"):
        report.diagnostics.append(ProgramDiagnostic("CLEANUP_PLAN_MISMATCH","error","AST and semantic cleanup schedules differ",report.cleanup_manifest))
        return report
    try:
        report.artifact = _build_artifact(entry, signatures, report.cfg_functions, report.type_defs, report.generic_specializations, report.cleanup_manifest)
    except Exception as exc:
        report.diagnostics.append(ProgramDiagnostic("PROGRAM_BACKEND_REJECTED", "error", str(exc)))
    return report


_EVAL_IO_STATE: ContextVar[dict[str, Any] | None] = ContextVar("program_io_state", default=None)

def _for_iter_start(v: Any) -> dict[str, Any]:
    if not isinstance(v,dict) or not v.get("__vec__"):
        raise RuntimeError("for requires Vec")
    return {"__iter__":True,"owner":v,"pos":0,"state":"ACTIVE"}


def _for_iter_next(it: dict[str, Any]) -> dict[str, Any]:
    if it.get("state")=="EXHAUSTED":
        return {"type":"Option<Int>","variant":"none","tag":0,"payload":None}
    if it.get("state")!="ACTIVE":
        raise RuntimeError("next after iterator release")
    values=it["owner"]["data"]
    if it["pos"]>=len(values):
        it["state"]="EXHAUSTED"
        return {"type":"Option<Int>","variant":"none","tag":0,"payload":None}
    value=values[it["pos"]]
    it["pos"]+=1
    return {"type":"Option<Int>","variant":"some","tag":1,"payload":value}


def _io_state() -> dict[str, Any]:
    state = _EVAL_IO_STATE.get()
    if state is None:
        state = {"files": {}, "finalizations": 0}
        _EVAL_IO_STATE.set(state)
    state.setdefault("files", {})
    state.setdefault("finalizations", 0)
    return state

def _file_error_value(tag: int) -> dict[str, Any]:
    names=["notFound","permissionDenied","invalidMode","ioFailure"]
    return {"type":"FileError","variant":names[tag],"tag":tag,"payload":None}

def _file_outcome(ok_type: str, value: Any = None, error_tag: int | None = None) -> dict[str, Any]:
    if error_tag is None:
        return {"type":f"Outcome<{ok_type}, FileError>","variant":"ok","tag":0,"payload":value}
    return {"type":f"Outcome<{ok_type}, FileError>","variant":"err","tag":1,"payload":_file_error_value(error_tag)}

def _virtual_file_open(path_value: dict[str, Any], mode: str) -> dict[str, Any]:
    st=_io_state(); path=path_value["data"].decode("utf-8")
    if mode=="read" and path not in st["files"]:
        return _file_outcome("File",error_tag=0)
    if mode=="write": st["files"][path]=b""
    f={"__file__":True,"path":path,"mode":mode,"live":True}
    return _file_outcome("File",f)

def _virtual_file_finalize(v: Any) -> None:
    if isinstance(v,dict) and v.get("__file__") and v.get("live"):
        v["live"]=False; _io_state()["finalizations"] += 1

def _finalize_new_file_values(child: dict[str, Any], parent_keys: set[str]) -> None:
    seen=set()
    for k,v in child.items():
        if k in parent_keys or id(v) in seen: continue
        if isinstance(v,dict) and v.get("__file__"):
            _virtual_file_finalize(v); seen.add(id(v))

def _ast_eval_expr(expr: ExprAst, env: dict[str, Any], current_module: str, imports: set[str], signatures: dict[str, dict[str, Any]], type_defs: dict[str, dict[str, Any]], ast_functions: dict[str, FunctionAst], evaluator) -> Any:
    if expr.kind in {"int", "bool"}: return expr.value
    if expr.kind == "string": return {"__text__":True,"data":expr.value.encode("utf-8")}
    if expr.kind == "array": return [_ast_eval_expr(a,env,current_module,imports,signatures,type_defs,ast_functions,evaluator) for a in expr.args]
    if expr.kind == "field":
        base=_ast_eval_expr(expr.args[0],env,current_module,imports,signatures,type_defs,ast_functions,evaluator); return base[expr.name]
    if expr.kind == "index":
        base=_ast_eval_expr(expr.args[0],env,current_module,imports,signatures,type_defs,ast_functions,evaluator); idx=_ast_eval_expr(expr.args[1],env,current_module,imports,signatures,type_defs,ast_functions,evaluator)
        if isinstance(base,dict) and base.get("__vec__"):
            if idx < 0 or idx >= len(base["data"]): raise IndexError("vec index out of bounds")
            return base["data"][idx]
        if isinstance(base,dict) and base.get("__slice__"):
            if base.get("released"): raise RuntimeError("slice use after release")
            if idx < 0 or idx >= base["len"]: raise IndexError("slice index out of bounds")
            return base["owner"]["data"][base["start"]+idx]
        if idx < 0 or idx >= len(base): raise IndexError("fixed array index out of bounds")
        return base[idx]
    if expr.kind == "attempt":
        return _ast_eval_expr(expr.args[0], env, current_module, imports, signatures, type_defs, ast_functions, evaluator)
    if expr.kind == "spawn":
        call_expr=expr.args[0]; dummy=[]
        callee=_resolve_call(call_expr.name or "",current_module,imports,signatures,dummy)
        if callee is None: raise RuntimeError("unresolved spawn target")
        vals=[_ast_eval_expr(a,env,current_module,imports,signatures,type_defs,ast_functions,evaluator) for a in call_expr.args]
        target=ast_functions[callee]
        return {"__task__":True,"callee":callee,"args":{p.name:v for p,v in zip(target.params,vals)},"state":"pending"}
    if expr.kind == "await":
        name=expr.args[0].name; task=env[name]
        if not isinstance(task,dict) or not task.get("__task__"): raise RuntimeError("await non-task")
        if task.get("state")!="pending": raise RuntimeError("task already resolved")
        task["state"]="awaited"
        return evaluator(task["callee"],dict(task["args"]))
    if expr.kind == "var": return env[expr.name]
    if expr.kind == "binary":
        a = _ast_eval_expr(expr.args[0], env, current_module, imports, signatures, type_defs, ast_functions, evaluator)
        b = _ast_eval_expr(expr.args[1], env, current_module, imports, signatures, type_defs, ast_functions, evaluator)
        if expr.op in {"div","rem","band","bor","bxor","shl","shr"}: return eval_checked_int64(expr.op, a, b)
        return {"add": lambda: eval_checked_int64("add", a, b), "sub": lambda: eval_checked_int64("sub", a, b), "mul": lambda: eval_checked_int64("mul", a, b), "eq": lambda: a==b, "ne": lambda: a!=b, "lt": lambda: a<b, "le": lambda: a<=b, "gt": lambda: a>b, "ge": lambda: a>=b}[expr.op]()
    if expr.kind == "call":
        raw=expr.name or ""
        if raw in {"File.openRead","File.openWrite"}:
            path=_ast_eval_expr(expr.args[0],env,current_module,imports,signatures,type_defs,ast_functions,evaluator)
            return _virtual_file_open(path,"read" if raw.endswith("openRead") else "write")
        if "." in raw:
            owner,method=raw.split(".",1)
            if owner in env and isinstance(env[owner],dict) and env[owner].get("__file__"):
                f=env[owner]
                if not f.get("live"): raise RuntimeError("file use after finalize")
                vals=[_ast_eval_expr(a,env,current_module,imports,signatures,type_defs,ast_functions,evaluator) for a in expr.args]
                if method=="writeAll":
                    if f.get("mode")!="write": return _file_outcome("Int",error_tag=2)
                    data=vals[0]["data"]; _io_state()["files"][f["path"]]=bytes(data); return _file_outcome("Int",len(data))
                if method=="readAll":
                    if f.get("mode")!="read": return _file_outcome("Bytes",error_tag=2)
                    data=_io_state()["files"].get(f["path"],b"")
                    if len(data)>TEXT_BYTES_INLINE_CAPACITY: return _file_outcome("Bytes",error_tag=3)
                    return _file_outcome("Bytes",{"__bytes__":True,"data":bytes(data)})
        if raw=="Bytes":
            vals=[_ast_eval_expr(a,env,current_module,imports,signatures,type_defs,ast_functions,evaluator) for a in expr.args]
            if any((not isinstance(v,int)) or v<0 or v>255 for v in vals): raise ValueError("byte out of range")
            return {"__bytes__":True,"data":bytes(vals)}
        if raw=="Text.fromBytes":
            b=_ast_eval_expr(expr.args[0],env,current_module,imports,signatures,type_defs,ast_functions,evaluator)
            try:
                b["data"].decode("utf-8",errors="strict")
                return {"type":"Option<Text>","variant":"some","tag":1,"payload":{"__text__":True,"data":bytes(b["data"])}}
            except UnicodeDecodeError:
                return {"type":"Option<Text>","variant":"none","tag":0,"payload":None}
        if "." in raw:
            owner,method=raw.split(".",1)
            if owner in env and isinstance(env[owner],dict) and (env[owner].get("__bytes__") or env[owner].get("__text__")):
                obj=env[owner]; vals=[_ast_eval_expr(a,env,current_module,imports,signatures,type_defs,ast_functions,evaluator) for a in expr.args]
                if method=="byteLen": return len(obj["data"])
                if obj.get("__bytes__") and method=="byteAt":
                    i=vals[0];
                    if i<0 or i>=len(obj["data"]): raise IndexError("byte index out of bounds")
                    return obj["data"][i]
                if obj.get("__text__") and method=="scalarLen": return len(obj["data"].decode("utf-8"))
                if obj.get("__text__") and method=="scalarAt":
                    chars=obj["data"].decode("utf-8"); i=vals[0]
                    if i<0 or i>=len(chars): raise IndexError("scalar index out of bounds")
                    return ord(chars[i])
                if obj.get("__text__") and method=="toBytes": return {"__bytes__":True,"data":bytes(obj["data"])}
        if raw=="Vec":
            return {"__vec__":True,"data":[_ast_eval_expr(a,env,current_module,imports,signatures,type_defs,ast_functions,evaluator) for a in expr.args]}
        if "." in raw:
            owner,method=raw.split(".",1)
            if owner in env:
                obj=env[owner]
                vals=[_ast_eval_expr(a,env,current_module,imports,signatures,type_defs,ast_functions,evaluator) for a in expr.args]
                if isinstance(obj,dict) and obj.get("__vec__"):
                    if method=="push": obj["data"].append(vals[0]); return None
                    if method=="pop": return obj["data"].pop()
                    if method=="set": obj["data"][vals[0]]=vals[1]; return None
                    if method=="len": return len(obj["data"])
                    if method in {"slice","sliceMut"}:
                        st,ln=vals;
                        if st<0 or ln<0 or st+ln>len(obj["data"]): raise IndexError("slice out of bounds")
                        return {"__slice__":True,"owner":obj,"start":st,"len":ln,"mode":"mut" if method=="sliceMut" else "read","released":False}
                if isinstance(obj,dict) and obj.get("__slice__"):
                    if obj.get("released"): raise RuntimeError("slice use after release")
                    if method=="release": obj["released"]=True; return None
                    if method=="len": return obj["len"]
                    if method=="set":
                        if obj.get("mode")!="mut": raise RuntimeError("write through read slice")
                        i,v=vals
                        if i<0 or i>=obj["len"]: raise IndexError("slice index out of bounds")
                        obj["owner"]["data"][obj["start"]+i]=v; return None
        dummy: list[ProgramDiagnostic] = []
        rctor=_record_constructor_info(expr.name or "",current_module,imports,type_defs,dummy)
        if rctor is not None and not rctor[1].get("invalid"):
            typ,row=rctor; vals=[_ast_eval_expr(a,env,current_module,imports,signatures,type_defs,ast_functions,evaluator) for a in expr.args]
            return {"__record__":typ, **{f["name"]:v for f,v in zip(row.get("fields",[]),vals)}}
        ctor=_constructor_info(expr.name or "",current_module,imports,type_defs,dummy)
        if ctor is not None and not ctor[1].get("invalid"):
            typ,v=ctor
            vals=[_ast_eval_expr(a,env,current_module,imports,signatures,type_defs,ast_functions,evaluator) for a in expr.args]
            tag = 0 if v["name"]=="none" and typ=="Option<?>" else 1 if v["name"]=="some" and typ=="Option<?>" else v.get("tag",-1)
            return {"type":typ,"variant":v["name"],"tag":tag,"payload":vals[0] if vals else None}
        callee = _resolve_call(expr.name or "", current_module, imports, signatures, dummy)
        if callee is None: raise RuntimeError(dummy[0].message if dummy else "unresolved call")
        vals = [_ast_eval_expr(a, env, current_module, imports, signatures, type_defs, ast_functions, evaluator) for a in expr.args]
        target = ast_functions[callee]; args = {p.name: v for p, v in zip(target.params, vals)}
        return evaluator(callee, args)
    raise RuntimeError(expr.kind)


def eval_ast_program(report: ProgramReport, args: dict[str, Any], io_state: dict[str, Any] | None = None) -> Any:
    token = _EVAL_IO_STATE.set(io_state if io_state is not None else {"files": {}, "finalizations": 0})
    try:
        signatures = {c: {**_signature(c.rsplit(".",1)[0], fn, report.type_defs)} for c, fn in _ast_function_map(report).items()}
        asts = _ast_function_map(report)
        def call(can: str, values: dict[str, Any]) -> Any:
            fn = asts[can]; module = can.rsplit(".",1)[0]; imports = set(report.modules[module].imports); env = dict(values)
            for p in signatures[can]["params"]:
                if p["type"] == "Int": validate_int64_argument(env[p["name"]])
            sig=signatures[can]; throw_type=_throw_type_from_sig(sig); runtime_ret=_runtime_return_type(sig)
            steps = 0
            def ex(e,local): return _ast_eval_expr(e,local,module,imports,signatures,report.type_defs,asts,call)
            def scoped(stmts: list[StmtAst], parent: dict[str, Any]) -> tuple[bool, Any]:
                child = dict(parent); r = seq(stmts, child)
                _finalize_new_file_values(child,set(parent))
                for k in list(parent):
                    if k in child: parent[k] = child[k]
                return r
            def seq(stmts: list[StmtAst], local: dict[str, Any]) -> tuple[bool, Any]:
                nonlocal steps
                for s in stmts:
                    if s.kind == "decl": local[s.name] = ex(s.expr,local)
                    elif s.kind == "expr": ex(s.expr,local)
                    elif s.kind == "assign": local[s.name] = ex(s.expr,local)
                    elif s.kind == "if":
                        r = scoped(s.then_body if ex(s.expr,local) else s.else_body, local)
                        if r[0]: return r
                    elif s.kind == "while":
                        while ex(s.expr,local):
                            steps += 1
                            if steps > 10000: raise RuntimeError("AST loop step bound exceeded")
                            r = scoped(s.loop_body, local)
                            if r[0]: return r
                    elif s.kind == "for":
                        it=_for_iter_start(ex(s.expr,local))
                        while True:
                            nxt=_for_iter_next(it)
                            if nxt["tag"]==0: break
                            steps+=1
                            if steps>10000: raise RuntimeError("AST loop step bound exceeded")
                            child=dict(local); child[s.name]=nxt["payload"]
                            r=seq(s.loop_body,child)
                            _finalize_new_file_values(child,set(local))
                            for k in list(local):
                                if k in child: local[k]=child[k]
                            if r[0]: raise RuntimeError("unexpected early for exit")
                    elif s.kind == "match":
                        value=ex(s.expr,local); chosen=None
                        for arm in s.match_arms:
                            if arm.variant == value["variant"]:
                                chosen=arm; break
                        if chosen is None: raise RuntimeError("non-exhaustive AST match")
                        child=dict(local)
                        if chosen.bind is not None: child[chosen.bind]=value.get("payload")
                        r=seq(chosen.body,child)
                        _finalize_new_file_values(child,set(local))
                        for k in list(local):
                            if k in child: local[k]=child[k]
                        if r[0]: return r
                    elif s.kind == "cancel":
                        task=local[s.name]
                        if not isinstance(task,dict) or not task.get("__task__") or task.get("state")!="pending": raise RuntimeError("invalid cancel")
                        task["state"]="cancelled"
                    elif s.kind == "throw":
                        if throw_type is None: raise RuntimeError("throw without typed effect")
                        ev=ex(s.expr,local)
                        return True, {"type":runtime_ret,"variant":"err","tag":1,"payload":ev}
                    elif s.kind == "return":
                        value=None if s.expr is None else ex(s.expr,local)
                        if throw_type is not None:
                            value={"type":runtime_ret,"variant":"ok","tag":0,"payload":value}
                        return True, value
                return False, None
            result=seq(fn.body, env)[1]
            _finalize_new_file_values(env,set(values))
            return result
        return call(report.entry, args)
    finally:
        _EVAL_IO_STATE.reset(token)


def _ast_function_map(report: ProgramReport) -> dict[str, FunctionAst]:
    return {_canonical(m, fn.name): fn for m, mod in report.modules.items() for fn in mod.functions}


def eval_semantic_program(report: ProgramReport, args: dict[str, Any], io_state: dict[str, Any] | None = None) -> Any:
    token = _EVAL_IO_STATE.set(io_state if io_state is not None else {"files": {}, "finalizations": 0})
    try:
        funcs = report.semantic_functions
        def call(can: str, values: dict[str, Any]) -> Any:
            fn = funcs[can]; env = dict(values)
            for p in fn["params"]:
                if p["type"] == "Int": validate_int64_argument(env[p["name"]])
            def expr(e: dict[str, Any]) -> Any:
                op=e["op"]
                if op=="iter_start": return _for_iter_start(expr(e["vec"]))
                if op=="iter_next": return _for_iter_next(expr(e["iter"]))
                if op=="var": return env[e["name"]]
                if op=="const": return e.get("value")
                if op=="text_const": return {"__text__":True,"data":bytes(e.get("bytes",[]))}
                if op=="bytes_new":
                    xs=[expr(x) for x in e.get("items",[])]
                    if any(x<0 or x>255 for x in xs): raise ValueError("byte out of range")
                    return {"__bytes__":True,"data":bytes(xs)}
                if op=="bytes_len" or op=="text_byte_len": return len(expr(e["base"])["data"])
                if op=="bytes_at":
                    b=expr(e["base"])["data"]; i=expr(e["index"]);
                    if i<0 or i>=len(b): raise IndexError("byte index out of bounds")
                    return b[i]
                if op=="text_scalar_len": return len(expr(e["base"])["data"].decode("utf-8"))
                if op=="text_scalar_at":
                    chars=expr(e["base"])["data"].decode("utf-8"); i=expr(e["index"]);
                    if i<0 or i>=len(chars): raise IndexError("scalar index out of bounds")
                    return ord(chars[i])
                if op=="text_to_bytes": return {"__bytes__":True,"data":bytes(expr(e["base"])["data"])}
                if op=="text_from_bytes":
                    b=expr(e["bytes"])["data"]
                    try:
                        b.decode("utf-8",errors="strict"); return {"type":"Option<Text>","variant":"some","tag":1,"payload":{"__text__":True,"data":bytes(b)}}
                    except UnicodeDecodeError: return {"type":"Option<Text>","variant":"none","tag":0,"payload":None}
                if op in {"file_open_read","file_open_write"}:
                    return _virtual_file_open(expr(e["path"]),"read" if op=="file_open_read" else "write")
                if op=="file_write_all":
                    f=expr(e["file"]); data=expr(e["bytes"])["data"]
                    if not f.get("live"): raise RuntimeError("file use after finalize")
                    if f.get("mode")!="write": return _file_outcome("Int",error_tag=2)
                    _io_state()["files"][f["path"]]=bytes(data); return _file_outcome("Int",len(data))
                if op=="file_read_all":
                    f=expr(e["file"])
                    if not f.get("live"): raise RuntimeError("file use after finalize")
                    if f.get("mode")!="read": return _file_outcome("Bytes",error_tag=2)
                    data=_io_state()["files"].get(f["path"],b"")
                    if len(data)>TEXT_BYTES_INLINE_CAPACITY: return _file_outcome("Bytes",error_tag=3)
                    return _file_outcome("Bytes",{"__bytes__":True,"data":bytes(data)})
                if op=="vec_new": return {"__vec__":True,"data":[expr(x) for x in e.get("items",[])]}
                if op=="vec_push": expr(e["vec"])["data"].append(expr(e["value"])); return None
                if op=="vec_pop": return expr(e["vec"])["data"].pop()
                if op=="vec_set":
                    v=expr(e["vec"]); i=expr(e["index"]); v["data"][i]=expr(e["value"]); return None
                if op=="slice_borrow":
                    v=expr(e["vec"]); st=expr(e["start"]); ln=expr(e["length"])
                    if st<0 or ln<0 or st+ln>len(v["data"]): raise IndexError("slice out of bounds")
                    return {"__slice__":True,"owner":v,"start":st,"len":ln,"mode":e.get("mode"),"released":False}
                if op=="slice_release": expr(e["slice"])["released"]=True; return None
                if op=="slice_set":
                    sl=expr(e["slice"]); i=expr(e["index"]);
                    if sl.get("released"): raise RuntimeError("slice use after release")
                    if i<0 or i>=sl["len"]: raise IndexError("slice index out of bounds")
                    sl["owner"]["data"][sl["start"]+i]=expr(e["value"]); return None
                if op=="collection_len":
                    b=expr(e["base"]); return b["len"] if b.get("__slice__") else len(b["data"])
                if op=="vec_index":
                    b=expr(e["base"]); i=expr(e["index"]);
                    if i<0 or i>=len(b["data"]): raise IndexError("vec index out of bounds")
                    return b["data"][i]
                if op=="slice_index":
                    b=expr(e["base"]); i=expr(e["index"]);
                    if b.get("released"): raise RuntimeError("slice use after release")
                    if i<0 or i>=b["len"]: raise IndexError("slice index out of bounds")
                    return b["owner"]["data"][b["start"]+i]
                if op=="record": return {"__record__":e.get("type"), **{name:expr(v) for name,v in zip(e.get("fields",[]),e.get("args",[]))}}
                if op=="field": return expr(e["base"])[e["field"]]
                if op=="array": return [expr(x) for x in e.get("items",[])]
                if op=="index":
                    base=expr(e["base"]); idx=expr(e["index"])
                    if idx < 0 or idx >= int(e.get("length",len(base))): raise IndexError("fixed array index out of bounds")
                    return base[idx]
                if op=="variant":
                    return {"type":e.get("type"),"variant":e.get("variant"),"tag":e.get("tag"),"payload":expr(e["payload"]) if "payload" in e else None}
                if op=="spawn":
                    target=funcs[e["callee"]]; vals=[expr(x) for x in e.get("args",[])]
                    return {"__task__":True,"callee":e["callee"],"args":{p["name"]:v for p,v in zip(target["params"],vals)},"state":"pending"}
                if op=="await":
                    task=expr(e["task"])
                    if task.get("state")!="pending": raise RuntimeError("task already resolved")
                    task["state"]="awaited"
                    return call(task["callee"],dict(task["args"]))
                if op=="call":
                    target=funcs[e["callee"]]; vals=[expr(x) for x in e.get("args",[])]; return call(e["callee"], {p["name"]:v for p,v in zip(target["params"],vals)})
                a=[expr(x) for x in e.get("args",[])]
                if op in {"div","rem","band","bor","bxor","shl","shr"}: return eval_checked_int64(op,a[0],a[1])
                return {"add":lambda:eval_checked_int64("add",a[0],a[1]),"sub":lambda:eval_checked_int64("sub",a[0],a[1]),"mul":lambda:eval_checked_int64("mul",a[0],a[1]),"eq":lambda:a[0]==a[1],"ne":lambda:a[0]!=a[1],"lt":lambda:a[0]<a[1],"le":lambda:a[0]<=a[1],"gt":lambda:a[0]>a[1],"ge":lambda:a[0]>=a[1]}[op]()
            steps=0
            def scoped(stmts, parent):
                child=dict(parent); r=seq(stmts,child)
                _finalize_new_file_values(child,set(parent))
                for k in list(parent):
                    if k in child: parent[k]=child[k]
                return r
            def seq(stmts, local):
                nonlocal steps, env
                saved=env; env=local
                try:
                    for s in stmts:
                        if s["op"] in {"let","assign","vec_reinit"}: local[s["name"]]=expr(s["value"])
                        elif s["op"]=="expr": expr(s["value"])
                        elif s["op"]=="if":
                            r=scoped(s["then"] if expr(s["cond"]) else s["else"], local)
                            if r[0]: return r
                        elif s["op"]=="while":
                            while expr(s["cond"]):
                                steps+=1
                                if steps>10000: raise RuntimeError("semantic loop step bound exceeded")
                                r=scoped(s["body"],local)
                                if r[0]: return r
                        elif s["op"]=="for":
                            it=expr(s["iter"])
                            while True:
                                nxt=_for_iter_next(it)
                                if nxt["tag"]==0: break
                                steps+=1
                                if steps>10000: raise RuntimeError("semantic loop step bound exceeded")
                                child=dict(local); child[s["item"]]=nxt["payload"]
                                r=seq(s["body"],child)
                                _finalize_new_file_values(child,set(local))
                                for k in list(local):
                                    if k in child: local[k]=child[k]
                                if r[0]: raise RuntimeError("unexpected early for exit")
                        elif s["op"]=="task_cancel":
                            task=expr(s["task"]); task["state"]="cancelled"
                        elif s["op"]=="match":
                            value=expr(s["value"]); arm=next((a for a in s["arms"] if a["variant"]==value["variant"]),None)
                            if arm is None: raise RuntimeError("non-exhaustive semantic match")
                            child=dict(local)
                            if arm.get("bind"): child[arm["bind"]]=value.get("payload")
                            r=seq(arm["body"],child)
                            _finalize_new_file_values(child,set(local))
                            for k in list(local):
                                if k in child: local[k]=child[k]
                            if r[0]: return r
                        elif s["op"]=="return": return True, expr(s["value"]) if "value" in s else None
                    return False,None
                finally:
                    env=saved
            result=seq(fn["body"],env)[1]
            _finalize_new_file_values(env,set(values))
            return result
        return call(report.entry,args)
    finally:
        _EVAL_IO_STATE.reset(token)


def eval_cfg_program(report: ProgramReport, args: dict[str, Any], io_state: dict[str, Any] | None = None) -> Any:
    token = _EVAL_IO_STATE.set(io_state if io_state is not None else {"files": {}, "finalizations": 0})
    try:
        funcs = report.cfg_functions
        def call(can: str, values: dict[str, Any]) -> Any:
            fn=funcs[can]; vals: dict[str,Any]={}
            for vid in fn.params:
                meta=fn.values[vid]; value=values[meta.source_name]
                vals[vid]=validate_int64_argument(value) if meta.type == "Int" else value
            by={b.id:b for b in fn.blocks}; cur=fn.entry; prev=None; steps=0
            while True:
                steps+=1
                if steps>100000: raise RuntimeError("program CFG step bound exceeded")
                b=by[cur]
                vals.update({ins.result: vals[ins.phi_inputs[prev]] for ins in b.instructions if ins.op == "phi"})
                for ins in b.instructions:
                    if ins.op == "phi": continue
                    elif ins.op=="const": vals[ins.result]=ins.literal
                    elif ins.op=="text_const": vals[ins.result]={"__text__":True,"data":bytes(ins.literal or [])}
                    elif ins.op=="bytes_new":
                        xs=[vals[a] for a in ins.args]
                        if any(x<0 or x>255 for x in xs): raise ValueError("byte out of range")
                        vals[ins.result]={"__bytes__":True,"data":bytes(xs)}
                    elif ins.op in {"bytes_len","text_byte_len"}: vals[ins.result]=len(vals[ins.args[0]]["data"])
                    elif ins.op=="bytes_at":
                        raw_bytes=vals[ins.args[0]]["data"]; i=vals[ins.args[1]]
                        if i<0 or i>=len(raw_bytes): raise IndexError("byte index out of bounds")
                        vals[ins.result]=raw_bytes[i]
                    elif ins.op=="text_scalar_len": vals[ins.result]=len(vals[ins.args[0]]["data"].decode("utf-8"))
                    elif ins.op=="text_scalar_at":
                        chars=vals[ins.args[0]]["data"].decode("utf-8"); i=vals[ins.args[1]]
                        if i<0 or i>=len(chars): raise IndexError("scalar index out of bounds")
                        vals[ins.result]=ord(chars[i])
                    elif ins.op=="text_to_bytes": vals[ins.result]={"__bytes__":True,"data":bytes(vals[ins.args[0]]["data"])}
                    elif ins.op=="text_from_bytes":
                        raw_bytes=vals[ins.args[0]]["data"]
                        try:
                            raw_bytes.decode("utf-8",errors="strict"); vals[ins.result]={"variant":"some","tag":1,"payload":{"__text__":True,"data":bytes(raw_bytes)}}
                        except UnicodeDecodeError: vals[ins.result]={"variant":"none","tag":0,"payload":None}
                    elif ins.op in {"bind","assign"}: vals[ins.result]=vals[ins.args[0]]
                    elif ins.op in {"div","rem","band","bor","bxor","shl","shr"}:
                        vals[ins.result]=eval_checked_int64(ins.op,vals[ins.args[0]],vals[ins.args[1]])
                    elif ins.op in {"add","sub","mul","eq","ne","lt","le","gt","ge"}:
                        a=vals[ins.args[0]]; c=vals[ins.args[1]]; vals[ins.result]={"add":lambda:eval_checked_int64("add",a,c),"sub":lambda:eval_checked_int64("sub",a,c),"mul":lambda:eval_checked_int64("mul",a,c),"eq":lambda:a==c,"ne":lambda:a!=c,"lt":lambda:a<c,"le":lambda:a<=c,"gt":lambda:a>c,"ge":lambda:a>=c}[ins.op]()
                    elif ins.op=="spawn":
                        target=funcs[str(ins.literal)]; argv=[vals[x] for x in ins.args]
                        vals[ins.result]={"__task__":True,"callee":str(ins.literal),"args":{target.values[v].source_name:a for v,a in zip(target.params,argv)},"state":"pending"}
                    elif ins.op=="await":
                        task=vals[ins.args[0]]
                        if task.get("state")!="pending": raise RuntimeError("task already resolved")
                        task["state"]="awaited"; vals[ins.result]=call(task["callee"],dict(task["args"]))
                    elif ins.op=="task_cancel":
                        task=vals[ins.args[0]]; task["state"]="cancelled"
                    elif ins.op=="call":
                        target=funcs[str(ins.literal)]; argv=[vals[x] for x in ins.args]; vals[ins.result]=call(str(ins.literal),{target.values[v].source_name:a for v,a in zip(target.params,argv)})
                    elif ins.op=="record":
                        fields=list((ins.literal or {}).get("fields",[])); vals[ins.result]={"__record__":fn.values[ins.result].type, **{f:vals[a] for f,a in zip(fields,ins.args)}}
                    elif ins.op=="field": vals[ins.result]=vals[ins.args[0]][(ins.literal or {})["field"]]
                    elif ins.op=="array": vals[ins.result]=[vals[a] for a in ins.args]
                    elif ins.op=="index":
                        base=vals[ins.args[0]]; idx=vals[ins.args[1]]; n=int((ins.literal or {}).get("length",len(base)))
                        if idx < 0 or idx >= n: raise IndexError("fixed array index out of bounds")
                        vals[ins.result]=base[idx]
                    elif ins.op=="file_open_read": vals[ins.result]=_virtual_file_open(vals[ins.args[0]],"read")
                    elif ins.op=="file_open_write": vals[ins.result]=_virtual_file_open(vals[ins.args[0]],"write")
                    elif ins.op=="file_write_all":
                        f=vals[ins.args[0]]; data=vals[ins.args[1]]["data"]
                        if not f.get("live"): raise RuntimeError("file use after finalize")
                        if f.get("mode")!="write": vals[ins.result]=_file_outcome("Int",error_tag=2)
                        else: _io_state()["files"].__setitem__(f["path"],bytes(data)); vals[ins.result]=_file_outcome("Int",len(data))
                    elif ins.op=="file_read_all":
                        f=vals[ins.args[0]]
                        if not f.get("live"): raise RuntimeError("file use after finalize")
                        if f.get("mode")!="read": vals[ins.result]=_file_outcome("Bytes",error_tag=2)
                        else:
                            data=_io_state()["files"].get(f["path"],b"")
                            vals[ins.result]=_file_outcome("Bytes",error_tag=3) if len(data)>TEXT_BYTES_INLINE_CAPACITY else _file_outcome("Bytes",{"__bytes__":True,"data":bytes(data)})
                    elif ins.op=="file_finalize": _virtual_file_finalize(vals[ins.args[0]]); vals[ins.result]=None
                    elif ins.op=="vec_new": vals[ins.result]={"__vec__":True,"data":[vals[a] for a in ins.args]}
                    elif ins.op=="vec_reinit": vals[ins.args[0]]["data"]=vals[ins.args[1]]["data"]
                    elif ins.op=="vec_push": vals[ins.args[0]]["data"].append(vals[ins.args[1]])
                    elif ins.op=="vec_pop": vals[ins.result]=vals[ins.args[0]]["data"].pop()
                    elif ins.op=="vec_set": vals[ins.args[0]]["data"][vals[ins.args[1]]]=vals[ins.args[2]]
                    elif ins.op=="slice_borrow":
                        v=vals[ins.args[0]]; st=vals[ins.args[1]]; ln=vals[ins.args[2]]
                        if st<0 or ln<0 or st+ln>len(v["data"]): raise IndexError("slice out of bounds")
                        vals[ins.result]={"__slice__":True,"owner":v,"start":st,"len":ln,"mode":(ins.literal or {}).get("mode"),"released":False}
                    elif ins.op=="slice_release": vals[ins.args[0]]["released"]=True
                    elif ins.op=="slice_set":
                        sl=vals[ins.args[0]]; i=vals[ins.args[1]]
                        if i<0 or i>=sl["len"]: raise IndexError("slice index out of bounds")
                        sl["owner"]["data"][sl["start"]+i]=vals[ins.args[2]]
                    elif ins.op=="iter_start": vals[ins.result]=_for_iter_start(vals[ins.args[0]])
                    elif ins.op=="iter_next": vals[ins.result]=_for_iter_next(vals[ins.args[0]])
                    elif ins.op=="collection_len":
                        basev=vals[ins.args[0]]; vals[ins.result]=basev["len"] if basev.get("__slice__") else len(basev["data"])
                    elif ins.op=="vec_index":
                        basev=vals[ins.args[0]]; i=vals[ins.args[1]]
                        if i<0 or i>=len(basev["data"]): raise IndexError("vec index out of bounds")
                        vals[ins.result]=basev["data"][i]
                    elif ins.op=="slice_index":
                        basev=vals[ins.args[0]]; i=vals[ins.args[1]]
                        if i<0 or i>=basev["len"]: raise IndexError("slice index out of bounds")
                        vals[ins.result]=basev["owner"]["data"][basev["start"]+i]
                    elif ins.op=="variant":
                        vals[ins.result]={"variant":ins.literal["variant"],"tag":int(ins.literal["tag"]),"payload":vals[ins.args[0]] if ins.args else None}
                    elif ins.op=="variant_is": vals[ins.result]=vals[ins.args[0]]["tag"]==int(ins.literal)
                    elif ins.op=="variant_payload": vals[ins.result]=vals[ins.args[0]].get("payload")
                    else: raise RuntimeError(ins.op)
                t=b.terminator
                if t.kind=="return": return vals[t.value] if t.value else None
                prev=cur; cur=t.target if t.kind=="jump" else (t.true if vals[t.cond] else t.false)
        return call(report.entry,args)
    finally:
        _EVAL_IO_STATE.reset(token)


def available_program_compilers(limit: int = 2) -> list[str]:
    out=[]
    for name in ("clang","cc","gcc"):
        p=shutil.which(name)
        if p and p not in out: out.append(p)
    return out[:limit]


def compile_program_artifact(artifact: ProgramArtifact, compiler: str, workdir: Path, link_inputs: list[Path] | tuple[Path, ...] | None = None, c_opt: str = "-O0") -> dict[str, Any]:
    # REV89: c_opt is "-O0" (default, unchanged evidence path) or "-O2" (opt-in --release).
    if c_opt not in {"-O0", "-O2"}: raise ValueError("c_opt must be -O0 or -O2")
    workdir.mkdir(parents=True, exist_ok=True); src=workdir/"program.c"; exe=workdir/"program.out"; src.write_text(artifact.source,encoding="utf-8")
    extra=[str(Path(x)) for x in (link_inputs or [])]
    p=subprocess.run([compiler,"-std=c11",c_opt,"-Wall","-Wextra",str(src),*extra,"-o",str(exe)],capture_output=True,text=True,timeout=30)
    return {"ok":p.returncode==0,"returncode":p.returncode,"stdout":p.stdout,"stderr":p.stderr,"exe":str(exe),"src":str(src),"link_inputs":extra}


def run_program_binary(compiled: dict[str, Any], report: ProgramReport, args: dict[str, Any]) -> dict[str, Any]:
    if not compiled.get("ok") or report.artifact is None: return {"ok":False,"error":"compile_failed"}
    ef=report.cfg_functions[report.entry]; argv=[compiled["exe"]]
    for v in ef.params:
        meta=ef.values[v]; x=args[meta.source_name]
        argv.append("1" if meta.type=="Bool" and x else "0" if meta.type=="Bool" else str(x))
    p=subprocess.run(argv,capture_output=True,text=True,timeout=10); result=None; seen=False; effects=None
    for row in p.stdout.splitlines():
        if row.startswith("EFFECTS:"): effects=[] if row=="EFFECTS:" else row[8:].split(",")
        elif row.startswith("RESULT:I:"): result=int(row[9:]);seen=True
        elif row.startswith("RESULT:B:"): result=row[9:]=="1";seen=True
        elif row=="RESULT:V": result=None;seen=True
    return {"ok":p.returncode==0 and seen and effects is not None,"result":result,"effects":effects,"stdout":p.stdout,"stderr":p.stderr}


def run_program_case(report: ProgramReport, args: dict[str, Any], compiler: str) -> dict[str, Any]:
    if not report.accepted or report.artifact is None: return {"ok":False,"error":"report_not_accepted"}
    a=eval_ast_program(report,args); s=eval_semantic_program(report,args); c=eval_cfg_program(report,args)
    with tempfile.TemporaryDirectory(prefix="own_program_") as td:
        comp=compile_program_artifact(report.artifact,compiler,Path(td)); b=run_program_binary(comp,report,args)
    ok=b.get("ok") and a==s==c==b.get("result") and b.get("effects")==[]
    return {"ok":bool(ok),"args":args,"ast":a,"semantic":s,"cfg":c,"executable":b.get("result"),"compiler":compiler,"stderr":b.get("stderr","")}


def build_own_program_executable(sources: dict[str, str], entry: str, output: Path, *, compiler: str | None = None, emit_c: Path | None = None, link_inputs: list[Path] | tuple[Path, ...] | None = None, c_opt: str = "-O0") -> dict[str, Any]:
    from .output_paths import output_error
    conflict = output_error((("output", output), ("emit_c", emit_c)),
                            (("link_inputs", p) for p in (link_inputs or ())))
    if conflict is not None:
        return conflict
    report=compile_own_program(sources,entry)
    if not report.accepted or report.artifact is None:
        return {"ok":False,"error":"program_not_in_supported_subset","report":report.to_dict()}
    choices=available_program_compilers(3); selected=compiler or (choices[0] if choices else None)
    if selected is None: return {"ok":False,"error":"no_c_compiler","report":report.to_dict()}
    links=[Path(x) for x in (link_inputs or [])]
    missing=[str(x) for x in links if not x.is_file()]
    if missing: return {"ok":False,"error":"missing_link_input","missing":missing,"report":report.to_dict()}
    output=Path(output); output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="own_program_build_") as td:
        comp=compile_program_artifact(report.artifact,selected,Path(td),links,c_opt=c_opt)
        if not comp["ok"]: return {"ok":False,"error":"c_compile_failed","compile":comp,"report":report.to_dict()}
        shutil.copy2(comp["exe"],output)
    if emit_c is not None:
        emit_c=Path(emit_c);emit_c.parent.mkdir(parents=True,exist_ok=True);emit_c.write_text(report.artifact.source,encoding="utf-8")
    return {"ok":True,"contract":PROGRAM_CONTRACT,"entry":entry,"compiler":selected,"executable":str(output),"c_source":str(emit_c) if emit_c else None,"function_count":len(report.cfg_functions),"modules":sorted(report.modules),"link_inputs":[str(x) for x in links]}
