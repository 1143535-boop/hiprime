"""PCR2-07B: non-invasive function/CFG-block-to-generated-C11 debug metadata.

Only token-confirmed function declarations and exact emitted C definitions/labels
receive source coordinates. This is not a statement-level source map or DWARF.
"""
from __future__ import annotations

from dataclasses import asdict
import hashlib
import re
from typing import Any

from .own_diagnostics import diagnose_own_sources
from .own_language import SrcSpan, lex_own, parse_own_syntax
from .own_language_program import _mangle, _function_symbols, compile_own_program

DEBUG_MAP_SCHEMA = "PRIME_C11_FUNCTION_DEBUG_MAP_R1"


def _declaration_span(source: str, name: str) -> SrcSpan | None:
    """Return exact `fn name` token range only for a unique declaration."""
    try:
        tokens = lex_own(source)
    except ValueError:
        return None
    matches: list[SrcSpan] = []
    for first, second in zip(tokens, tokens[1:]):
        if first.kind == 'IDENT' and first.text == 'fn' and second.kind == 'IDENT' and second.text == name:
            matches.append(SrcSpan(first.span.line, first.span.column, second.span.end_line, second.span.end_column))
    return matches[0] if len(matches) == 1 else None


def _unique_c_definition_line(lines: list[str], symbol: str) -> int | None:
    pattern = re.compile(r'^static\s+.+\b' + re.escape(symbol) + r'\([^;]*\)\s*\{$')
    found = [i for i, line in enumerate(lines, 1) if pattern.fullmatch(line)]
    return found[0] if len(found) == 1 else None


def _unique_c_label_line(lines: list[str], label: str) -> int | None:
    found = [i for i, line in enumerate(lines, 1) if line == f'{label}: ;']
    return found[0] if len(found) == 1 else None


def build_own_debug_map(sources: dict[str, str], entry: str) -> dict[str, Any]:
    """Build deterministic, non-executing source/function/CFG-block-to-C11 map.

    Callers may independently obtain the exact C11 text from compile_own_program
    and match its UTF-8 SHA-256 to generated_c_sha256. Invalid input returns
    the 07A diagnostic view, without creating an artifact.
    """
    report = compile_own_program(sources, entry)
    if not report.accepted or report.artifact is None:
        diagnostic = diagnose_own_sources(sources, entry)
        return {
            'schema': DEBUG_MAP_SCHEMA, 'entry': entry, 'accepted': False,
            'complete': False, 'generated_c_sha256': None, 'functions': [],
            'diagnostics': diagnostic['diagnostics'], 'unsupported': report.unsupported,
        }

    source_by_module: dict[str, str | None] = {}
    for source_name, source in sorted(sources.items()):
        module, _ = parse_own_syntax(source, source_name)
        if module is not None and module.name:
            if module.name in source_by_module:
                source_by_module[module.name] = None
            else:
                source_by_module[module.name] = source_name

    generated = report.artifact.source
    lines = generated.splitlines()
    signatures = report.artifact.signature_manifest
    mangles = _function_symbols(signatures, report.cfg_functions)
    items: list[dict[str, Any]] = []
    for canonical in report.artifact.function_order:
        signature = signatures[canonical]
        module = signature.get('module')
        source_name = source_by_module.get(module)
        source_span: SrcSpan | None = None
        if source_name is not None:
            ast_module = report.modules.get(module)
            if ast_module is not None and sum(1 for fn in ast_module.functions if fn.name == signature['name']) == 1:
                source_span = _declaration_span(sources[source_name], signature['name'])
        symbol = mangles[canonical]
        c_line = _unique_c_definition_line(lines, symbol)
        cfg = report.cfg_functions.get(canonical)
        blocks: list[dict[str, Any]] = []
        if cfg is not None:
            for block in cfg.blocks:
                label = f'L_{symbol}_{block.id}'
                blocks.append({'id': block.id, 'c_label': label, 'c_line': _unique_c_label_line(lines, label)})
        items.append({
            'canonical': canonical,
            'source': source_name if source_span is not None else None,
            'source_sha256': hashlib.sha256(sources[source_name].encode('utf-8')).hexdigest() if source_span is not None else None,
            'source_declaration_span': asdict(source_span) if source_span is not None else None,
            'c_symbol': symbol,
            'c_definition_line': c_line,
            'cfg_blocks': blocks,
        })

    complete = all(x['source_declaration_span'] is not None and x['c_definition_line'] is not None
                   and all(b['c_line'] is not None for b in x['cfg_blocks']) for x in items)
    return {
        'schema': DEBUG_MAP_SCHEMA, 'entry': entry, 'accepted': True,
        'complete': complete, 'generated_c_sha256': hashlib.sha256(generated.encode('utf-8')).hexdigest(),
        'functions': items, 'diagnostics': [], 'unsupported': [],
    }
