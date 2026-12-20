from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

FRONTEND_CONTRACT = "OWN_LANGUAGE_FRONTEND_R1"


@dataclass(frozen=True)
class SrcSpan:
    line: int
    column: int
    end_line: int
    end_column: int


@dataclass(frozen=True)
class OwnToken:
    kind: str
    text: str
    span: SrcSpan


@dataclass
class FrontendDiagnostic:
    code: str
    severity: str
    message: str
    span: SrcSpan | None = None
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParamAst:
    name: str
    type_text: str
    mode: str = "read"


@dataclass
class ExprAst:
    kind: str
    value: Any = None
    name: str | None = None
    op: str | None = None
    args: list["ExprAst"] = field(default_factory=list)


@dataclass
class MatchArmAst:
    variant: str
    bind: str | None = None
    body: list["StmtAst"] = field(default_factory=list)


@dataclass
class StmtAst:
    kind: str
    name: str | None = None
    mutable: bool = False
    type_text: str | None = None
    expr: ExprAst | None = None
    then_body: list["StmtAst"] = field(default_factory=list)
    else_body: list["StmtAst"] = field(default_factory=list)
    loop_body: list["StmtAst"] = field(default_factory=list)
    match_arms: list[MatchArmAst] = field(default_factory=list)


@dataclass
class VariantAst:
    name: str
    payload_type: str | None = None


@dataclass
class FieldAst:
    name: str
    type_text: str


@dataclass
class RecordAst:
    name: str
    fields: list[FieldAst]
    exported: bool = False


@dataclass
class TypeAst:
    name: str
    variants: list[VariantAst]
    exported: bool = False
    generic_params: list[str] = field(default_factory=list)


@dataclass
class FunctionAst:
    name: str
    params: list[ParamAst]
    return_type: str
    effects: list[str]
    capabilities: list[str]
    domain: str
    body: list[StmtAst]
    exported: bool = False
    generic_params: list[str] = field(default_factory=list)
    generic_constraints: dict[str, str] = field(default_factory=dict)
    extern_abi: str | None = None
    extern_symbol: str | None = None


@dataclass
class ModuleAst:
    name: str | None
    imports: list[str]
    functions: list[FunctionAst]
    types: list[TypeAst] = field(default_factory=list)
    records: list[RecordAst] = field(default_factory=list)


@dataclass
class FrontendReport:
    source_name: str
    module: ModuleAst | None
    diagnostics: list[FrontendDiagnostic] = field(default_factory=list)
    unsupported: list[dict[str, Any]] = field(default_factory=list)
    semantic_functions: list[dict[str, Any]] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return self.module is not None and not self.unsupported and not any(d.severity == "error" for d in self.diagnostics)

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract": FRONTEND_CONTRACT,
            "source_name": self.source_name,
            "accepted": self.accepted,
            "module": asdict(self.module) if self.module else None,
            "semantic_functions": self.semantic_functions,
            "diagnostics": [asdict(x) for x in self.diagnostics],
            "unsupported": self.unsupported,
        }


_TWO = {"->", ":=", "==", "!=", "<=", ">=", "=>", "<<", ">>"}  # REV90: shifts; type parser splits ">>"
_ONE = set("(){}[]:,;.+-*/<>=%&|^")  # REV90: % & | ^ (/ was lexed already; // stays a comment)


def lex_own(source: str) -> list[OwnToken]:
    out: list[OwnToken] = []
    i = 0; line = 1; col = 1; n = len(source)
    def emit(kind: str, text: str, sl: int, sc: int, el: int, ec: int):
        out.append(OwnToken(kind, text, SrcSpan(sl, sc, el, ec)))
    while i < n:
        ch = source[i]
        if ch in " \t\r":
            i += 1; col += 1; continue
        if ch == "\n":
            emit("NEWLINE", "\n", line, col, line, col+1)
            i += 1; line += 1; col = 1; continue
        if ch == "/" and i+1 < n and source[i+1] == "/":
            while i < n and source[i] != "\n":
                i += 1; col += 1
            continue
        sl, sc = line, col
        two = source[i:i+2]
        if two in _TWO:
            emit("SYMBOL", two, sl, sc, line, col+2)
            i += 2; col += 2; continue
        if ch in _ONE:
            emit("SYMBOL", ch, sl, sc, line, col+1)
            i += 1; col += 1; continue
        if ch.isdigit():
            j = i
            while j < n and source[j].isdigit(): j += 1
            text = source[i:j]
            emit("NUMBER", text, sl, sc, line, col + (j-i))
            col += j-i; i = j; continue
        if ch.isalpha() or ch == "_":
            j = i+1
            while j < n and (source[j].isalnum() or source[j] == "_"): j += 1
            text = source[i:j]
            emit("IDENT", text, sl, sc, line, col + (j-i))
            col += j-i; i = j; continue
        if ch == '"':
            j = i+1; escaped = False
            while j < n:
                if source[j] == "\n":
                    raise LexError(f"unterminated string at {line}:{col}", SrcSpan(sl, sc, sl, sc+1))
                if not escaped and source[j] == '"': break
                if not escaped and source[j] == "\\": escaped = True
                else: escaped = False
                j += 1
            if j >= n: raise LexError(f"unterminated string at {line}:{col}", SrcSpan(sl, sc, sl, sc+1))
            text = source[i:j+1]
            emit("STRING", text, sl, sc, line, col + len(text))
            i = j+1; col += len(text); continue
        raise LexError(f"unexpected character {ch!r} at {line}:{col}", SrcSpan(sl, sc, sl, sc+1))
    out.append(OwnToken("EOF", "", SrcSpan(line,col,line,col)))
    return out


class LexError(ValueError):
    """ValueError-compatible lexical error with an exact triggering source span."""

    def __init__(self, message: str, span: SrcSpan):
        super().__init__(message)
        self.span = span


class ParseError(Exception):
    def __init__(self, message: str, token: OwnToken):
        super().__init__(message); self.message = message; self.token = token


class _Parser:
    def __init__(self, tokens: list[OwnToken]):
        self.t = tokens; self.i = 0

    def cur(self) -> OwnToken: return self.t[self.i]
    def at(self, text: str) -> bool: return self.cur().text == text
    def kind(self, kind: str) -> bool: return self.cur().kind == kind
    def take(self) -> OwnToken:
        x = self.cur(); self.i += 1; return x
    def accept(self, text: str) -> bool:
        if self.at(text): self.i += 1; return True
        return False
    def expect(self, text: str) -> OwnToken:
        if not self.at(text): raise ParseError(f"expected {text!r}, got {self.cur().text!r}", self.cur())
        return self.take()
    def ident(self) -> str:
        if not self.kind("IDENT"): raise ParseError(f"expected identifier, got {self.cur().text!r}", self.cur())
        return self.take().text
    def seps(self):
        while self.kind("NEWLINE") or self.at(";"): self.take()
    def require_sep(self):
        if self.kind("NEWLINE") or self.at(";"):
            self.seps(); return
        if self.at("}") or self.kind("EOF"): return
        raise ParseError("expected newline or ';' after statement", self.cur())

    def qualified_name(self) -> str:
        parts=[self.ident()]
        while self.accept("."): parts.append(self.ident())
        return ".".join(parts)

    def close_angle(self) -> None:
        """REV90: close a generic argument list; a lexed '>>' closes two levels (as C++11/Rust)."""
        tok = self.cur()
        if tok.text == ">>":
            self.t[self.i] = type(tok)(tok.kind, ">", tok.span)
            return
        self.expect(">")

    def type_text(self) -> str:
        # Nominal type plus recursive generic arguments. Numeric generic arguments are
        # admitted for fixed value arrays: Array<Int, 4>.
        name = self.qualified_name()
        if self.accept("<"):
            args=[]
            while True:
                if self.kind("NUMBER"):
                    args.append(self.take().text)
                else:
                    args.append(self.type_text())
                if not self.accept(","): break
            self.close_angle()
            return f"{name}<" + ", ".join(args) + ">"
        return name

    def parse_module(self) -> ModuleAst:
        self.seps(); module_name=None; imports=[]; funcs=[]; types=[]; records=[]
        if self.accept("module"):
            module_name=self.qualified_name(); self.require_sep()
        while True:
            self.seps()
            if self.accept("import"):
                imports.append(self.qualified_name()); self.require_sep(); continue
            break
        while not self.kind("EOF"):
            self.seps()
            if self.kind("EOF"): break
            exported=self.accept("export")
            if self.at("type"):
                types.append(self.type_decl(exported))
            elif self.at("record"):
                records.append(self.record_decl(exported))
            elif self.accept("extern"):
                abi=self.ident()
                funcs.append(self.function(exported, extern_abi=abi))
            else:
                funcs.append(self.function(exported))
            self.seps()
        return ModuleAst(module_name, imports, funcs, types, records)

    def record_decl(self, exported: bool) -> RecordAst:
        self.expect("record"); name=self.ident(); self.expect("{"); self.seps(); fields=[]; seen=set()
        while not self.at("}"):
            fname=self.ident(); self.expect(":"); ftype=self.type_text()
            if fname in seen: raise ParseError(f"duplicate record field {fname!r}", self.cur())
            seen.add(fname); fields.append(FieldAst(fname,ftype)); self.require_sep(); self.seps()
        self.expect("}")
        if not fields: raise ParseError("record requires at least one field", self.cur())
        return RecordAst(name,fields,exported)

    def type_decl(self, exported: bool) -> TypeAst:
        self.expect("type"); name=self.ident(); generics=[]
        if self.accept("<"):
            generics.append(self.ident())
            while self.accept(","): generics.append(self.ident())
            self.expect(">")
        self.expect("{"); self.seps(); variants=[]
        while not self.at("}"):
            vname=self.ident(); payload=None
            if self.accept("("):
                payload=self.type_text(); self.expect(")")
            variants.append(VariantAst(vname,payload))
            self.require_sep(); self.seps()
        self.expect("}")
        return TypeAst(name,variants,exported,generics)

    def function(self, exported: bool, extern_abi: str | None = None) -> FunctionAst:
        if extern_abi is not None and extern_abi != "c":
            raise ParseError(f"unsupported extern ABI {extern_abi!r}; R1 supports only 'c'", self.cur())
        self.expect("fn"); name=self.ident(); generics=[]; constraints={}
        if self.accept("<"):
            while True:
                g=self.ident(); generics.append(g)
                if self.accept(":"):
                    constraints[g]=self.ident()
                if not self.accept(","): break
            self.expect(">")
        self.expect("("); params=[]
        if not self.at(")"):
            while True:
                mode="read"
                if self.at("mut") or self.at("take"): mode=self.take().text
                pname=self.ident(); self.expect(":"); ptype=self.type_text()
                params.append(ParamAst(pname,ptype,mode))
                if not self.accept(","): break
        self.expect(")")
        ret="Void"
        if self.accept("->"): ret=self.type_text()
        effects=[]; caps=[]; domain="cpu"; seen=set()
        while self.at("with") or self.at("requires") or self.at("on"):
            clause=self.take().text
            if clause in seen: raise ParseError(f"duplicate {clause} clause", self.cur())
            seen.add(clause)
            if clause=="with":
                while True:
                    if self.accept("throw"):
                        effects.append("throw:"+self.type_text())
                    else:
                        e=self.ident()
                        if e not in {"async","io","nondeterministic"}:
                            raise ParseError(f"unknown effect {e!r}", self.t[self.i-1])
                        effects.append(e)
                    if not self.accept(","): break
            elif clause=="requires":
                caps.append(self.qualified_name())
                while self.accept(","): caps.append(self.qualified_name())
            else:
                domain=self.ident()
                if domain not in {"cpu","gpu","quantum"}:
                    raise ParseError(f"unknown execution domain {domain!r}", self.t[self.i-1])
        extern_symbol=None
        if extern_abi is not None:
            if effects or caps or domain != "cpu":
                raise ParseError("extern c declarations do not take with/requires/on clauses in GPC-07 R1", self.cur())
            self.expect("=")
            if not self.kind("STRING"):
                raise ParseError("extern c declaration requires a quoted symbol", self.cur())
            raw=self.take().text
            extern_symbol=raw[1:-1]
            self.require_sep()
            body=[]
        else:
            body=self.block()
        return FunctionAst(name,params,ret,effects,caps,domain,body,exported,generics,constraints,extern_abi,extern_symbol)

    def block(self) -> list[StmtAst]:
        self.expect("{"); self.seps(); out=[]
        while not self.at("}"):
            if self.kind("EOF"): raise ParseError("unterminated block", self.cur())
            out.append(self.statement()); self.seps()
        self.expect("}")
        return out

    def statement(self) -> StmtAst:
        if self.accept("if"):
            cond=self.expr(); then=self.block(); self.seps(); els=[]
            if self.accept("else"): els=self.block()
            return StmtAst("if",expr=cond,then_body=then,else_body=els)
        if self.accept("while"):
            cond=self.expr(); body=self.block()
            return StmtAst("while",expr=cond,loop_body=body)
        if self.accept("for"):
            item=self.ident(); self.expect("in")
            collection=self.expr(); body=self.block()
            return StmtAst("for",name=item,expr=collection,loop_body=body)
        if self.accept("match"):
            value=self.expr(); self.expect("{"); self.seps(); arms=[]
            while not self.at("}"):
                variant=self.ident(); bind=None
                if self.accept("("):
                    bind=self.ident(); self.expect(")")
                self.expect("=>"); body=self.block(); arms.append(MatchArmAst(variant,bind,body)); self.seps()
            self.expect("}")
            return StmtAst("match",expr=value,match_arms=arms)
        if self.accept("throw"):
            e=self.expr(); self.require_sep(); return StmtAst("throw",expr=e)
        if self.accept("cancel"):
            name=self.ident(); self.require_sep(); return StmtAst("cancel",name=name)
        if self.accept("return"):
            if self.kind("NEWLINE") or self.at(";") or self.at("}"):
                s=StmtAst("return",expr=None)
            else: s=StmtAst("return",expr=self.expr())
            self.require_sep(); return s
        mutable=self.accept("mut")
        if not self.kind("IDENT"):
            raise ParseError("expected statement", self.cur())
        name=self.ident()
        if self.accept(":"):
            typ=self.type_text(); self.expect("="); e=self.expr(); self.require_sep()
            return StmtAst("decl",name=name,mutable=mutable,type_text=typ,expr=e)
        if self.accept(":="):
            e=self.expr(); self.require_sep()
            return StmtAst("decl",name=name,mutable=mutable,type_text=None,expr=e)
        if mutable:
            raise ParseError("'mut' is only valid on a declaration", self.cur())
        if self.accept("="):
            e=self.expr(); self.require_sep(); return StmtAst("assign",name=name,expr=e)
        if self.accept("."):
            parts=[name,self.ident()]
            while self.accept("."):
                parts.append(self.ident())
            self.expect("("); args=[]
            if not self.at(")"):
                while True:
                    args.append(self.expr())
                    if not self.accept(","): break
            self.expect(")"); self.require_sep()
            return StmtAst("expr",expr=ExprAst("call",name=".".join(parts),args=args))
        raise ParseError("expected ':', ':=', '=', or a method call after binding name", self.cur())

    _PREC={"==":10,"!=":10,"<":10,"<=":10,">":10,">=":10,"|":13,"^":14,"&":15,"<<":18,">>":18,"+":20,"-":20,"*":30,"/":30,"%":30}  # REV90: bitwise binds tighter than comparison (Rust order)
    def expr(self, min_prec: int=0) -> ExprAst:
        if self.accept("spawn"):
            inner=self.expr(40)
            if inner.kind != "call": raise ParseError("spawn expects a function call", self.cur())
            left=ExprAst("spawn",args=[inner])
        elif self.accept("await"):
            inner=self.expr(40)
            if inner.kind != "var": raise ParseError("await expects a task binding in R1", self.cur())
            left=ExprAst("await",args=[inner])
        elif self.accept("attempt"):
            inner=self.expr(40)
            if inner.kind != "call": raise ParseError("attempt expects a function call", self.cur())
            left=ExprAst("attempt",args=[inner])
        elif self.accept("("):
            left=self.expr(); self.expect(")")
        elif self.accept("["):
            items=[]
            if not self.at("]"):
                while True:
                    items.append(self.expr())
                    if not self.accept(","): break
            self.expect("]")
            left=ExprAst("array",args=items)
        elif self.accept("-"):
            inner=self.expr(40)
            if inner.kind == "int" and inner.value == 1 << 63:
                left=ExprAst("int",value=-(1 << 63))
            else:
                left=ExprAst("binary",op="sub",args=[ExprAst("int",value=0),inner])
        elif self.kind("NUMBER"):
            left=ExprAst("int",value=int(self.take().text))
        elif self.kind("STRING"):
            raw=self.take().text; left=ExprAst("string",value=raw[1:-1])
        elif self.kind("IDENT"):
            text=self.take().text
            if text in {"true","false"}:
                left=ExprAst("bool",value=(text=="true"))
            else:
                parts=[text]
                while self.accept("."):
                    parts.append(self.ident())
                if self.accept("("):
                    args=[]
                    if not self.at(")"):
                        while True:
                            args.append(self.expr())
                            if not self.accept(","): break
                    self.expect(")")
                    left=ExprAst("call",name=".".join(parts),args=args)
                else:
                    left=ExprAst("var",name=parts[0])
                    for member in parts[1:]:
                        left=ExprAst("field",name=member,args=[left])
        else:
            raise ParseError(f"expected expression, got {self.cur().text!r}", self.cur())
        # Postfix indexing and field selection are value operations, not hidden calls.
        while True:
            if self.accept("["):
                idx=self.expr(); self.expect("]"); left=ExprAst("index",args=[left,idx]); continue
            if self.accept("."):
                member=self.ident(); left=ExprAst("field",name=member,args=[left]); continue
            break
        while True:
            op=self.cur().text; prec=self._PREC.get(op,-1)
            if prec < min_prec: break
            self.take(); right=self.expr(prec+1)
            left=ExprAst("binary",op={"+":"add","-":"sub","*":"mul","/":"div","%":"rem","&":"band","|":"bor","^":"bxor","<<":"shl",">>":"shr","==":"eq","!=":"ne","<":"lt","<=":"le",">":"gt",">=":"ge"}[op],args=[left,right])
        return left



def _expr_type(expr: ExprAst, env: dict[str, dict[str, Any]], diags: list[FrontendDiagnostic]) -> str:
    if expr.kind == "int": return "Int"
    if expr.kind == "bool": return "Bool"
    if expr.kind == "string": return "Text"
    if expr.kind == "attempt":
        return "Unknown"
    if expr.kind == "var":
        if expr.name not in env:
            diags.append(FrontendDiagnostic("UNRESOLVED_NAME","error",f"unresolved name {expr.name}",detail={"name":expr.name}))
            return "Unknown"
        return env[expr.name]["type"]
    if expr.kind == "binary":
        a=_expr_type(expr.args[0],env,diags); b=_expr_type(expr.args[1],env,diags)
        if expr.op in {"eq","ne"}:
            if a != b or a == "Unknown":
                diags.append(FrontendDiagnostic("TYPE_MISMATCH","error",f"equality operands differ: {a} vs {b}"))
            return "Bool"
        if expr.op in {"lt","le","gt","ge"}:
            if a != "Int" or b != "Int":
                diags.append(FrontendDiagnostic("TYPE_MISMATCH","error",f"{expr.op} requires Int operands, got {a} and {b}"))
            return "Bool"
        if a != "Int" or b != "Int":
            diags.append(FrontendDiagnostic("TYPE_MISMATCH","error",f"{expr.op} requires Int operands, got {a} and {b}"))
            return "Unknown"
        return "Int"
    diags.append(FrontendDiagnostic("UNSUPPORTED_EXPRESSION","error",f"unsupported expression kind {expr.kind}"))
    return "Unknown"


def _expr_ir(expr: ExprAst, env: dict[str, dict[str, Any]]) -> dict[str, Any]:
    if expr.kind == "int": return {"op":"const","value":expr.value,"type":"Int"}
    if expr.kind == "bool": return {"op":"const","value":expr.value,"type":"Bool"}
    if expr.kind == "string": return {"op":"text_const","value":expr.value,"type":"Text"}
    if expr.kind == "attempt": return {"op":"attempt","call":_expr_ir(expr.args[0],env),"type":"Unknown"}
    if expr.kind == "var": return {"op":"var","name":expr.name}
    if expr.kind == "binary":
        typ="Bool" if expr.op in {"eq","ne","lt","le","gt","ge"} else "Int"
        return {"op":expr.op,"args":[_expr_ir(x,env) for x in expr.args],"type":typ}
    raise ValueError(expr.kind)


def _validate_seq(stmts: list[StmtAst], env: dict[str, dict[str, Any]], ret: str, diags: list[FrontendDiagnostic], unsupported: list[dict[str,Any]], *, nested: bool=False) -> list[dict[str,Any]]:
    out=[]
    for s in stmts:
        if s.kind == "decl":
            if s.name in env:
                diags.append(FrontendDiagnostic("DUPLICATE_BINDING","error",f"binding {s.name} already exists",detail={"name":s.name}))
                continue
            actual=_expr_type(s.expr,env,diags) if s.expr else "Unknown"
            typ=s.type_text or actual
            if typ != actual and actual != "Unknown":
                diags.append(FrontendDiagnostic("TYPE_MISMATCH","error",f"initializer for {s.name} is {actual}, declared {typ}",detail={"name":s.name,"actual":actual,"expected":typ}))
            env[s.name]={"type":typ,"mutable":s.mutable}
            out.append({"op":"let","name":s.name,"type":typ,"ownership":"owned","effects":[],"value":_expr_ir(s.expr,env)})
        elif s.kind == "assign":
            if s.name not in env:
                diags.append(FrontendDiagnostic("UNRESOLVED_NAME","error",f"assignment to unresolved {s.name}",detail={"name":s.name})); continue
            if not env[s.name]["mutable"]:
                diags.append(FrontendDiagnostic("MUTATE_IMMUTABLE","error",f"{s.name} is immutable",detail={"name":s.name})); continue
            actual=_expr_type(s.expr,env,diags); expected=env[s.name]["type"]
            if actual != expected and actual != "Unknown":
                diags.append(FrontendDiagnostic("TYPE_MISMATCH","error",f"assignment to {s.name} is {actual}, expected {expected}"))
            out.append({"op":"assign","name":s.name,"type":expected,"ownership":"owned","effects":[],"value":_expr_ir(s.expr,env)})
        elif s.kind == "if":
            ct=_expr_type(s.expr,env,diags)
            if ct != "Bool": diags.append(FrontendDiagnostic("NON_BOOL_BRANCH","error",f"if condition is {ct}, expected Bool"))
            then_ir=_validate_seq(s.then_body,dict(env),ret,diags,unsupported,nested=True)
            else_ir=_validate_seq(s.else_body,dict(env),ret,diags,unsupported,nested=True)
            out.append({"op":"if","cond":_expr_ir(s.expr,env),"then":then_ir,"else":else_ir})
        elif s.kind == "while":
            ct=_expr_type(s.expr,env,diags)
            if ct != "Bool": diags.append(FrontendDiagnostic("NON_BOOL_LOOP","error",f"while condition is {ct}, expected Bool"))
            body_ir=_validate_seq(s.loop_body,dict(env),ret,diags,unsupported,nested=True)
            out.append({"op":"while","cond":_expr_ir(s.expr,env),"body":body_ir})
        elif s.kind == "for":
            # This single-module frontend lacks the cross-module Vec ownership rules.
            # Do not silently drop a parsed loop or claim it was lowered here.
            unsupported.append({"kind":"for_requires_program_compiler","item":s.name,
                                "reason":"PCR2-05B for is lowered by compile_own_program"})
        elif s.kind == "throw":
            actual=_expr_type(s.expr,env,diags)
            out.append({"op":"throw","error_type":actual,"value":_expr_ir(s.expr,env)})
        elif s.kind == "return":
            actual="Void" if s.expr is None else _expr_type(s.expr,env,diags)
            if actual != ret and actual != "Unknown":
                diags.append(FrontendDiagnostic("RETURN_TYPE_MISMATCH","error",f"return type {actual}, expected {ret}"))
            row={"op":"return"}
            if s.expr is not None: row["value"]=_expr_ir(s.expr,env)
            out.append(row)
    return out


def lower_function(fn: FunctionAst, diagnostics: list[FrontendDiagnostic], unsupported: list[dict[str,Any]]) -> dict[str, Any]:
    if fn.extern_abi is not None:
        return {
            "name":fn.name,
            "params":[{"name":p.name,"type":p.type_text,"mode":p.mode,"ownership":p.mode} for p in fn.params],
            "return_type":fn.return_type,
            "effects":[],
            "capabilities":["unsafe"],
            "domain":"cpu",
            "exported":fn.exported,
            "extern":{"abi":fn.extern_abi,"symbol":fn.extern_symbol},
            "body":[],
        }
    env: dict[str,dict[str,Any]]={}
    for p in fn.params:
        if p.name in env:
            diagnostics.append(FrontendDiagnostic("DUPLICATE_PARAMETER","error",f"duplicate parameter {p.name}"))
        env[p.name]={"type":p.type_text,"mutable":p.mode=="mut"}
    if fn.generic_params:
        unsupported.append({"kind":"generic_function_lowering","function":fn.name,"params":fn.generic_params,"reason":"parametric generic semantic implementation is frozen but deferred"})
    body=_validate_seq(fn.body,env,fn.return_type,diagnostics,unsupported,nested=False)
    return {
        "name":fn.name,
        "params":[{"name":p.name,"type":p.type_text,"mode":p.mode,"ownership":p.mode} for p in fn.params],
        "return_type":fn.return_type,
        "effects":list(fn.effects),
        "capabilities":list(fn.capabilities),
        "domain":fn.domain,
        "exported":fn.exported,
        "body":body,
    }


def parse_own_syntax(source: str, source_name: str="<memory>") -> tuple[ModuleAst | None, list[FrontendDiagnostic]]:
    """Syntax-only entrypoint used by cross-module program resolution.

    It deliberately performs no semantic lowering so a linker can build the full
    module/function signature graph before resolving calls.
    """
    diags: list[FrontendDiagnostic] = []
    try:
        module = _Parser(lex_own(source)).parse_module()
        return module, diags
    except RecursionError:
        diags.append(FrontendDiagnostic("PARSE_ERROR", "error", "source nesting exceeds parser recursion capacity"))
        return None, diags
    except (ParseError, ValueError) as exc:
        if isinstance(exc, ParseError):
            diags.append(FrontendDiagnostic("PARSE_ERROR", "error", exc.message, exc.token.span))
        else:
            diags.append(FrontendDiagnostic("LEX_ERROR", "error", str(exc), exc.span if isinstance(exc, LexError) else None))
        return None, diags


def parse_own_source(source: str, source_name: str="<memory>") -> FrontendReport:
    diags: list[FrontendDiagnostic]=[]; unsupported: list[dict[str,Any]]=[]
    try:
        tokens=lex_own(source); module=_Parser(tokens).parse_module()
    except RecursionError:
        diags.append(FrontendDiagnostic("PARSE_ERROR", "error", "source nesting exceeds parser recursion capacity"))
        return FrontendReport(source_name,None,diags,unsupported,[])
    except (ParseError, ValueError) as exc:
        if isinstance(exc, ParseError):
            diags.append(FrontendDiagnostic("PARSE_ERROR","error",exc.message,exc.token.span))
        else:
            diags.append(FrontendDiagnostic("LEX_ERROR","error",str(exc),exc.span if isinstance(exc, LexError) else None))
        return FrontendReport(source_name,None,diags,unsupported,[])
    # Top-level names must be unique in R1. Overloading is deliberately not source syntax yet.
    seen=set()
    for fn in module.functions:
        if fn.name in seen: diags.append(FrontendDiagnostic("DUPLICATE_FUNCTION","error",f"duplicate function {fn.name}"))
        seen.add(fn.name)
    semantic=[lower_function(fn,diags,unsupported) for fn in module.functions]
    return FrontendReport(source_name,module,diags,unsupported,semantic)
