from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .analyzer import _extract_functions
from .lexer import lex
from .profiles import get_profile
from .scope import build_scope_graph, ScopeGraph, Symbol, Reference, Resolution
from .model import Token


@dataclass(frozen=True)
class FunctionType:
    symbol_id: str
    name: str
    params: tuple[str, ...]
    result: str
    supported: bool
    source_type_text: tuple[str | None, ...] = ()


@dataclass
class TypedExpression:
    start_token: int
    end_token: int
    kind: str
    inferred_type: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class CallResolution:
    reference_id: str
    name: str
    argument_types: list[str]
    status: str  # SELECTED | NO_MATCH | AMBIGUOUS | UNRESOLVED
    selected_symbol: str | None
    candidate_symbols: list[str]
    ranked: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class TypeDiagnostic:
    code: str
    severity: str
    message: str
    token_index: int | None = None
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class TypeCheckReport:
    language: str
    source_name: str
    contract: str = "TYPE_CONSTRAINT_SUBSET_R1"
    symbol_types: dict[str, str] = field(default_factory=dict)
    expressions: list[TypedExpression] = field(default_factory=list)
    calls: list[CallResolution] = field(default_factory=list)
    diagnostics: list[TypeDiagnostic] = field(default_factory=list)
    constraints: list[dict[str, Any]] = field(default_factory=list)
    unsupported: list[dict[str, Any]] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        # "accepted" means fully decided inside this finite contract, not merely
        # "no error happened to be emitted". Unsupported semantics keep the result
        # outside the proof domain rather than silently becoming a PASS.
        return not self.unsupported and not any(d.severity == "error" for d in self.diagnostics)

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["accepted"] = self.accepted
        return out


def _plain_tokens(source: str, lang: str) -> list[Token]:
    return [t for t in lex(source, get_profile(lang)) if t.kind not in {"COMMENT", "EOF"}]


def _canonical_type(type_text: str | None, lang: str) -> tuple[str, bool]:
    if not type_text:
        return "Unknown", False
    t = " ".join(type_text.strip().replace("\n", " ").split()).rstrip(";").strip()
    # Remove a deliberately tiny set of surface qualifiers from the verified subset.
    for q in ("const ", "volatile ", "readonly "):
        if t.startswith(q):
            t = t[len(q):].strip()
    while t.endswith("&") or t.endswith("*"):
        t = t[:-1].strip()
    aliases = {
        "swift": {
            "Int": "Int", "UInt": "Int", "Int8": "Int", "Int16": "Int", "Int32": "Int", "Int64": "Int",
            "UInt8": "Int", "UInt16": "Int", "UInt32": "Int", "UInt64": "Int",
            "Double": "Float", "Float": "Float", "String": "String", "Bool": "Bool", "Void": "Void", "()": "Void",
        },
        "cpp": {
            "int": "Int", "short": "Int", "long": "Int", "long int": "Int", "long long": "Int",
            "unsigned": "Int", "unsigned int": "Int", "size_t": "Int", "float": "Float", "double": "Float",
            "long double": "Float", "bool": "Bool", "char": "Int", "std::string": "String", "string": "String", "void": "Void",
        },
        "go": {
            "int": "Int", "int8": "Int", "int16": "Int", "int32": "Int", "int64": "Int", "uint": "Int", "uint8": "Int",
            "uint16": "Int", "uint32": "Int", "uint64": "Int", "byte": "Int", "rune": "Int", "float32": "Float", "float64": "Float",
            "string": "String", "bool": "Bool",
        },
        "typescript": {"number": "Number", "string": "String", "boolean": "Bool", "void": "Void"},
    }
    if t in aliases.get(lang, {}):
        return aliases[lang][t], True
    # Parenthesized Go single return type and TS/Swift optional whitespace cases.
    tt = t.strip("() ")
    if tt in aliases.get(lang, {}):
        return aliases[lang][tt], True
    return f"Nominal<{t}>", False


def _literal_type(tok: Token, lang: str) -> str:
    if tok.kind == "STRING":
        return "String"
    if tok.kind == "NUMBER":
        low = tok.text.lower()
        is_float = any(x in low for x in (".", "e")) and not low.startswith(("0x", "0b", "0o"))
        if lang == "typescript":
            return "NumberLiteral"
        return "FloatLiteral" if is_float else "IntLiteral"
    if tok.kind == "IDENT" and tok.text in {"true", "false"}:
        return "Bool"
    return "Unknown"


def _default_literal(t: str, lang: str) -> str:
    if t == "IntLiteral":
        return "Number" if lang == "typescript" else "Int"
    if t == "FloatLiteral":
        return "Number" if lang == "typescript" else "Float"
    if t == "NumberLiteral":
        return "Number"
    return t


def _compat_score(actual: str, expected: str, lang: str) -> int | None:
    if actual == expected:
        return 0
    if actual == "IntLiteral":
        if expected == "Int": return 0
        if expected == "Float": return 1
    if actual == "FloatLiteral" and expected == "Float": return 0
    if actual == "NumberLiteral" and expected == "Number": return 0
    # Keep implicit conversions conservative. Language-specific conversion universes
    # belong in later contracts; the R1 proof fixtures do not depend on them.
    return None


def _function_types(source: str, lang: str, graph: ScopeGraph) -> dict[str, FunctionType]:
    funcs = _extract_functions(source, lang)
    by_key: dict[tuple[str, int], list[Any]] = {}
    for f in funcs:
        line = f.span.line if f.span else -1
        by_key.setdefault((f.name, line), []).append(f)
    out: dict[str, FunctionType] = {}
    used: set[int] = set()
    for sym in graph.symbols:
        if sym.kind != "function":
            continue
        line = sym.decl_span.line if sym.decl_span else -1
        candidates = by_key.get((sym.name, line), [])
        f = next((x for x in candidates if id(x) not in used), None)
        if f is None:
            f = next((x for x in funcs if x.name == sym.name and id(x) not in used), None)
        if f is None:
            continue
        used.add(id(f))
        pts = []
        ok = True
        raw = []
        for p in f.params:
            ct, supported = _canonical_type(p.type_text, lang)
            pts.append(ct); raw.append(p.type_text); ok &= supported
        rt, rs = _canonical_type(f.return_type or ("void" if lang in {"cpp", "typescript"} else "Void"), lang)
        # Go omitted return means Void. Swift omitted return means Void.
        if not f.return_type and lang in {"go", "swift"}:
            rt, rs = "Void", True
        ok &= rs
        out[sym.id] = FunctionType(sym.id, sym.name, tuple(pts), rt, ok, tuple(raw))
    return out


def _resolution_maps(graph: ScopeGraph):
    refs = {r.id: r for r in graph.references}
    by_token = {r.token_index: r for r in graph.references}
    res = {r.reference_id: r for r in graph.resolutions}
    syms = {s.id: s for s in graph.symbols}
    return refs, by_token, res, syms


def _find_matching(tokens: list[Token], start: int, left: str = "(", right: str = ")") -> int | None:
    depth = 0
    for i in range(start, len(tokens)):
        if tokens[i].text == left:
            depth += 1
        elif tokens[i].text == right:
            depth -= 1
            if depth == 0:
                return i
    return None


def _split_args(tokens: list[Token], start: int, end: int) -> list[tuple[int, int]]:
    # [start,end) excludes parentheses.
    rows = []
    cur = start
    par = br = brace = 0
    i = start
    while i < end:
        x = tokens[i].text
        if x == "(": par += 1
        elif x == ")": par = max(0, par - 1)
        elif x == "[": br += 1
        elif x == "]": br = max(0, br - 1)
        elif x == "{": brace += 1
        elif x == "}": brace = max(0, brace - 1)
        elif x == "," and par == 0 and br == 0 and brace == 0:
            if cur < i: rows.append((cur, i))
            cur = i + 1
        i += 1
    if cur < end:
        rows.append((cur, end))
    return rows


class _Engine:
    def __init__(self, source: str, lang: str, source_name: str):
        self.source = source
        self.lang = lang
        self.tokens = _plain_tokens(source, lang)
        self.graph = build_scope_graph(source, lang, source_name)
        self.report = TypeCheckReport(get_profile(lang).name, source_name)
        self.refs, self.ref_by_token, self.resolutions, self.symbols = _resolution_maps(self.graph)
        self.functions = _function_types(source, lang, self.graph)
        self.expr_cache: dict[tuple[int, int], str] = {}
        self.report.symbol_types = {}
        for sid, ft in self.functions.items():
            if not ft.supported:
                self.report.unsupported.append({"kind": "function_signature", "symbol": sid, "name": ft.name, "params": list(ft.source_type_text)})
        for sid, sym in self.symbols.items():
            if sym.kind in {"parameter", "variable"} and sym.type_text:
                ct, supported = _canonical_type(sym.type_text, lang)
                self.report.symbol_types[sid] = ct
                if not supported:
                    self.report.unsupported.append({"kind": "type", "symbol": sid, "source_type": sym.type_text})
        self.current_call_tokens: set[int] = set()

    def _diag(self, code: str, msg: str, token: int | None = None, **detail):
        self.report.diagnostics.append(TypeDiagnostic(code, "error", msg, token, detail))

    def infer_expr(self, start: int, end: int) -> str:
        while start < end and self.tokens[start].kind == "NEWLINE": start += 1
        while start < end and self.tokens[end-1].kind == "NEWLINE": end -= 1
        key = (start, end)
        if key in self.expr_cache: return self.expr_cache[key]
        if start >= end:
            return "Void"
        # Strip one full pair of parentheses.
        if self.tokens[start].text == "(":
            close = _find_matching(self.tokens, start)
            if close == end - 1:
                return self.infer_expr(start + 1, end - 1)
        tok = self.tokens[start]
        lit = _literal_type(tok, self.lang)
        if lit != "Unknown" and start + 1 == end:
            self.report.expressions.append(TypedExpression(start, end, "literal", lit, {"text": tok.text}))
            self.expr_cache[key] = lit
            return lit
        # Function call: IDENT '(' ... ')' occupying the expression range.
        if tok.kind == "IDENT" and start + 1 < end and self.tokens[start+1].text == "(":
            close = _find_matching(self.tokens, start+1)
            if close is not None and close == end - 1:
                t = self._infer_call(start, start+1, close)
                self.expr_cache[key] = t
                return t
        # Plain resolved name.
        if tok.kind == "IDENT" and start + 1 == end:
            ref = self.ref_by_token.get(start)
            if ref:
                rr = self.resolutions.get(ref.id)
                if rr and rr.status == "RESOLVED" and rr.candidates:
                    sid = rr.candidates[0]
                    t = self.report.symbol_types.get(sid, "Unknown")
                    self.report.expressions.append(TypedExpression(start, end, "name", t, {"symbol": sid, "name": tok.text}))
                    self.expr_cache[key] = t
                    return t
                if rr and rr.status == "UNRESOLVED":
                    self._diag("UNRESOLVED_NAME", f"unresolved name {tok.text}", start, name=tok.text)
                    self.expr_cache[key] = "Unknown"
                    return "Unknown"
        # Tiny binary-expression subset for same-type arithmetic and + strings.
        depth = 0
        for i in range(end-1, start, -1):
            x = self.tokens[i].text
            if x in ")]}": depth += 1
            elif x in "([{": depth = max(0, depth-1)
            elif depth == 0 and x in {"+", "-", "*", "/"}:
                a = self.infer_expr(start, i); b = self.infer_expr(i+1, end)
                da, db = _default_literal(a, self.lang), _default_literal(b, self.lang)
                result = "Unknown"
                if da == db and da in {"Int", "Float", "Number"}: result = da
                elif x == "+" and da == db == "String": result = "String"
                if result != "Unknown":
                    self.report.expressions.append(TypedExpression(start, end, "binary", result, {"op": x, "lhs": a, "rhs": b}))
                self.expr_cache[key] = result
                return result
        self.report.unsupported.append({"kind": "expression", "start_token": start, "end_token": end, "text": " ".join(t.text for t in self.tokens[start:end])[:200]})
        self.expr_cache[key] = "Unknown"
        return "Unknown"

    def _infer_call(self, name_i: int, open_i: int, close_i: int) -> str:
        name = self.tokens[name_i].text
        ref = self.ref_by_token.get(name_i)
        arg_ranges = _split_args(self.tokens, open_i + 1, close_i)
        arg_types = [self.infer_expr(a, b) for a, b in arg_ranges]
        if not ref:
            self._diag("CALL_NOT_RESOLVED", f"call target {name} has no scope reference", name_i, name=name)
            return "Unknown"
        rr = self.resolutions.get(ref.id)
        if not rr or rr.status == "UNRESOLVED":
            call = CallResolution(ref.id, name, arg_types, "UNRESOLVED", None, [])
            self.report.calls.append(call)
            self._diag("UNRESOLVED_CALL", f"unresolved call target {name}", name_i, name=name)
            return "Unknown"
        candidate_ids = [sid for sid in rr.candidates if sid in self.functions]
        ranked = []
        for sid in candidate_ids:
            ft = self.functions[sid]
            if not ft.supported:
                ranked.append({"symbol": sid, "viable": False, "reason": "unsupported_signature"})
                continue
            if len(ft.params) != len(arg_types):
                ranked.append({"symbol": sid, "viable": False, "reason": "arity", "expected": len(ft.params), "actual": len(arg_types)})
                continue
            scores=[]; viable=True
            for actual, expected in zip(arg_types, ft.params):
                score = _compat_score(actual, expected, self.lang)
                if score is None:
                    viable=False; break
                scores.append(score)
            ranked.append({"symbol": sid, "viable": viable, "score": sum(scores) if viable else None, "params": list(ft.params), "result": ft.result})
        viable = [x for x in ranked if x.get("viable")]
        if not viable:
            self.report.calls.append(CallResolution(ref.id, name, arg_types, "NO_MATCH", None, candidate_ids, ranked))
            self._diag("NO_MATCHING_OVERLOAD", f"no matching function candidate for {name}({', '.join(arg_types)})", name_i, candidates=candidate_ids)
            return "Unknown"
        best = min(x["score"] for x in viable)
        winners = [x for x in viable if x["score"] == best]
        if len(winners) != 1:
            self.report.calls.append(CallResolution(ref.id, name, arg_types, "AMBIGUOUS", None, candidate_ids, ranked))
            self._diag("AMBIGUOUS_OVERLOAD", f"ambiguous call to {name}", name_i, candidates=[x["symbol"] for x in winners])
            return "Unknown"
        win = winners[0]
        sid = win["symbol"]
        self.report.calls.append(CallResolution(ref.id, name, arg_types, "SELECTED", sid, candidate_ids, ranked))
        self.report.constraints.append({"kind": "call", "reference": ref.id, "arguments": arg_types, "selected": sid, "result": self.functions[sid].result})
        return self.functions[sid].result

    def _statement_end(self, start: int) -> int:
        par=br=brace=0
        i=start
        while i < len(self.tokens):
            x=self.tokens[i].text
            if x=="(": par+=1
            elif x==")": par=max(0,par-1)
            elif x=="[": br+=1
            elif x=="]": br=max(0,br-1)
            elif x=="{": brace+=1
            elif x=="}":
                if brace==0: return i
                brace-=1
            if par==0 and br==0 and brace==0 and (x==";" or self.tokens[i].kind=="NEWLINE"):
                return i
            i+=1
        return i

    def _check_variables(self):
        # Declaration tokens come from the verified scope layer. We only inspect simple
        # initializer syntax in the same statement.
        for sid, sym in self.symbols.items():
            if sym.kind != "variable": continue
            start = sym.decl_token
            end = self._statement_end(start)
            eq = next((i for i in range(start+1, end) if self.tokens[i].text == "="), None)
            if eq is None: continue
            actual = self.infer_expr(eq+1, end)
            expected = self.report.symbol_types.get(sid)
            if expected is None:
                inferred = _default_literal(actual, self.lang)
                if inferred != "Unknown": self.report.symbol_types[sid] = inferred
                self.report.constraints.append({"kind": "infer_variable", "symbol": sid, "from": actual, "inferred": inferred})
                continue
            score = _compat_score(actual, expected, self.lang)
            # A non-literal already has a concrete type and must match exactly in R1.
            if score is None and actual == expected: score = 0
            self.report.constraints.append({"kind": "assign", "symbol": sid, "actual": actual, "expected": expected, "satisfied": score is not None})
            if actual != "Unknown" and score is None:
                self._diag("TYPE_MISMATCH", f"cannot initialize {sym.name}: expected {expected}, got {actual}", start, symbol=sid)

    def _enclosing_function(self, scope_id: str) -> str | None:
        by_scope={s.id:s for s in self.graph.scopes}
        sid=scope_id
        while sid is not None:
            s=by_scope.get(sid)
            if not s: return None
            if s.kind=="function" and s.owner_symbol: return s.owner_symbol
            sid=s.parent
        return None

    def _check_returns(self):
        # Scope token mapping is not exported, so map a return token through the nearest
        # following reference/decl scope on the same lexical region. For R1 fixtures,
        # function body braces give us exact token spans.
        by_scope={s.id:s for s in self.graph.scopes}
        func_scopes=[s for s in self.graph.scopes if s.kind=="function" and s.owner_symbol]
        for i,t in enumerate(self.tokens):
            if t.kind!="IDENT" or t.text!="return": continue
            owner=None
            for s in func_scopes:
                if s.start and s.end:
                    # Span comparison by line/column is sufficient for source order.
                    pos=(t.span.line,t.span.column); a=(s.start.line,s.start.column); b=(s.end.line,s.end.column)
                    if a <= pos <= b:
                        owner=s.owner_symbol
                        break
            if not owner or owner not in self.functions: continue
            expected=self.functions[owner].result
            end=self._statement_end(i+1)
            actual=self.infer_expr(i+1,end) if i+1<end else "Void"
            if actual=="Unknown": continue
            score=_compat_score(actual,expected,self.lang)
            if score is None and actual==expected: score=0
            self.report.constraints.append({"kind":"return","function":owner,"actual":actual,"expected":expected,"satisfied":score is not None})
            if score is None:
                self._diag("RETURN_TYPE_MISMATCH",f"return type mismatch: expected {expected}, got {actual}",i,function=owner)

    def run(self) -> TypeCheckReport:
        self._check_variables()
        self._check_returns()
        # Ensure standalone calls not reached through initializer/return are checked once.
        seen={c.reference_id for c in self.report.calls}
        for ref in self.graph.references:
            if ref.context!="call" or ref.id in seen: continue
            i=ref.token_index
            if i+1>=len(self.tokens) or self.tokens[i+1].text!="(": continue
            close=_find_matching(self.tokens,i+1)
            if close is not None:
                self._infer_call(i,i+1,close)
        return self.report


def check_types(source: str, language: str, source_name: str = "<memory>") -> TypeCheckReport:
    lang=language.lower().replace("c++","cpp")
    if lang not in {"swift","cpp","go","typescript"}:
        raise ValueError(f"type checker R1 verified subset supports swift/cpp/go/typescript, got {language}")
    return _Engine(source,lang,source_name).run()
