from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

EFFECT_SCHEMA = "EFFECT_CAPABILITY_SUBSET_R1"
ALLOWED_SIMPLE_EFFECTS = {"async", "io", "nondeterministic"}
ALLOWED_CAPABILITIES = {"unsafe", "io-device", "network", "filesystem", "gpu-access", "quantum-access"}
ALLOWED_DOMAINS = {"cpu", "gpu", "quantum"}


def _is_effect(x: str) -> bool:
    return x in ALLOWED_SIMPLE_EFFECTS or x == "throw:*" or x.startswith("throw:") and len(x) > 6


def _covers(declared: set[str], required: str) -> bool:
    if required in declared:
        return True
    if required.startswith("throw:") and "throw:*" in declared:
        return True
    return False


def _handled(handles: set[str], effect: str) -> bool:
    if effect in handles:
        return True
    if effect.startswith("throw:") and "throw:*" in handles:
        return True
    return False


@dataclass
class EffectDiagnostic:
    code: str
    severity: str
    message: str
    function: str | None = None
    call_index: int | None = None
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class EffectFunctionResult:
    name: str
    domain: str
    declared_effects: list[str]
    declared_capabilities: list[str]
    inferred_effects: list[str]


@dataclass
class EffectReport:
    source_name: str
    contract: str = EFFECT_SCHEMA
    functions: list[EffectFunctionResult] = field(default_factory=list)
    diagnostics: list[EffectDiagnostic] = field(default_factory=list)
    propagation_rounds: int = 0
    authority_effect: str = "NONE"

    @property
    def accepted(self) -> bool:
        return not any(x.severity == "error" for x in self.diagnostics)

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["accepted"] = self.accepted
        return out


@dataclass
class _Fn:
    name: str
    declared_effects: set[str]
    capabilities: set[str]
    domain: str
    ops: list[dict[str, Any]]
    calls: list[dict[str, Any]]


class EffectEngine:
    """Deterministic effect/capability checker for a deliberately finite R1 core.

    Effects propagate through calls. Capabilities are explicit authority requirements and
    do not silently propagate. Cross-domain calls require an explicit transfer boundary;
    authority crossing that boundary must be explicitly transferred as well.
    """

    def __init__(self, program: dict[str, Any], source_name: str = "<effect-program>"):
        self.program = program
        self.source_name = source_name
        self.functions: dict[str, _Fn] = {}
        self.diags: list[EffectDiagnostic] = []
        self.inferred: dict[str, set[str]] = {}

    def _diag(self, code: str, message: str, fn: str | None = None, call_index: int | None = None, **detail: Any) -> None:
        self.diags.append(EffectDiagnostic(code, "error", message, fn, call_index, detail))

    def _load(self) -> None:
        rows = self.program.get("functions", [])
        if not isinstance(rows, list):
            self._diag("BAD_PROGRAM", "functions must be a list")
            return
        for row in rows:
            if not isinstance(row, dict):
                self._diag("BAD_FUNCTION", "function entry must be an object")
                continue
            name = row.get("name")
            if not isinstance(name, str) or not name:
                self._diag("BAD_FUNCTION", "function requires non-empty name")
                continue
            if name in self.functions:
                self._diag("DUPLICATE_FUNCTION", f"duplicate function {name}", name)
                continue
            effects = {str(x) for x in row.get("effects", [])}
            caps = {str(x) for x in row.get("capabilities", [])}
            domain = str(row.get("domain", "cpu"))
            for e in sorted(effects):
                if not _is_effect(e):
                    self._diag("UNKNOWN_EFFECT", f"unknown effect {e}", name, effect=e)
            for c in sorted(caps):
                if c not in ALLOWED_CAPABILITIES:
                    self._diag("UNKNOWN_CAPABILITY", f"unknown capability {c}", name, capability=c)
            if domain not in ALLOWED_DOMAINS:
                self._diag("UNKNOWN_DOMAIN", f"unknown execution domain {domain}", name, domain=domain)
            self.functions[name] = _Fn(name, effects, caps, domain, list(row.get("ops", [])), list(row.get("calls", [])))
            self.inferred[name] = set()

    def _direct_requirements(self) -> None:
        for fn in self.functions.values():
            for oi, op in enumerate(fn.ops):
                if not isinstance(op, dict):
                    self._diag("BAD_OPERATION", "operation must be an object", fn.name, detail_index=oi)
                    continue
                if "effect" in op:
                    e = str(op.get("effect"))
                    if not _is_effect(e):
                        self._diag("UNKNOWN_EFFECT", f"unknown direct effect {e}", fn.name, effect=e)
                    else:
                        self.inferred[fn.name].add(e)
                if "capability" in op:
                    cap = str(op.get("capability"))
                    grants = {str(x) for x in op.get("grants", [])}
                    if cap not in ALLOWED_CAPABILITIES:
                        self._diag("UNKNOWN_CAPABILITY", f"unknown operation capability {cap}", fn.name, capability=cap)
                    elif cap not in fn.capabilities and cap not in grants:
                        self._diag("MISSING_CAPABILITY", f"operation requires capability {cap}", fn.name, capability=cap, operation_index=oi)

    def _call_effects(self, caller: _Fn, callee: _Fn, call: dict[str, Any], ci: int) -> set[str]:
        handles = {str(x) for x in call.get("handles", [])}
        propagated: set[str] = set()
        # The callable contract is declared effects union actual inferred effects. The
        # union preserves soundness if a callee forgot an effect declaration, while a
        # declared async/throw interface still constrains callers even when its current
        # body does not directly exercise that effect.
        required = set(callee.declared_effects) | set(self.inferred[callee.name])
        for e in sorted(required):
            if e.startswith("throw:") and _handled(handles, e):
                continue
            propagated.add(e)
        return propagated

    def _check_call_boundaries(self) -> None:
        for caller in self.functions.values():
            for ci, call in enumerate(caller.calls):
                if not isinstance(call, dict):
                    self._diag("BAD_CALL", "call must be an object", caller.name, ci)
                    continue
                cname = call.get("callee")
                if not isinstance(cname, str) or cname not in self.functions:
                    self._diag("UNKNOWN_CALLEE", f"unknown callee {cname!r}", caller.name, ci, callee=cname)
                    continue
                callee = self.functions[cname]
                markers = {str(x) for x in call.get("markers", [])}
                handles = {str(x) for x in call.get("handles", [])}
                required_effects = set(callee.declared_effects) | set(self.inferred[callee.name])
                for e in sorted(required_effects):
                    if e == "async" and "await" not in markers:
                        self._diag("MISSING_AWAIT", f"async call to {callee.name} requires await", caller.name, ci, callee=callee.name)
                    elif e.startswith("throw:") and not _handled(handles, e) and "try" not in markers:
                        self._diag("MISSING_TRY", f"throwing call to {callee.name} requires try or handler", caller.name, ci, callee=callee.name, effect=e)
                grants = {str(x) for x in call.get("grants", [])}
                transfer_caps = {str(x) for x in call.get("transfer_capabilities", [])}
                cross = caller.domain != callee.domain
                transfer = call.get("transfer")
                if cross:
                    if transfer is None:
                        self._diag("MISSING_DOMAIN_TRANSFER", f"{caller.domain}->{callee.domain} call requires explicit transfer", caller.name, ci, callee=cname, target_domain=callee.domain)
                    elif str(transfer) != callee.domain:
                        self._diag("WRONG_DOMAIN_TRANSFER", f"transfer target {transfer!r} does not match callee domain {callee.domain}", caller.name, ci, callee=cname, target_domain=callee.domain)
                elif transfer is not None and str(transfer) != caller.domain:
                    self._diag("SPURIOUS_DOMAIN_TRANSFER", f"same-domain call cannot transfer to {transfer!r}", caller.name, ci, callee=cname)

                for cap in sorted(callee.capabilities):
                    source_has = cap in caller.capabilities or cap in grants
                    if not source_has:
                        self._diag("MISSING_CAPABILITY", f"call to {cname} requires capability {cap}", caller.name, ci, callee=cname, capability=cap)
                    elif cross and cap not in transfer_caps:
                        self._diag("CAPABILITY_NOT_TRANSFERRED", f"capability {cap} must be explicitly transferred to {callee.domain}", caller.name, ci, callee=cname, capability=cap, target_domain=callee.domain)

    def _propagate(self) -> int:
        # Direct requirements were seeded before this. Calls form a finite monotone set
        # problem; iterate to a fixed point, including recursive SCCs without special cases.
        rounds = 0
        limit = max(2, len(self.functions) * (len(ALLOWED_SIMPLE_EFFECTS) + 4) + 2)
        changed = True
        while changed and rounds < limit:
            rounds += 1
            changed = False
            for caller in self.functions.values():
                before = set(self.inferred[caller.name])
                for ci, call in enumerate(caller.calls):
                    cname = call.get("callee") if isinstance(call, dict) else None
                    if not isinstance(cname, str) or cname not in self.functions:
                        continue
                    self.inferred[caller.name].update(self._call_effects(caller, self.functions[cname], call, ci))
                if self.inferred[caller.name] != before:
                    changed = True
        if changed:
            self._diag("PROPAGATION_DID_NOT_CONVERGE", "effect propagation exceeded finite R1 iteration bound")
        return rounds

    def _check_declarations(self) -> None:
        for fn in self.functions.values():
            for e in sorted(self.inferred[fn.name]):
                if not _covers(fn.declared_effects, e):
                    self._diag("MISSING_EFFECT_DECL", f"function {fn.name} requires undeclared effect {e}", fn.name, effect=e)

    def run(self) -> EffectReport:
        self._load()
        self._direct_requirements()
        rounds = self._propagate()
        # Boundary checks are done after propagation so capability/domain diagnostics are
        # independent of fixed-point order and effects have reached recursive callers.
        self._check_call_boundaries()
        self._check_declarations()
        rows = []
        for fn in sorted(self.functions.values(), key=lambda x: x.name):
            rows.append(EffectFunctionResult(fn.name, fn.domain, sorted(fn.declared_effects), sorted(fn.capabilities), sorted(self.inferred[fn.name])))
        return EffectReport(self.source_name, functions=rows, diagnostics=self.diags, propagation_rounds=rounds)


def check_effect_program(program: dict[str, Any], source_name: str = "<effect-program>") -> EffectReport:
    return EffectEngine(program, source_name).run()
