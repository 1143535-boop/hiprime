from __future__ import annotations
import shutil, subprocess, tempfile
from contextvars import ContextVar
from contextlib import contextmanager
from dataclasses import dataclass, asdict
from pathlib import Path

@dataclass
class ReferenceResult:
    language: str
    available: bool
    accepted: bool | None
    command: list[str]
    stdout: str
    stderr: str
    version: str | None

    def to_dict(self): return asdict(self)

def _version(exe: str, args=("--version",)):
    try:
        p=subprocess.run([exe,*args],text=True,capture_output=True,timeout=8)
        text=(p.stdout or p.stderr).strip().splitlines()
        return text[0][:300] if text else None
    except Exception:
        return None

_versions = ContextVar("reference_versions", default=None)

@contextmanager
def reference_session():
    if _versions.get() is not None:
        yield
        return
    token = _versions.set({})
    try:
        yield
    finally:
        _versions.reset(token)

def _session_version(exe):
    cache = _versions.get()
    if cache is None:
        return _version(exe)
    if exe not in cache:
        cache[exe] = _version(exe)
    return cache[exe]

def _output(value):
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    return (value or "")[-4000:]

# Recognize explicit infrastructure diagnostics, not arbitrary mentions in source.
_INTERNAL_FAILURE_PREFIXES = {
    "cpp": ("clang++: error: clang frontend command failed", "clang: error: clang frontend command failed", "internal compiler error:"),
    "swift": ("error: compile command failed due to signal", "please submit a bug report"),
    "go": ("internal compiler error:", "panic: runtime error:"),
    "kotlin": ("exception: org.jetbrains.kotlin.", "exception: java.lang.outofmemoryerror"),
    "typescript": ("error: debug failure.", "fatal error: reached heap limit"),
    "python": ("fatal python error:", "memoryerror",),
}

def _internal_failure(language: str, stdout: str, stderr: str) -> bool:
    prefixes = _INTERNAL_FAILURE_PREFIXES.get(language, ())
    return any(line.strip().casefold().startswith(prefixes)
               for output in (stdout, stderr) for line in (output or "").splitlines())

def validate_source(source: str, language: str, source_name: str="probe") -> ReferenceResult:
    lang=language.lower().replace("c++","cpp")
    exe_map={"swift":"swiftc","cpp":"clang++","go":"go","kotlin":"kotlinc","typescript":"tsc","python":"python"}
    exe=shutil.which(exe_map.get(lang,"")) if lang in exe_map else None
    if not exe:
        return ReferenceResult(lang,False,None,[],"","reference compiler unavailable",None)
    ext={"swift":".swift","cpp":".cpp","go":".go","kotlin":".kt","typescript":".ts","python":".py"}[lang]
    with tempfile.TemporaryDirectory(prefix="compiler_lab_ref_") as td:
        p=Path(td)/(source_name+ext); p.write_text(source,encoding="utf-8")
        if lang=="swift": cmd=[exe,"-typecheck",str(p)]
        elif lang=="cpp": cmd=[exe,"-std=c++23","-fsyntax-only",str(p)]
        elif lang=="go": cmd=[exe,"tool","compile",str(p)]
        elif lang=="kotlin": cmd=[exe,str(p),"-d",str(Path(td)/"out.jar")]
        elif lang=="typescript": cmd=[exe,"--noEmit","--strict","--target","ES2022",str(p)]
        else: cmd=[exe,"-m","py_compile",str(p)]
        try:
            q=subprocess.run(cmd,text=True,capture_output=True,timeout=30,cwd=td)
        except subprocess.TimeoutExpired as exc:
            return ReferenceResult(lang,True,None,cmd,_output(exc.stdout),
                                   _output(exc.stderr)+"\nreference compiler timed out after 30 seconds",_session_version(exe))
        except OSError as exc:
            return ReferenceResult(lang,True,None,cmd,"",f"reference compiler execution failed: {exc}",_session_version(exe))
        if q.returncode < 0:
            return ReferenceResult(lang,True,None,cmd,_output(q.stdout),
                                   _output(q.stderr)+f"\nreference compiler terminated by signal {-q.returncode}",_session_version(exe))
        if q.returncode > 0 and _internal_failure(lang, q.stdout, q.stderr):
            return ReferenceResult(lang,True,None,cmd,_output(q.stdout),
                                   _output(q.stderr)+"\nreference compiler internal failure detected",_session_version(exe))
        return ReferenceResult(lang,True,q.returncode==0,cmd,(q.stdout or "")[-4000:],(q.stderr or "")[-4000:],_session_version(exe))
