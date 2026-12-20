from __future__ import annotations
import re
from collections import Counter
from .lexer import lex
from .model import ModuleIR, FunctionDecl, Parameter, VariableDecl, TypeDecl, Diagnostic, Span
from .profiles import get_profile


def _strip_comments_and_strings(tokens):
    return [t for t in tokens if t.kind not in {"COMMENT","STRING","NEWLINE","EOF"}]

def _balanced(tokens):
    pairs={")":"(","]":"[","}":"{"}; stack=[]; diags=[]
    for t in tokens:
        if t.text in "([{": stack.append(t)
        elif t.text in ")]}":
            if not stack or stack[-1].text!=pairs[t.text]:
                diags.append(Diagnostic("STRUCT_UNBALANCED","error",f"unexpected {t.text}",t.span))
            else: stack.pop()
    for t in stack:
        diags.append(Diagnostic("STRUCT_UNCLOSED","error",f"unclosed {t.text}",t.span))
    return diags

def _split_params(text: str):
    parts=[]; cur=[]; depth=0
    for ch in text:
        if ch in "<([{": depth+=1
        elif ch in ">)]}": depth=max(0,depth-1)
        if ch=="," and depth==0:
            parts.append("".join(cur).strip()); cur=[]
        else: cur.append(ch)
    if cur or text.strip(): parts.append("".join(cur).strip())
    return [x for x in parts if x]

def _param(part: str, lang: str):
    mode="read"
    if re.search(r"\b(inout|mut|&mut|take|consuming|owned)\b",part): mode="mut" if "take" not in part and "consuming" not in part and "owned" not in part else "take"
    elif re.search(r"\b(ref|borrowing)\b|&",part): mode="ref"
    elif "*" in part: mode="ptr"
    # Common name:type, Rust name: type, Swift label name: Type
    if ":" in part:
        left,right=part.split(":",1); left=left.strip().split()
        name=left[-1] if left else "_"; return Parameter(name=name.strip("&*"),type_text=right.strip() or None,mode=mode)
    # Go: name Type ; C++: Type name
    bits=[b for b in re.split(r"\s+",part.strip()) if b]
    if lang=="go" and len(bits)>=2: return Parameter(bits[0]," ".join(bits[1:]),mode)
    if lang=="cpp" and len(bits)>=2: return Parameter(bits[-1].strip("&*")," ".join(bits[:-1]),mode)
    return Parameter(bits[-1].strip("&*") if bits else "_",None,mode)

def _extract_functions(source: str, lang: str):
    fs=[]
    patterns={
      "swift": r"(?P<prefix>\b(?:public\s+|private\s+|internal\s+|static\s+|mutating\s+|nonmutating\s+|async\s+|unsafe\s+)*)\bfunc\s+(?P<name>[A-Za-z_]\w*)\s*(?P<gen><[^\n\{]*?>)?\s*\((?P<params>[^)]*)\)\s*(?P<async>async\b)?\s*(?P<throws>throws\b|rethrows\b)?\s*(?:->\s*(?P<ret>[^\{\n]+))?",
      "rust": r"(?P<prefix>\b(?:pub\s+|unsafe\s+|async\s+|const\s+|extern\s+(?:\"[^\"]+\"\s+)?)*)\bfn\s+(?P<name>[A-Za-z_]\w*)\s*(?P<gen><[^\n\{]*?>)?\s*\((?P<params>[^)]*)\)\s*(?:->\s*(?P<ret>[^\{\n]+))?",
      "go": r"\bfunc\s+(?:\([^)]*\)\s*)?(?P<name>[A-Za-z_]\w*)\s*(?P<gen>\[[^\]]*\])?\s*\((?P<params>[^)]*)\)\s*(?P<ret>[^\{\n]*)",
      "zig": r"(?P<prefix>\b(?:pub\s+|export\s+|extern\s+|inline\s+|noinline\s+)*)\bfn\s+(?P<name>[A-Za-z_]\w*)\s*\((?P<params>[^)]*)\)\s*(?P<ret>[^\{\n]*)",
      "kotlin": r"(?P<prefix>\b(?:public\s+|private\s+|internal\s+|protected\s+|suspend\s+|inline\s+)*)\bfun\s*(?P<gen><[^\n\{]*?>)?\s*(?P<name>[A-Za-z_]\w*)\s*\((?P<params>[^)]*)\)\s*(?::\s*(?P<ret>[^=\{\n]+))?",
      "python": r"(?m)^(?P<indent>\s*)(?P<async>async\s+)?def\s+(?P<name>[A-Za-z_]\w*)\s*\((?P<params>[^)]*)\)\s*(?:->\s*(?P<ret>[^:\n]+))?\s*:",
      "typescript": r"(?P<prefix>\b(?:export\s+|default\s+|async\s+)*)\bfunction\s+(?P<name>[A-Za-z_$][\w$]*)\s*(?P<gen><[^\n\{]*?>)?\s*\((?P<params>[^)]*)\)\s*(?::\s*(?P<ret>[^\{\n]+))?",
      "mojo": r"(?m)^(?P<indent>\s*)(?P<prefix>(?:async\s+)?)\b(?:fn|def)\s+(?P<name>[A-Za-z_]\w*)\s*(?P<gen>\[[^\n\]]*\])?\s*\((?P<params>[^)]*)\)\s*(?:->\s*(?P<ret>[^:\n\{]+))?",
      "cpp": r"(?m)^(?P<prefix>\s*(?:(?:inline|static|constexpr|consteval|virtual|explicit|friend|extern|template\s*<[^>]*>)\s+)*)((?P<ret>[A-Za-z_:][\w:<>,\s*&]*?)\s+)(?P<name>[A-Za-z_]\w*)\s*\((?P<params>[^;{}()]*)\)\s*(?:const\s*)?(?:noexcept\s*)?(?:\{|;)",
    }
    rx=re.compile(patterns[lang])
    for m in rx.finditer(source):
        params=[_param(p,lang) for p in _split_params(m.groupdict().get("params") or "")]
        prefix=m.groupdict().get("prefix") or ""; ret=(m.groupdict().get("ret") or "").strip() or None
        txt=m.group(0); effects=[]
        for e in ("throws","rethrows","async","await","suspend","unsafe","noexcept"):
            if re.search(r"\b"+re.escape(e)+r"\b",txt+" "+prefix): effects.append(e)
        line=source.count("\n",0,m.start())+1; last=source.rfind("\n",0,m.start()); col=m.start()-(last+1)+1
        fs.append(FunctionDecl(name=m.group("name"),params=params,return_type=ret,effects=sorted(set(effects)),generic=bool(m.groupdict().get("gen") or "template" in prefix),async_=bool(re.search(r"\b(async|suspend)\b",txt+" "+prefix)),unsafe=bool(re.search(r"\bunsafe\b|reinterpret_cast",txt+" "+prefix)),span=Span(line,col,line,col+max(1,len(m.group("name"))))))
    return fs

def _extract_types(source: str, lang: str):
    words={"swift":"struct|class|enum|protocol|actor","rust":"struct|enum|trait|type|union","go":"type","zig":"const","cpp":"class|struct|enum|concept|union","kotlin":r"class|interface|object|enum|data\s+class|sealed\s+class","python":"class","typescript":"class|interface|type|enum","mojo":"struct|trait"}[lang]
    out=[]
    if lang=="go": rx=re.compile(r"\btype\s+([A-Za-z_]\w*)\s+(struct|interface|[A-Za-z_]\w*)")
    elif lang=="zig": rx=re.compile(r"\bconst\s+([A-Za-z_]\w*)\s*=\s*(struct|enum|union|opaque)\b")
    else: rx=re.compile(r"\b("+words+r")\s+([A-Za-z_]\w*)")
    for m in rx.finditer(source):
        if lang in {"go","zig"}: name=m.group(1); kind=m.group(2)
        else: kind=m.group(1).replace(" ","_"); name=m.group(2)
        line=source.count("\n",0,m.start())+1; out.append(TypeDecl(name,kind,"<" in m.group(0) or "[" in m.group(0),Span(line,1,line,1+len(name))))
    return out

def _extract_vars(source: str, lang: str):
    out=[]
    patterns={
      "swift":r"\b(?P<kw>let|var)\s+(?P<name>[A-Za-z_]\w*)\s*(?::\s*(?P<typ>[^=\n;,\{]+))?",
      "rust":r"\blet\s+(?P<mut>mut\s+)?(?P<name>[A-Za-z_]\w*)\s*(?::\s*(?P<typ>[^=;\n]+))?",
      "go":r"\b(?P<kw>var|const)\s+(?P<name>[A-Za-z_]\w*)\s*(?P<typ>[^=;\n]+)?",
      "zig":r"\b(?P<kw>var|const)\s+(?P<name>[A-Za-z_]\w*)\s*(?::\s*(?P<typ>[^=;\n]+))?",
      "kotlin":r"\b(?P<kw>val|var)\s+(?P<name>[A-Za-z_]\w*)\s*(?::\s*(?P<typ>[^=;\n]+))?",
      "typescript":r"\b(?P<kw>const|let|var)\s+(?P<name>[A-Za-z_$][\w$]*)\s*(?::\s*(?P<typ>[^=;\n]+))?",
      "mojo":r"\b(?P<kw>let|var)\s+(?P<name>[A-Za-z_]\w*)\s*(?::\s*(?P<typ>[^=;\n]+))?",
    }
    if lang not in patterns: return out
    for m in re.finditer(patterns[lang],source):
        gd=m.groupdict(); kw=gd.get("kw") or "let"; mutable=bool(gd.get("mut")) or kw in {"var","let"} and lang=="rust" or kw in {"var","let"} and lang=="typescript" or kw=="var"
        if kw in {"let","const","val"} and lang!="rust": mutable=False
        typ=(gd.get("typ") or "").strip() or None
        line=source.count("\n",0,m.start())+1; out.append(VariableDecl(gd["name"],mutable,typ,"value",Span(line,1,line,1+len(gd["name"]))))
    return out

def analyze_source(source: str, language: str, source_name: str="<memory>") -> ModuleIR:
    key=language.lower().replace("c++","cpp"); profile=get_profile(key); tokens=lex(source,profile); plain=_strip_comments_and_strings(tokens); texts=[t.text for t in plain]; counts=Counter(texts)
    mod=ModuleIR(profile.name,source_name)
    mod.diagnostics.extend(_balanced(plain)); mod.functions=_extract_functions(source,key); mod.types=_extract_types(source,key); mod.variables=_extract_vars(source,key)
    joined=" ".join(texts)
    def has(words): return any(re.search(r"(?<!\w)"+re.escape(w)+r"(?!\w)",joined) for w in words if w)
    mod.capabilities={
      "static_types": key not in {"python"},
      "explicit_mutability": has(profile.mutable_words) or has(profile.immutable_words),
      "ownership_surface": has(profile.ownership_words),
      "nullability_surface": has(profile.nullability_markers),
      "generics_surface": has(profile.generic_markers),
      "async_surface": has(profile.async_words),
      "concurrency_surface": has(profile.concurrency_words),
      "unsafe_surface": has(profile.unsafe_words),
    }
    ident=sum(1 for t in plain if t.kind=="IDENT"); ops=sum(1 for t in plain if t.kind=="OP")
    nesting=0; maxnest=0
    for t in plain:
        if t.text in "({[": nesting+=1; maxnest=max(maxnest,nesting)
        elif t.text in ")}]": nesting=max(0,nesting-1)
    mod.metrics={"tokens":len(plain),"identifiers":ident,"operators":ops,"functions":len(mod.functions),"variables":len(mod.variables),"types":len(mod.types),"max_delimiter_nesting":maxnest,"unsafe_mentions":sum(counts[w] for w in profile.unsafe_words),"concurrency_mentions":sum(counts[w] for w in profile.concurrency_words),"ownership_mentions":sum(counts[w] for w in profile.ownership_words)}
    if not mod.functions and any(w in texts for w in profile.function_words): mod.diagnostics.append(Diagnostic("PARSE_PARTIAL","warning","function syntax was seen but the R0 structural parser did not recognize every declaration"))
    mod.diagnostics.append(Diagnostic("R0_LIMIT","info","R0 builds a structural/semantic surface IR; it is not yet a standards-complete language parser or type checker"))
    return mod
