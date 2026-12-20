from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Iterable


OWNERSHIP_SCHEMA = "OWNERSHIP_CORE_SUBSET_R1"


@dataclass
class OwnershipDiagnostic:
    code: str
    severity: str
    message: str
    event_index: int
    symbol: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class OwnershipSymbol:
    name: str
    mutable: bool = False
    state: str = "AVAILABLE"  # AVAILABLE | MOVED
    shared_borrows: set[str] = field(default_factory=set)
    mutable_borrow: str | None = None
    generation: int = 0


@dataclass
class BorrowBinding:
    id: str
    owner: str
    mode: str  # read | mut
    active: bool = True
    escapable: bool = False


@dataclass
class OwnershipStep:
    event_index: int
    event: dict[str, Any]
    accepted: bool
    symbol_states: dict[str, dict[str, Any]]
    new_diagnostics: list[str] = field(default_factory=list)


@dataclass
class OwnershipReport:
    schema: str = OWNERSHIP_SCHEMA
    source_name: str = "<events>"
    accepted: bool = True
    diagnostics: list[OwnershipDiagnostic] = field(default_factory=list)
    steps: list[OwnershipStep] = field(default_factory=list)
    final_symbols: dict[str, dict[str, Any]] = field(default_factory=dict)
    unsupported: list[dict[str, Any]] = field(default_factory=list)
    authority_effect: str = "NONE"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class OwnershipEngine:
    """Deterministic finite ownership machine for the R1 contract.

    R1 is intentionally sequential and lexical. It models the semantic laws we want
    to preserve in later source-language adapters without pretending to implement
    full Swift/Rust/C++ lifetime semantics.
    """

    def __init__(self, source_name: str = "<events>"):
        self.source_name = source_name
        self.symbols: dict[str, OwnershipSymbol] = {}
        self.borrows: dict[str, BorrowBinding] = {}
        self.diags: list[OwnershipDiagnostic] = []
        self.steps: list[OwnershipStep] = []

    def _snapshot(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for name, s in sorted(self.symbols.items()):
            out[name] = {
                "mutable": s.mutable,
                "state": s.state,
                "shared_borrows": sorted(s.shared_borrows),
                "mutable_borrow": s.mutable_borrow,
                "generation": s.generation,
            }
        return out

    def _diag(self, code: str, message: str, event_index: int, symbol: str | None = None, **detail: Any) -> None:
        self.diags.append(OwnershipDiagnostic(code, "error", message, event_index, symbol, detail))

    def _get(self, name: str, i: int) -> OwnershipSymbol | None:
        s = self.symbols.get(name)
        if s is None:
            self._diag("UNKNOWN_SYMBOL", f"unknown ownership symbol {name}", i, name)
        return s

    def _require_available(self, s: OwnershipSymbol, i: int, op: str) -> bool:
        if s.state != "AVAILABLE":
            self._diag("USE_AFTER_MOVE", f"{op} of moved value {s.name}", i, s.name, operation=op)
            return False
        return True

    def _begin_read(self, owner: str, borrow_id: str, i: int, escapable: bool = False) -> bool:
        s = self._get(owner, i)
        if s is None or not self._require_available(s, i, "read borrow"):
            return False
        if s.mutable_borrow is not None:
            self._diag("READ_DURING_MUT_BORROW", f"cannot read-borrow {owner} while mutable borrow {s.mutable_borrow} is active", i, owner, active_borrow=s.mutable_borrow)
            return False
        if borrow_id in self.borrows and self.borrows[borrow_id].active:
            self._diag("BORROW_ID_ACTIVE", f"borrow id {borrow_id} is already active", i, owner, borrow_id=borrow_id)
            return False
        self.borrows[borrow_id] = BorrowBinding(borrow_id, owner, "read", True, escapable)
        s.shared_borrows.add(borrow_id)
        return True

    def _begin_mut(self, owner: str, borrow_id: str, i: int, escapable: bool = False) -> bool:
        s = self._get(owner, i)
        if s is None or not self._require_available(s, i, "mutable borrow"):
            return False
        if not s.mutable:
            self._diag("MUTATE_IMMUTABLE", f"cannot mutably borrow immutable value {owner}", i, owner)
            return False
        if s.mutable_borrow is not None or s.shared_borrows:
            self._diag(
                "MUT_BORROW_CONFLICT",
                f"exclusive mutable borrow of {owner} conflicts with active borrow(s)",
                i,
                owner,
                mutable_borrow=s.mutable_borrow,
                shared_borrows=sorted(s.shared_borrows),
            )
            return False
        if borrow_id in self.borrows and self.borrows[borrow_id].active:
            self._diag("BORROW_ID_ACTIVE", f"borrow id {borrow_id} is already active", i, owner, borrow_id=borrow_id)
            return False
        self.borrows[borrow_id] = BorrowBinding(borrow_id, owner, "mut", True, escapable)
        s.mutable_borrow = borrow_id
        return True

    def _end_borrow(self, borrow_id: str, i: int) -> bool:
        b = self.borrows.get(borrow_id)
        if b is None or not b.active:
            self._diag("BORROW_NOT_ACTIVE", f"borrow {borrow_id} is not active", i, None, borrow_id=borrow_id)
            return False
        s = self.symbols.get(b.owner)
        if s is not None:
            if b.mode == "read":
                s.shared_borrows.discard(borrow_id)
            elif s.mutable_borrow == borrow_id:
                s.mutable_borrow = None
        b.active = False
        return True

    def apply(self, event: dict[str, Any], i: int) -> bool:
        op = event.get("op")
        name = event.get("name")
        if op == "declare":
            if not isinstance(name, str) or not name:
                self._diag("BAD_EVENT", "declare requires a non-empty name", i)
                return False
            if name in self.symbols:
                self._diag("DUPLICATE_SYMBOL", f"ownership symbol {name} already exists", i, name)
                return False
            self.symbols[name] = OwnershipSymbol(name=name, mutable=bool(event.get("mutable", False)))
            return True

        if op == "read":
            s = self._get(name, i)
            if s is None or not self._require_available(s, i, "read"):
                return False
            if s.mutable_borrow is not None:
                self._diag("READ_DURING_MUT_BORROW", f"cannot read {name} while mutable borrow {s.mutable_borrow} is active", i, name, active_borrow=s.mutable_borrow)
                return False
            return True

        if op == "mutate":
            s = self._get(name, i)
            if s is None or not self._require_available(s, i, "mutation"):
                return False
            via = event.get("via")
            if via is not None:
                b = self.borrows.get(str(via))
                if b is None or not b.active or b.owner != name or b.mode != "mut":
                    self._diag("INVALID_MUT_BORROW", f"mutation of {name} requires its active mutable borrow", i, name, via=via)
                    return False
                return True
            if not s.mutable:
                self._diag("MUTATE_IMMUTABLE", f"cannot mutate immutable value {name}", i, name)
                return False
            if s.mutable_borrow is not None or s.shared_borrows:
                self._diag("MUTATE_WHILE_BORROWED", f"cannot directly mutate {name} while borrowed", i, name, mutable_borrow=s.mutable_borrow, shared_borrows=sorted(s.shared_borrows))
                return False
            return True

        if op == "take":
            s = self._get(name, i)
            if s is None or not self._require_available(s, i, "take"):
                return False
            if s.mutable_borrow is not None or s.shared_borrows:
                self._diag("TAKE_WHILE_BORROWED", f"cannot take {name} while borrow(s) are active", i, name, mutable_borrow=s.mutable_borrow, shared_borrows=sorted(s.shared_borrows))
                return False
            s.state = "MOVED"
            return True

        if op == "reinit":
            s = self._get(name, i)
            if s is None:
                return False
            if not s.mutable:
                self._diag("REINIT_IMMUTABLE", f"cannot reinitialize immutable value {name}", i, name)
                return False
            if s.mutable_borrow is not None or s.shared_borrows:
                self._diag("REINIT_WHILE_BORROWED", f"cannot reinitialize {name} while borrowed", i, name)
                return False
            s.state = "AVAILABLE"
            s.generation += 1
            return True

        if op == "borrow_read":
            bid = str(event.get("borrow") or "")
            if not bid:
                self._diag("BAD_EVENT", "borrow_read requires borrow id", i, name)
                return False
            return self._begin_read(str(name), bid, i, bool(event.get("escapable", False)))

        if op == "borrow_mut":
            bid = str(event.get("borrow") or "")
            if not bid:
                self._diag("BAD_EVENT", "borrow_mut requires borrow id", i, name)
                return False
            return self._begin_mut(str(name), bid, i, bool(event.get("escapable", False)))

        if op == "end_borrow":
            bid = str(event.get("borrow") or "")
            if not bid:
                self._diag("BAD_EVENT", "end_borrow requires borrow id", i)
                return False
            return self._end_borrow(bid, i)

        if op == "escape_borrow":
            bid = str(event.get("borrow") or "")
            b = self.borrows.get(bid)
            if b is None or not b.active:
                self._diag("BORROW_NOT_ACTIVE", f"borrow {bid} is not active", i, None, borrow_id=bid)
                return False
            if not b.escapable:
                self._diag("BORROW_ESCAPES_OWNER", f"borrow {bid} of {b.owner} cannot escape its owner lifetime", i, b.owner, borrow_id=bid, mode=b.mode)
                return False
            return True

        self._diag("UNSUPPORTED_EVENT", f"unsupported ownership event {op!r}", i, str(name) if name is not None else None)
        return False

    def run(self, events: Iterable[dict[str, Any]]) -> OwnershipReport:
        for i, event in enumerate(events):
            before = len(self.diags)
            ok = self.apply(dict(event), i)
            new = [d.code for d in self.diags[before:]]
            self.steps.append(OwnershipStep(i, dict(event), ok and not new, self._snapshot(), new))
        report = OwnershipReport(source_name=self.source_name)
        report.diagnostics = list(self.diags)
        report.steps = list(self.steps)
        report.final_symbols = self._snapshot()
        report.accepted = not any(d.severity == "error" for d in self.diags)
        return report


def check_ownership_events(events: Iterable[dict[str, Any]], source_name: str = "<events>") -> OwnershipReport:
    return OwnershipEngine(source_name).run(events)
