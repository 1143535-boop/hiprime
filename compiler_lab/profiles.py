from __future__ import annotations
from dataclasses import dataclass

@dataclass(frozen=True)
class LanguageProfile:
    name: str
    extensions: tuple[str, ...]
    line_comments: tuple[str, ...]
    block_comments: tuple[tuple[str, str], ...]
    function_words: tuple[str, ...]
    mutable_words: tuple[str, ...]
    immutable_words: tuple[str, ...]
    type_words: tuple[str, ...]
    async_words: tuple[str, ...]
    unsafe_words: tuple[str, ...]
    ownership_words: tuple[str, ...]
    nullability_markers: tuple[str, ...]
    generic_markers: tuple[str, ...]
    concurrency_words: tuple[str, ...]

PROFILES = {
    "swift": LanguageProfile("Swift", (".swift",), ("//",), (("/*","*/"),), ("func",), ("var", "inout"), ("let",), ("struct","class","enum","protocol","actor"), ("async", "await"), ("unsafe", "UnsafePointer", "UnsafeMutablePointer"), ("inout", "borrowing", "consuming", "copy"), ("?", "!"), ("<", ">"), ("actor", "Task", "async", "await", "Sendable")),
    "rust": LanguageProfile("Rust", (".rs",), ("//",), (("/*","*/"),), ("fn",), ("mut", "static mut"), ("let", "const", "static"), ("struct","enum","trait","type","union"), ("async", "await"), ("unsafe",), ("&", "&mut", "move", "Box", "Rc", "Arc"), ("Option",), ("<", ">"), ("async", "await", "Send", "Sync", "spawn")),
    "go": LanguageProfile("Go", (".go",), ("//",), (("/*","*/"),), ("func",), ("var",), ("const",), ("type", "struct", "interface"), ("go",), (), ("*", "&"), ("nil",), ("[", "]"), ("go", "chan", "select", "defer")),
    "zig": LanguageProfile("Zig", (".zig",), ("//",), (), ("fn",), ("var",), ("const",), ("struct","enum","union","opaque"), ("async", "await", "suspend", "resume"), ("@ptrCast", "@intFromPtr"), ("*", "[*]", "[*c]"), ("?",), ("comptime",), ("async", "await", "suspend", "resume")),
    "cpp": LanguageProfile("C++", (".cpp",".cc",".cxx",".hpp",".h"), ("//",), (("/*","*/"),), (), ("mutable",), ("const", "constexpr"), ("class","struct","enum","concept","union"), ("co_await", "co_return", "co_yield"), ("reinterpret_cast", "const_cast"), ("*", "&", "&&", "unique_ptr", "shared_ptr", "weak_ptr"), ("nullptr",), ("template", "<", ">"), ("thread", "jthread", "atomic", "co_await")),
    "kotlin": LanguageProfile("Kotlin", (".kt", ".kts"), ("//",), (("/*","*/"),), ("fun",), ("var",), ("val",), ("class","data","sealed","interface","object","enum"), ("suspend",), (), (), ("?",), ("<", ">"), ("suspend", "CoroutineScope", "Flow", "Channel")),
    "python": LanguageProfile("Python", (".py",), ("#",), (), ("def",), (), (), ("class",), ("async", "await"), (), (), ("None", "Optional"), ("[", "]"), ("async", "await", "threading", "multiprocessing")),
    "typescript": LanguageProfile("TypeScript", (".ts", ".tsx"), ("//",), (("/*","*/"),), ("function",), ("let", "var"), ("const", "readonly"), ("class","interface","type","enum"), ("async", "await"), (), (), ("?", "null", "undefined"), ("<", ">"), ("async", "await", "Promise", "Worker")),
    "mojo": LanguageProfile("Mojo", (".mojo", "🔥"), ("#",), (), ("fn","def"), ("var", "mut"), ("let",), ("struct","trait"), ("async", "await"), ("unsafe",), ("read", "mut", "var", "ref", "owned"), ("Optional",), ("[", "]"), ("async", "await")),
}

def get_profile(name: str) -> LanguageProfile:
    key=name.lower().replace("c++","cpp")
    if key not in PROFILES:
        raise KeyError(f"unsupported language profile: {name}")
    return PROFILES[key]
