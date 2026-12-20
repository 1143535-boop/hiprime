from __future__ import annotations
from dataclasses import dataclass, asdict, field
from typing import Any

@dataclass(frozen=True)
class Span:
    line: int
    column: int
    end_line: int
    end_column: int

@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    span: Span

@dataclass
class Parameter:
    name: str
    type_text: str | None = None
    mode: str = "read"   # read | mut | take | ref | ptr | unknown

@dataclass
class FunctionDecl:
    name: str
    params: list[Parameter] = field(default_factory=list)
    return_type: str | None = None
    effects: list[str] = field(default_factory=list)
    generic: bool = False
    async_: bool = False
    unsafe: bool = False
    span: Span | None = None

@dataclass
class VariableDecl:
    name: str
    mutable: bool
    type_text: str | None = None
    ownership: str = "value"
    span: Span | None = None

@dataclass
class TypeDecl:
    name: str
    kind: str
    generic: bool = False
    span: Span | None = None

@dataclass
class Diagnostic:
    code: str
    severity: str
    message: str
    span: Span | None = None

@dataclass
class ModuleIR:
    language: str
    source_name: str
    functions: list[FunctionDecl] = field(default_factory=list)
    variables: list[VariableDecl] = field(default_factory=list)
    types: list[TypeDecl] = field(default_factory=list)
    capabilities: dict[str, bool] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    diagnostics: list[Diagnostic] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
