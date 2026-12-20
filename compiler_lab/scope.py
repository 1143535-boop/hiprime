from __future__ import annotations

from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Any

from .lexer import lex
from .profiles import get_profile
from .analyzer import _extract_functions, _extract_types, _extract_vars
from .model import Span, Token


@dataclass
class ScopeNode:
    id: str
    kind: str
    parent: str | None
    start: Span | None = None
    end: Span | None = None
    owner_symbol: str | None = None
    children: list[str] = field(default_factory=list)


@dataclass
class Symbol:
    id: str
    name: str
    kind: str
    scope_id: str
    decl_span: Span | None
    decl_token: int
    type_text: str | None = None
    mutable: bool | None = None
    signature: str | None = None
    imported_from: str | None = None


@dataclass
class Reference:
    id: str
    name: str
    scope_id: str
    span: Span
    token_index: int
    context: str


@dataclass
class Resolution:
    reference_id: str
    status: str  # RESOLVED | OVERLOAD_SET | AMBIGUOUS | UNRESOLVED
    candidates: list[str]
    lexical_distance: int | None


@dataclass
class ScopeGraph:
    language: str
    source_name: str
    scopes: list[ScopeNode] = field(default_factory=list)
    symbols: list[Symbol] = field(default_factory=list)
    references: list[Reference] = field(default_factory=list)
    resolutions: list[Resolution] = field(default_factory=list)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    contract: str = "SCOPE_GRAPH_SUBSET_R1"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Deliberately small. Unknown names outside this set remain visible as unresolved.
_KEYWORDS = {
    "swift": {"_","func","let","var","struct","class","enum","protocol","actor","import","return","if","else","for","while","switch","case","default","in","where","async","await","throws","rethrows","throw","try","catch","guard","defer","public","private","internal","fileprivate","static","mutating","nonmutating","some","any","true","false","nil","self","Self","inout","borrowing","consuming"},
    "cpp": {"alignas","alignof","and","asm","auto","bool","break","case","catch","char","class","concept","const","consteval","constexpr","constinit","const_cast","continue","co_await","co_return","co_yield","decltype","default","delete","do","double","dynamic_cast","else","enum","explicit","export","extern","false","float","for","friend","goto","if","inline","int","long","mutable","namespace","new","noexcept","not","nullptr","operator","private","protected","public","register","reinterpret_cast","requires","return","short","signed","sizeof","static","static_assert","static_cast","struct","switch","template","this","thread_local","throw","true","try","typedef","typeid","typename","union","unsigned","using","virtual","void","volatile","while","import","module"},
    "go": {"break","default","func","interface","select","case","defer","go","map","struct","chan","else","goto","package","switch","const","fallthrough","if","range","type","continue","for","import","return","var","true","false","nil"},
    "typescript": {"break","case","catch","class","const","continue","debugger","default","delete","do","else","enum","export","extends","false","finally","for","function","if","implements","import","in","instanceof","interface","let","new","null","package","private","protected","public","return","static","super","switch","this","throw","true","try","type","typeof","undefined","var","void","while","with","yield","async","await","from","as","readonly","declare","namespace","module","keyof","infer","unknown","never","any","number","string","boolean"},
}

_BUILTINS = {
    "swift": {"Int","UInt","String","Bool","Double","Float","Character","Void","Never","Any","AnyObject","Optional","Array","Dictionary","Set","Result","print","min","max","abs"},
    "cpp": {"size_t","std","string","vector","optional","unique_ptr","shared_ptr","move","forward"},
    "go": {"int","int8","int16","int32","int64","uint","uint8","uint16","uint32","uint64","uintptr","byte","rune","float32","float64","complex64","complex128","string","bool","error","any","comparable","len","cap","make","new","append","copy","delete","close","panic","recover","print","println"},
    "typescript": {"Array","ReadonlyArray","Promise","Date","Map","Set","Record","Partial","Required","Pick","Omit","Error","Math","JSON","Object","String","Number","Boolean","console"},
}


def _plain_tokens(source: str, lang: str) -> list[Token]:
    profile = get_profile(lang)
    return [t for t in lex(source, profile) if t.kind not in {"COMMENT", "EOF"}]


def _locate_name_token(tokens: list[Token], name: str, span: Span | None, used: set[int]) -> int | None:
    # Prefer exact declaration line, then first unused matching identifier.
    if span is not None:
        for i, t in enumerate(tokens):
            if i not in used and t.kind == "IDENT" and t.text == name and t.span.line == span.line:
                return i
    for i, t in enumerate(tokens):
        if i not in used and t.kind == "IDENT" and t.text == name:
            return i
    return None


def _brace_scopes(tokens: list[Token]) -> tuple[list[ScopeNode], list[str], dict[int, str]]:
    scopes = [ScopeNode("S0", "module", None)]
    stack = ["S0"]
    token_scope: list[str] = []
    open_to_scope: dict[int, str] = {}
    by_id = {"S0": scopes[0]}
    next_id = 1
    for i, t in enumerate(tokens):
        token_scope.append(stack[-1])
        if t.text == "{":
            sid = f"S{next_id}"; next_id += 1
            node = ScopeNode(sid, "block", stack[-1], start=t.span)
            scopes.append(node); by_id[sid] = node; by_id[stack[-1]].children.append(sid)
            open_to_scope[i] = sid
            stack.append(sid)
        elif t.text == "}" and len(stack) > 1:
            sid = stack.pop(); by_id[sid].end = t.span
    return scopes, token_scope, open_to_scope


def _python_scopes(source: str, tokens: list[Token]) -> tuple[list[ScopeNode], list[str], dict[int, str]]:
    # Python is intentionally not in the verified R1 subset. Keep a module-only graph
    # instead of pretending brace rules model indentation.
    return [ScopeNode("S0", "module", None)], ["S0"] * len(tokens), {}


def _scope_index(scopes: list[ScopeNode]) -> dict[str, ScopeNode]:
    return {s.id: s for s in scopes}


def _find_body_scope(tokens: list[Token], name_idx: int, open_to_scope: dict[int, str]) -> str | None:
    par = br = 0
    seen_params = False
    for i in range(name_idx + 1, min(len(tokens), name_idx + 500)):
        x = tokens[i].text
        if x == "(": par += 1; seen_params = True
        elif x == ")": par = max(0, par - 1)
        elif x == "[": br += 1
        elif x == "]": br = max(0, br - 1)
        elif x == ";" and par == 0 and br == 0:
            return None
        elif x == "{" and par == 0 and br == 0 and seen_params:
            return open_to_scope.get(i)
    return None


def _add_import_symbols(source: str, lang: str, tokens: list[Token], token_scope: list[str], symbols: list[Symbol], decl_tokens: set[int]) -> None:
    n = len(tokens)
    k = 0
    counter = len(symbols)
    while k < n:
        t = tokens[k]
        if t.kind != "IDENT" or t.text != "import":
            k += 1; continue
        if lang == "swift":
            j = k + 1
            while j < n and tokens[j].kind == "NEWLINE": j += 1
            parts=[]; first=None
            while j < n and tokens[j].kind != "NEWLINE" and tokens[j].text != ";":
                if tokens[j].kind == "IDENT":
                    if first is None: first = j
                    parts.append(tokens[j].text)
                j += 1
            if first is not None and parts:
                name = ".".join(parts)
                symbols.append(Symbol(f"Y{counter}", name, "import", token_scope[k], tokens[first].span, first, imported_from=name))
                decl_tokens.add(first); counter += 1
        elif lang == "go":
            j = k + 1
            while j < n and tokens[j].kind == "NEWLINE": j += 1
            end = j
            if j < n and tokens[j].text == "(":
                depth=1; end=j+1
                while end<n and depth:
                    if tokens[end].text=="(": depth+=1
                    elif tokens[end].text==")": depth-=1
                    end+=1
            else:
                while end<n and tokens[end].kind!="NEWLINE" and tokens[end].text!=";": end+=1
            q=j
            while q<end:
                alias_idx=None; path_idx=None
                if tokens[q].kind=="IDENT" and tokens[q].text not in {"import"}:
                    alias_idx=q
                if tokens[q].kind=="STRING":
                    path_idx=q
                    raw=tokens[q].text.strip('"`')
                    default=raw.rstrip('/').split('/')[-1]
                    name=tokens[alias_idx].text if alias_idx is not None and alias_idx < q else default
                    symbols.append(Symbol(f"Y{counter}", name, "import", token_scope[k], tokens[q].span, q, imported_from=raw))
                    decl_tokens.add(q)
                    if alias_idx is not None and alias_idx < q: decl_tokens.add(alias_idx)
                    counter+=1; alias_idx=None
                q+=1
        elif lang == "typescript":
            j=k+1; names=[]; source_mod=None
            while j<n and tokens[j].kind!="NEWLINE" and tokens[j].text!=";":
                if tokens[j].kind=="STRING": source_mod=tokens[j].text.strip('"\'`')
                j+=1
            # Parse default, namespace and named local bindings.
            q=k+1
            if q<j and tokens[q].kind=="IDENT" and tokens[q].text not in {"type"}:
                names.append((tokens[q].text,q))
            while q<j:
                if tokens[q].text=="as" and q+1<j and tokens[q+1].kind=="IDENT": names.append((tokens[q+1].text,q+1))
                elif tokens[q].text=="{" :
                    q+=1
                    while q<j and tokens[q].text!="}":
                        if tokens[q].kind=="IDENT" and tokens[q].text not in {"type","as"}:
                            # imported name; if followed by `as local`, local is added separately and this one is not local.
                            if not (q+1<j and tokens[q+1].text=="as"):
                                names.append((tokens[q].text,q))
                        q+=1
                q+=1
            seen=set()
            for name,idx in names:
                if name in seen: continue
                seen.add(name)
                symbols.append(Symbol(f"Y{counter}", name, "import", token_scope[k], tokens[idx].span, idx, imported_from=source_mod))
                decl_tokens.add(idx); counter+=1
        elif lang == "cpp":
            j=k+1; parts=[]; first=None
            while j<n and tokens[j].kind!="NEWLINE" and tokens[j].text!=";":
                if tokens[j].kind=="IDENT":
                    if first is None: first=j
                    parts.append(tokens[j].text)
                j+=1
            if parts and first is not None:
                name="::".join(parts)
                symbols.append(Symbol(f"Y{counter}", name, "import", token_scope[k], tokens[first].span, first, imported_from=name))
                decl_tokens.add(first); counter+=1
        k += 1


def _add_cpp_simple_variables(tokens: list[Token], token_scope: list[str], symbols: list[Symbol], decl_tokens: set[int]) -> None:
    type_heads={"int","long","short","char","bool","float","double","auto","string"}
    counter=len(symbols)
    paren_depth=0
    for i in range(len(tokens)-1):
        # Parameters are added from the parsed function declaration, not as ordinary variables here.
        if tokens[i].text=="(": paren_depth+=1
        elif tokens[i].text==")": paren_depth=max(0,paren_depth-1)
        t=tokens[i]; u=tokens[i+1]
        if t.text in type_heads and u.kind=="IDENT":
            if paren_depth>0: continue
            # Function declaration if identifier is followed by `(`.
            if i+2 < len(tokens) and tokens[i+2].text=="(": continue
            symbols.append(Symbol(f"Y{counter}",u.text,"variable",token_scope[i],u.span,i+1,type_text=t.text,mutable=True))
            decl_tokens.add(i+1); counter+=1


def build_scope_graph(source: str, language: str, source_name: str="<memory>") -> ScopeGraph:
    lang=language.lower().replace("c++","cpp")
    if lang not in {"swift","cpp","go","typescript"}:
        raise ValueError(f"scope graph R1 verified subset supports swift/cpp/go/typescript, got {language}")
    tokens=_plain_tokens(source,lang)
    scopes,token_scope,open_to_scope=_brace_scopes(tokens)
    by_scope=_scope_index(scopes)
    graph=ScopeGraph(get_profile(lang).name,source_name,scopes=scopes)
    symbols: list[Symbol]=[]; decl_tokens:set[int]=set(); used_name_tokens:set[int]=set()

    # Functions first so overloaded declarations in the same lexical scope form an explicit set.
    function_rows=[]
    for f in _extract_functions(source,lang):
        idx=_locate_name_token(tokens,f.name,f.span,used_name_tokens)
        if idx is None: continue
        used_name_tokens.add(idx); decl_tokens.add(idx)
        sid=token_scope[idx]
        sig=f"({','.join((p.type_text or '?') for p in f.params)})->{f.return_type or '?'}"
        sym=Symbol(f"Y{len(symbols)}",f.name,"function",sid,f.span,idx,signature=sig)
        symbols.append(sym); function_rows.append((f,idx,sym))

    # Types.
    for td in _extract_types(source,lang):
        idx=_locate_name_token(tokens,td.name,td.span,used_name_tokens)
        if idx is None: continue
        used_name_tokens.add(idx); decl_tokens.add(idx)
        symbols.append(Symbol(f"Y{len(symbols)}",td.name,"type",token_scope[idx],td.span,idx))

    # Surface variables for languages already handled by R0 extractor.
    for vd in _extract_vars(source,lang):
        idx=_locate_name_token(tokens,vd.name,vd.span,used_name_tokens)
        if idx is None: continue
        used_name_tokens.add(idx); decl_tokens.add(idx)
        symbols.append(Symbol(f"Y{len(symbols)}",vd.name,"variable",token_scope[idx],vd.span,idx,type_text=vd.type_text,mutable=vd.mutable))
    if lang=="cpp": _add_cpp_simple_variables(tokens,token_scope,symbols,decl_tokens)

    _add_import_symbols(source,lang,tokens,token_scope,symbols,decl_tokens)

    # Bind function bodies and parameters after function symbols exist.
    for f,name_idx,fsym in function_rows:
        body=_find_body_scope(tokens,name_idx,open_to_scope)
        if body is None: continue
        by_scope[body].kind="function"; by_scope[body].owner_symbol=fsym.id
        # Locate parameter names only between the function name and body opener.
        body_open = next((i for i,s in open_to_scope.items() if s==body),None)
        search_end=body_open if body_open is not None else min(len(tokens),name_idx+200)
        cursor=name_idx+1
        for p in f.params:
            pidx=None
            for i in range(cursor,search_end):
                if i not in decl_tokens and tokens[i].kind=="IDENT" and tokens[i].text==p.name:
                    pidx=i; break
            if pidx is None: continue
            cursor=pidx+1; decl_tokens.add(pidx)
            symbols.append(Symbol(f"Y{len(symbols)}",p.name,"parameter",body,tokens[pidx].span,pidx,type_text=p.type_text,mutable=(p.mode=="mut")))

    graph.symbols=symbols

    # Identifiers intentionally skipped as references when they are declarations, keywords,
    # qualified member names, labels, or known language builtins.
    refs=[]
    keywords=_KEYWORDS[lang]; builtins=_BUILTINS[lang]
    for i,t in enumerate(tokens):
        if t.kind!="IDENT" or i in decl_tokens or t.text in keywords or t.text in builtins: continue
        prev=tokens[i-1].text if i>0 else None
        nxt=tokens[i+1].text if i+1<len(tokens) else None
        if lang=="go" and prev=="package": continue
        if prev in {".","::"}: continue
        if nxt==":" and lang in {"swift","go","typescript"}: continue
        # Type positions after ':' / '->' are not value-name references in this R1 contract.
        if prev in {":","->"}: continue
        # Import source components are handled as dependency symbols, not ordinary refs.
        if i>0 and any(tokens[j].text=="import" for j in range(max(0,i-8),i)) and not any(tokens[j].text in {";","\n","{"} for j in range(max(0,i-8),i)):
            continue
        context="call" if nxt=="(" else "name"
        refs.append(Reference(f"R{len(refs)}",t.text,token_scope[i],t.span,i,context))
    graph.references=refs

    by_name_scope: dict[tuple[str,str], list[Symbol]]={}
    for s in symbols: by_name_scope.setdefault((s.scope_id,s.name),[]).append(s)
    scope_parent={s.id:s.parent for s in scopes}

    def visible_in_scope(cands:list[Symbol],ref:Reference)->list[Symbol]:
        out=[]
        for s in cands:
            if s.kind in {"function","type","import"} or s.decl_token <= ref.token_index:
                out.append(s)
        return out

    resolutions=[]
    for ref in refs:
        sid=ref.scope_id; distance=0; chosen=[]
        while sid is not None:
            c=visible_in_scope(by_name_scope.get((sid,ref.name),[]),ref)
            if c:
                chosen=c; break
            sid=scope_parent.get(sid); distance+=1
        if not chosen:
            resolutions.append(Resolution(ref.id,"UNRESOLVED",[],None)); continue
        if len(chosen)==1:
            resolutions.append(Resolution(ref.id,"RESOLVED",[chosen[0].id],distance)); continue
        if all(s.kind=="function" for s in chosen):
            resolutions.append(Resolution(ref.id,"OVERLOAD_SET",[s.id for s in chosen],distance)); continue
        resolutions.append(Resolution(ref.id,"AMBIGUOUS",[s.id for s in chosen],distance))
    graph.resolutions=resolutions

    unresolved=[r for r in resolutions if r.status=="UNRESOLVED"]
    for r in unresolved:
        ref=next(x for x in refs if x.id==r.reference_id)
        graph.diagnostics.append({"code":"UNRESOLVED_NAME","severity":"error","name":ref.name,"span":asdict(ref.span)})
    return graph
