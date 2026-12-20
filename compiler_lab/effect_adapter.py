from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

from .effect import check_effect_program, EffectReport
from .lexer import lex
from .profiles import get_profile


@dataclass
class EffectAdapterReport:
    language: str
    source_name: str
    program: dict[str, Any]
    effect_report: EffectReport
    unsupported: list[dict[str, Any]] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return not self.unsupported and self.effect_report.accepted

    def to_dict(self) -> dict[str, Any]:
        return {
            "language": self.language,
            "source_name": self.source_name,
            "program": self.program,
            "effect_report": self.effect_report.to_dict(),
            "unsupported": self.unsupported,
            "accepted": self.accepted,
        }


def _matching(tokens, start: int, left: str, right: str) -> int | None:
    depth = 0
    for i in range(start, len(tokens)):
        if tokens[i].text == left:
            depth += 1
        elif tokens[i].text == right:
            depth -= 1
            if depth == 0:
                return i
    return None


def _swift_functions(source: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    tokens = [t for t in lex(source, get_profile("swift")) if t.kind not in {"COMMENT", "NEWLINE", "EOF"}]
    funcs: list[dict[str, Any]] = []
    unsupported: list[dict[str, Any]] = []
    i = 0
    while i < len(tokens):
        if tokens[i].text != "func" or i + 2 >= len(tokens) or tokens[i+1].kind != "IDENT" or tokens[i+2].text != "(":
            i += 1; continue
        name = tokens[i+1].text
        close_params = _matching(tokens, i+2, "(", ")")
        if close_params is None:
            unsupported.append({"kind":"malformed_function","name":name}); i += 1; continue
        body_open = next((j for j in range(close_params+1, len(tokens)) if tokens[j].text in {"{", ";"}), None)
        if body_open is None or tokens[body_open].text != "{":
            unsupported.append({"kind":"function_without_body","name":name}); i = close_params + 1; continue
        body_close = _matching(tokens, body_open, "{", "}")
        if body_close is None:
            unsupported.append({"kind":"unclosed_function","name":name}); i = body_open + 1; continue
        sig = {tokens[j].text for j in range(close_params+1, body_open)}
        effects=[]
        if "async" in sig: effects.append("async")
        if "throws" in sig or "rethrows" in sig: effects.append("throw:*")
        funcs.append({"name":name,"effects":effects,"capabilities":[],"domain":"cpu","ops":[],"calls":[],"_body":(body_open+1,body_close)})
        i = body_close + 1

    names={f["name"] for f in funcs}
    for f in funcs:
        a,b=f.pop("_body")
        j=a
        while j < b:
            if tokens[j].text == "throw":
                f["ops"].append({"effect":"throw:*"})
            if tokens[j].kind == "IDENT" and tokens[j].text in names and j+1 < b and tokens[j+1].text == "(":
                markers=[]
                # R1 recognizes immediate prefix markers in either order: try await / await try.
                for k in range(max(a,j-3), j):
                    if tokens[k].text in {"try","await"}: markers.append(tokens[k].text)
                f["calls"].append({"callee":tokens[j].text,"markers":sorted(set(markers))})
            if tokens[j].text in {"do","catch"}:
                unsupported.append({"kind":"swift_do_catch","function":f["name"]})
            if tokens[j].text in {"try?","try!"}:
                unsupported.append({"kind":"swift_try_variant","function":f["name"]})
            j += 1
    return funcs, unsupported


def check_source_effects(source: str, language: str, source_name: str = "<memory>") -> EffectAdapterReport:
    lang = language.lower().replace("c++","cpp")
    if lang != "swift":
        raise ValueError(f"effect source adapter R1 verified subset supports swift, got {language}")
    funcs, unsupported = _swift_functions(source)
    program={"schema":"EFFECT_SOURCE_LOWERING_R1","functions":funcs}
    rep=check_effect_program(program,source_name)
    return EffectAdapterReport("Swift",source_name,program,rep,unsupported)
