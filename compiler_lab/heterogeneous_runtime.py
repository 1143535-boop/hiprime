from __future__ import annotations

from dataclasses import dataclass, field, asdict
from fractions import Fraction
from typing import Any, Protocol

CONTRACT = "HETEROGENEOUS_RUNTIME_CONTRACT_R1"
DOMAINS = {"gpu", "quantum"}
DOMAIN_CAPABILITY = {"gpu": "gpu-access", "quantum": "quantum-access"}


@dataclass(frozen=True)
class Transfer:
    name: str
    mode: str  # read | take
    value: Any


@dataclass(frozen=True)
class DomainRequest:
    domain: str
    operation: str
    transfers: tuple[Transfer, ...]
    capabilities: frozenset[str]
    transfer_capabilities: frozenset[str]
    effects: frozenset[str] = frozenset()


@dataclass
class DomainResult:
    ok: bool
    value: Any = None
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    trace: list[str] = field(default_factory=list)
    ownership: dict[str, str] = field(default_factory=dict)
    effects: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class DomainAdapter(Protocol):
    domain: str
    def execute(self, request: DomainRequest) -> DomainResult: ...


class HeterogeneousRuntime:
    """Small explicit cross-domain dispatcher.

    The runtime owns only the boundary law. Adapters own device-specific execution.
    R1 intentionally has no implicit offload, no device discovery, and no hidden
    capability grant.
    """
    def __init__(self, adapters: list[DomainAdapter]):
        self.adapters = {a.domain: a for a in adapters}

    def run(self, request: DomainRequest) -> DomainResult:
        d: list[dict[str, Any]] = []
        if request.domain not in DOMAINS:
            d.append({"code": "UNKNOWN_DOMAIN", "domain": request.domain})
            return DomainResult(False, diagnostics=d)
        cap = DOMAIN_CAPABILITY[request.domain]
        if cap not in request.capabilities:
            d.append({"code": "MISSING_CAPABILITY", "capability": cap})
        if cap not in request.transfer_capabilities:
            d.append({"code": "CAPABILITY_NOT_TRANSFERRED", "capability": cap})
        bad_modes = [t.name for t in request.transfers if t.mode not in {"read", "take"}]
        if bad_modes:
            d.append({"code": "BAD_TRANSFER_MODE", "names": bad_modes})
        if request.effects - {"nondeterministic"}:
            d.append({"code": "UNSUPPORTED_DOMAIN_EFFECT", "effects": sorted(request.effects)})
        adapter = self.adapters.get(request.domain)
        if adapter is None:
            d.append({"code": "NO_ADAPTER", "domain": request.domain})
        if d:
            return DomainResult(False, diagnostics=d)
        result = adapter.execute(request)
        if result.ok:
            result.trace.insert(0, f"transfer:cpu->{request.domain}")
            result.trace.append(f"return:{request.domain}->cpu")
            for t in request.transfers:
                result.ownership[t.name] = "returned" if t.mode == "read" else "moved"
        return result


class GpuReferenceAdapter:
    domain = "gpu"
    _OPS = {"int.add", "int.mul", "int.max"}

    def execute(self, request: DomainRequest) -> DomainResult:
        if request.operation not in self._OPS:
            return DomainResult(False, diagnostics=[{"code": "GPU_UNKNOWN_OPERATION", "operation": request.operation}])
        if len(request.transfers) != 2 or any(not isinstance(t.value, int) or isinstance(t.value, bool) for t in request.transfers):
            return DomainResult(False, diagnostics=[{"code": "GPU_ABI_MISMATCH", "expected": "2 x Int"}])
        a, b = (t.value for t in request.transfers)
        if request.operation == "int.add": value = a + b
        elif request.operation == "int.mul": value = a * b
        else: value = a if a >= b else b
        return DomainResult(True, value=value, trace=[f"gpu.ref:{request.operation}"], effects=[])


# Quantum R1 is a deterministic exact reference contract, not a physical QPU.
# The finite one-qubit state set is closed under X and H.
_Q_STATES = {
    "zero": (Fraction(1), Fraction(0)),
    "one": (Fraction(0), Fraction(1)),
    "plus": (Fraction(1, 2), Fraction(1, 2)),
    "minus": (Fraction(1, 2), Fraction(1, 2)),
}
_X = {"zero": "one", "one": "zero", "plus": "plus", "minus": "minus"}
_H = {"zero": "plus", "one": "minus", "plus": "zero", "minus": "one"}


class QuantumReferenceAdapter:
    domain = "quantum"

    def __init__(self):
        self._next = 1
        self._live: dict[str, str] = {}

    def allocate(self, initial: int = 0) -> str:
        if initial not in (0, 1):
            raise ValueError("R1 qubit initial state must be 0 or 1")
        q = f"q{self._next}"; self._next += 1
        self._live[q] = "zero" if initial == 0 else "one"
        return q

    def clone(self, handle: str) -> DomainResult:
        # Linear resource law: no clone operation exists.
        return DomainResult(False, diagnostics=[{"code": "QUBIT_NOT_COPYABLE", "handle": handle}])

    def execute(self, request: DomainRequest) -> DomainResult:
        if request.operation not in {"qubit.x", "qubit.h", "qubit.probabilities", "qubit.measure"}:
            return DomainResult(False, diagnostics=[{"code": "QUANTUM_UNKNOWN_OPERATION", "operation": request.operation}])
        if len(request.transfers) != 1 or request.transfers[0].mode != "take":
            return DomainResult(False, diagnostics=[{"code": "QUANTUM_REQUIRES_TAKE", "reason": "qubit is linear"}])
        q = request.transfers[0].value
        if q not in self._live:
            return DomainResult(False, diagnostics=[{"code": "QUBIT_NOT_LIVE", "handle": q}])
        state = self._live[q]
        if request.operation == "qubit.x":
            self._live[q] = _X[state]
            return DomainResult(True, value=q, trace=["quantum.ref:X"])
        if request.operation == "qubit.h":
            self._live[q] = _H[state]
            return DomainResult(True, value=q, trace=["quantum.ref:H"])
        p0, p1 = _Q_STATES[state]
        if request.operation == "qubit.probabilities":
            # Exact rational observation; leaves the qubit live and returns the same linear handle.
            return DomainResult(True, value={"handle": q, "p0": [p0.numerator, p0.denominator], "p1": [p1.numerator, p1.denominator]}, trace=["quantum.ref:probabilities"])
        # Deterministic contract-level measurement for basis states only. Superposition
        # measurement is explicitly nondeterministic and therefore not sampled in R1.
        if state not in {"zero", "one"}:
            return DomainResult(False, diagnostics=[{"code": "NONDETERMINISTIC_MEASUREMENT_REQUIRES_RUNTIME", "handle": q}])
        bit = 0 if state == "zero" else 1
        del self._live[q]
        return DomainResult(True, value=bit, trace=["quantum.ref:measure"], effects=["nondeterministic"])

    def is_live(self, handle: str) -> bool:
        return handle in self._live
