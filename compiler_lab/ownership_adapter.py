from __future__ import annotations

from dataclasses import dataclass, asdict
import re
from typing import Any

from .analyzer import _extract_functions, _extract_vars
from .ownership import check_ownership_events, OwnershipReport


@dataclass
class OwnershipAdaptation:
    language: str
    source_name: str
    events: list[dict[str, Any]]
    unsupported: list[dict[str, Any]]

    def to_dict(self):
        return asdict(self)


def _split_args(text: str) -> list[str]:
    out=[]; cur=[]; depth=0
    for ch in text:
        if ch in "([{<": depth += 1
        elif ch in ")]}>": depth=max(0,depth-1)
        if ch=="," and depth==0:
            out.append("".join(cur).strip()); cur=[]
        else: cur.append(ch)
    if cur or text.strip(): out.append("".join(cur).strip())
    return out


def adapt_source_ownership(source: str, language: str, source_name: str = "<memory>") -> OwnershipAdaptation:
    """Lower a deliberately small real-language surface into canonical ownership events.

    Verified adapter surface is currently Swift-only for ownership annotations. Other
    languages stay explicit unsupported instead of being coerced into Swift/Rust rules.
    """
    lang=language.lower().replace("c++","cpp")
    events: list[dict[str, Any]]=[]
    unsupported: list[dict[str, Any]]=[]
    if lang != "swift":
        unsupported.append({"kind":"language_ownership_adapter","language":lang,"reason":"R1 ownership annotation adapter is Swift-only; canonical event engine is language-neutral"})
        return OwnershipAdaptation(lang,source_name,events,unsupported)

    # Surface declarations. R1 intentionally treats declarations as ownership roots;
    # expression copyability is not inferred here.
    for v in _extract_vars(source,"swift"):
        events.append({"op":"declare","name":v.name,"mutable":v.mutable,"source":"swift_decl"})

    funcs={f.name:f for f in _extract_functions(source,"swift")}

    call_rx=re.compile(r"\b([A-Za-z_]\w*)\s*\(([^()]*)\)")
    call_matches=list(call_rx.finditer(source))
    call_spans=[(m.start(),m.end()) for m in call_matches]

    # Explicit standalone `consume x` is unambiguous ownership intent and lowers to take.
    # A consume inside a recognized function argument is emitted by the call adapter below,
    # so it must not be counted twice.
    consumed_spans=set()
    for m in re.finditer(r"\bconsume\s+([A-Za-z_]\w*)", source):
        if any(a <= m.start() < b for a,b in call_spans):
            continue
        name=m.group(1)
        events.append({"op":"take","name":name,"source":"swift_consume"})
        consumed_spans.add((m.start(1),m.end(1)))

    # Direct simple assignments provide mutation/reinitialization intent.
    # Declaration initializers are excluded by checking the prefix keyword.
    for m in re.finditer(r"(?m)(?<!\b(?:let|var)\s)(\b[A-Za-z_]\w*\b)\s*=\s*(?!=)", source):
        name=m.group(1)
        if any(a <= m.start(1) < b for a,b in consumed_spans):
            continue
        events.append({"op":"mutate","name":name,"source":"swift_assignment"})

    # Calls with declared ownership modes. Each argument borrow lasts only for the call.
    # If the same value occurs in multiple arguments, the events overlap until call end,
    # which exposes exclusivity conflicts deterministically.
    call_counter=0
    for m in call_matches:
        name=m.group(1)
        f=funcs.get(name)
        if f is None:
            continue
        # Skip the declaration occurrence itself (`func name(`).
        prefix=source[max(0,m.start()-12):m.start()]
        if re.search(r"\bfunc\s*$",prefix):
            continue
        args=_split_args(m.group(2))
        if len(args) != len(f.params):
            unsupported.append({"kind":"call_arity","function":name,"args":len(args),"params":len(f.params)})
            continue
        active=[]
        for idx,(arg,p) in enumerate(zip(args,f.params)):
            # Labels and &/consume are stripped only for a plain local-name argument.
            raw=arg.strip()
            if ":" in raw:
                raw=raw.split(":",1)[1].strip()
            raw=re.sub(r"^&\s*","",raw)
            explicit_consume=bool(re.match(r"^consume\s+",raw))
            raw=re.sub(r"^consume\s+","",raw).strip()
            if not re.fullmatch(r"[A-Za-z_]\w*",raw):
                unsupported.append({"kind":"ownership_argument_expression","function":name,"argument":arg})
                continue
            bid=f"call{call_counter}_arg{idx}"
            if p.mode == "mut":
                events.append({"op":"borrow_mut","name":raw,"borrow":bid,"source":"swift_inout"}); active.append(bid)
            elif p.mode == "take" or explicit_consume:
                events.append({"op":"take","name":raw,"source":"swift_consuming_param"})
            else:
                events.append({"op":"borrow_read","name":raw,"borrow":bid,"source":"swift_borrowing_param"}); active.append(bid)
        for bid in reversed(active):
            events.append({"op":"end_borrow","borrow":bid,"source":"call_end"})
        call_counter += 1

    return OwnershipAdaptation(lang,source_name,events,unsupported)


def check_source_ownership(source: str, language: str, source_name: str = "<memory>") -> OwnershipReport:
    a=adapt_source_ownership(source,language,source_name)
    rep=check_ownership_events(a.events,source_name)
    rep.unsupported.extend(a.unsupported)
    if a.unsupported:
        rep.accepted=False
    return rep
