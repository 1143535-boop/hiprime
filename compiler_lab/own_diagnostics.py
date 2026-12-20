"""PCR2-07A: additive stable JSON diagnostic view over the existing compiler.

This module does not mutate or replace the compiler's ProgramReport, public
exception text, AST, IR, CFG, code generator, or native executable paths.
"""
from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .own_language import FrontendDiagnostic, SrcSpan, lex_own, parse_own_syntax
from .own_language_program import compile_own_program

DIAGNOSTICS_SCHEMA = "PRIME_SOURCE_DIAGNOSTICS_R1"


def _import_span(source: str, imported_name: str) -> SrcSpan | None:
    """Return a span only if exactly one syntactic import names the target."""
    try:
        tokens = lex_own(source)
    except ValueError:
        return None
    candidates: list[SrcSpan] = []
    for i, token in enumerate(tokens):
        if token.kind != "IDENT" or token.text != "import":
            continue
        j = i + 1
        if j >= len(tokens) or tokens[j].kind != "IDENT":
            continue
        first = tokens[j]
        pieces = [first.text]
        last = first
        j += 1
        while j + 1 < len(tokens) and tokens[j].text == "." and tokens[j + 1].kind == "IDENT":
            last = tokens[j + 1]
            pieces.append(last.text)
            j += 2
        if ".".join(pieces) == imported_name:
            candidates.append(SrcSpan(first.span.line, first.span.column, last.span.end_line, last.span.end_column))
    return candidates[0] if len(candidates) == 1 else None


def _unique_identifier_span(source: str, identifier: str) -> SrcSpan | None:
    """Resolve an unresolved name only when it is a unique identifier token."""
    try:
        tokens = lex_own(source)
    except ValueError:
        return None
    matches = [token.span for token in tokens if token.kind == "IDENT" and token.text == identifier]
    return matches[0] if len(matches) == 1 else None


def _source_for_diagnostic(detail: dict[str, Any], by_module: dict[str, str], sources: dict[str, str]) -> str | None:
    source = detail.get("source")
    if isinstance(source, str) and source in sources:
        return source
    module = detail.get("module")
    if isinstance(module, str) and module in by_module:
        return by_module[module]
    function = detail.get("function")
    if isinstance(function, str) and "." in function:
        module = function.rsplit(".", 1)[0]
        return by_module.get(module)
    return None


def diagnose_own_sources(sources: dict[str, str], entry: str) -> dict[str, Any]:
    """Return non-executing program diagnostics, preserving existing diagnostic codes.

    Spans are zero-free 1-based line/column, end exclusive. Parser/lexer spans
    are exact; import spans require a unique matching import token. All others
    remain null unless a real source token is known, never inferred from text.
    """
    by_module: dict[str, str] = {}
    syntax: dict[tuple[str, str, str, str], list[FrontendDiagnostic]] = {}
    for source_name, source in sorted(sources.items()):
        module, diagnostics = parse_own_syntax(source, source_name)
        if module is not None and module.name and module.name not in by_module:
            by_module[module.name] = source_name
        for diagnostic in diagnostics:
            key = (source_name, diagnostic.code, diagnostic.severity, diagnostic.message)
            syntax.setdefault(key, []).append(diagnostic)

    report = compile_own_program(sources, entry)
    normalized: list[dict[str, Any]] = []
    for diagnostic in report.diagnostics:
        detail = dict(diagnostic.detail)
        source_name = _source_for_diagnostic(detail, by_module, sources)
        if source_name is None and len(sources) == 1 and diagnostic.code != "ENTRY_NOT_FOUND":
            source_name = next(iter(sources))
        span: SrcSpan | None = None
        if source_name is not None:
            key = (source_name, diagnostic.code, diagnostic.severity, diagnostic.message)
            known = syntax.get(key)
            if known:
                span = known.pop(0).span
            elif diagnostic.code == "UNRESOLVED_IMPORT":
                imported_name = detail.get("import")
                if isinstance(imported_name, str):
                    span = _import_span(sources[source_name], imported_name)
            elif diagnostic.code == "UNRESOLVED_NAME":
                identifier = detail.get("name")
                if isinstance(identifier, str):
                    span = _unique_identifier_span(sources[source_name], identifier)
        normalized.append({
            "code": diagnostic.code,
            "severity": diagnostic.severity,
            "message": diagnostic.message,
            "source": source_name,
            "span": asdict(span) if span is not None else None,
            "detail": detail,
        })
    return {
        "schema": DIAGNOSTICS_SCHEMA,
        "entry": entry,
        "accepted": report.accepted,
        "diagnostics": normalized,
        "unsupported": report.unsupported,
    }
