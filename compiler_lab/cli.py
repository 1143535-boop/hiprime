from __future__ import annotations
import argparse, json
from pathlib import Path
from .analyzer import analyze_source
from .self_audit import audit
from .probes import run_probes, infer_facts
from .typecheck import check_types
from .type_validation import run_type_validation
from .ownership import check_ownership_events
from .ownership_adapter import check_source_ownership
from .ownership_validation import run_ownership_validation
from .effect import check_effect_program
from .effect_adapter import check_source_effects
from .effect_validation import run_effect_validation
from .cfg_ssa import lower_typed_semantic_function, verify_cfg_ssa
from .cfg_validation import run_cfg_validation
from .backend import lower_cfg_to_c
from .backend_validation import run_backend_validation
from .own_language_e2e import build_own_executable
from .own_diagnostics import diagnose_own_sources
from .own_debug_map import build_own_debug_map
from .finite_contracts import verify_contract_files
from .verification_conditions import verify_plan_files
from .proof_certificates import proof_files
from .translation_validation import translation_files
from .research_math import request_file
from .symbolic_pauli import request_file as pauli_request_file
from .own_language_program import compile_own_program
from .own_language_e2e_validation import run_own_language_e2e_validation
from .own_language_program import build_own_program_executable
from .package_build import build_local_package
from .module_objects import build_local_package_incremental
from .toolchain_pin import write_native_toolchain_pin
from .package_lock import create_local_package_lock
from .post_mvp_validation import run_post_mvp_validation
from .gpc02_validation import run_gpc02_validation
from .gpc08_validation import run_gpc08_validation
from .wasm_backend import build_own_program_wasm
from .optimizer import build_optimized_program_executable
from .gpc09_validation import run_gpc09_validation
from .gpc10_validation import run_gpc10_validation

def _conflicting_output_paths(ns):
    """Detect aliased CLI outputs before any artifact or report is written."""
    names = ("exe", "emit_c", "wasm", "emit_llvm", "pin", "out")
    if ns.cmd == "own-package-lock":
        names += ("lockfile",)
    paths = [(name, Path(value)) for name in names if (value := getattr(ns, name, None)) is not None]
    from .output_paths import output_conflict
    conflict = output_conflict(paths)
    if conflict is not None:
        return ["--" + name.replace("_", "-") for name in conflict[1]]
    return None


def _input_output_conflict(ns):
    from .output_paths import output_error
    from .package_build import resolve_local_package, PackageError
    output_names = ("exe", "emit_c", "wasm", "emit_llvm", "pin", "out")
    if ns.cmd == "own-package-lock":
        output_names += ("lockfile",)
    outputs = [("--" + name.replace("_", "-"), getattr(ns, name, None)) for name in output_names]
    input_names = ("file", "manifest", "contract", "certificate", "plan", "request",
                   "abi_baseline", "toolchain_pin")
    if ns.cmd != "own-package-lock":
        input_names += ("lockfile",)
    inputs = [(name, getattr(ns, name, None)) for name in input_names]
    inputs += [("files", value) for value in getattr(ns, "files", [])]
    inputs += [("--link", value) for value in getattr(ns, "link", [])]
    conflict = output_error(outputs, inputs)
    if conflict is not None:
        return conflict
    if ns.cmd in ("own-package-build", "own-package-lock"):
        try:
            graph = resolve_local_package(Path(ns.manifest))
        except (PackageError, OSError):
            # Keep the existing package diagnostic for invalid graphs.
            return None
        inputs += [(name, graph.root / path) for name, path in graph.paths.items()]
        if getattr(ns, "incremental", False) and getattr(ns, "abi_dir", None):
            folder = Path(ns.abi_dir)
            outputs += [("abi_manifest", folder / "prime-abi.json")]
            outputs += [("abi_header:" + name, folder / "modules" / (name + ".h"))
                        for name in graph.order]
        return output_error(outputs, inputs)
    return None


def main():
    ap=argparse.ArgumentParser(prog="compiler-lab")
    sub=ap.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("analyze"); a.add_argument("--lang",required=True); a.add_argument("file"); a.add_argument("--out")
    s=sub.add_parser("self-audit"); s.add_argument("--prime-src"); s.add_argument("--out")
    p=sub.add_parser("probe"); p.add_argument("--langs",nargs="*"); p.add_argument("--out")
    t=sub.add_parser("typecheck"); t.add_argument("--lang",required=True); t.add_argument("file"); t.add_argument("--out")
    tv=sub.add_parser("type-validate"); tv.add_argument("--out")
    o=sub.add_parser("ownership-check"); o.add_argument("--lang",required=True); o.add_argument("file"); o.add_argument("--out")
    ov=sub.add_parser("ownership-validate"); ov.add_argument("--out")
    e=sub.add_parser("effect-check"); e.add_argument("file"); e.add_argument("--out")
    es=sub.add_parser("effect-source-check"); es.add_argument("--lang",required=True); es.add_argument("file"); es.add_argument("--out")
    ev=sub.add_parser("effect-validate"); ev.add_argument("--out")
    cv=sub.add_parser("cfg-validate"); cv.add_argument("--out")
    cl=sub.add_parser("cfg-lower"); cl.add_argument("file"); cl.add_argument("--out")
    bv=sub.add_parser("backend-validate"); bv.add_argument("--out")
    bl=sub.add_parser("backend-lower"); bl.add_argument("file"); bl.add_argument("--out")
    oc=sub.add_parser("own-compile"); oc.add_argument("file"); oc.add_argument("--exe",required=True); oc.add_argument("--compiler"); oc.add_argument("--emit-c"); oc.add_argument("--out")
    oe=sub.add_parser("own-e2e-validate"); oe.add_argument("--out")
    pc=sub.add_parser("own-program-compile"); pc.add_argument("files",nargs="+"); pc.add_argument("--entry",required=True); pc.add_argument("--exe",required=True); pc.add_argument("--compiler"); pc.add_argument("--emit-c"); pc.add_argument("--link",action="append",default=[],help="extra C/object/library input passed to the host linker; repeatable"); pc.add_argument("--optimize",action="store_true",help="apply verified GPC-09 SSA optimizer"); pc.add_argument("--release",action="store_true",help="build the C11 with -O2 (REV90 default; kept for compatibility)"); pc.add_argument("--debug",action="store_true",help="REV90: build the C11 with -O0 (the REV88 behaviour); traps are identical in both modes"); pc.add_argument("--out")
    od=sub.add_parser("own-diagnostics"); od.add_argument("files",nargs="+"); od.add_argument("--entry",required=True); od.add_argument("--out")
    dm=sub.add_parser("own-debug-map"); dm.add_argument("files",nargs="+"); dm.add_argument("--entry",required=True); dm.add_argument("--emit-c"); dm.add_argument("--out")
    vc=sub.add_parser("own-verify-contracts"); vc.add_argument("files",nargs="+"); vc.add_argument("--contract",required=True); vc.add_argument("--out")
    tv=sub.add_parser("own-verify-translation"); tv.add_argument("files",nargs="+"); tv.add_argument("--contract",required=True); tv.add_argument("--compiler"); tv.add_argument("--certificate"); tv.add_argument("--out")
    pk=sub.add_parser("own-proof"); pk.add_argument("files",nargs="+"); pk.add_argument("--contract",required=True); pk.add_argument("--certificate"); pk.add_argument("--out")
    vp=sub.add_parser("own-verify-vc"); vp.add_argument("files",nargs="+"); vp.add_argument("--contract",required=True); vp.add_argument("--plan"); vp.add_argument("--out")
    pb=sub.add_parser("own-package-build"); pb.add_argument("manifest"); pb.add_argument("--exe",required=True); pb.add_argument("--compiler"); pb.add_argument("--emit-c"); pb.add_argument("--cache-dir"); pb.add_argument("--incremental",action="store_true",help="PCR2-06B/06C finite scalar per-module C11 object cache"); pb.add_argument("--abi-dir",help="PCR2-06C write exported C11 headers and ABI JSON (incremental only)"); pb.add_argument("--abi-baseline",help="PCR2-06C check exported ABI against previous JSON (incremental only)"); pb.add_argument("--toolchain-pin",help="PCR2-06E verify pinned native C11 compiler profile (incremental + explicit --compiler only)"); pb.add_argument("--lockfile",help="PCR2-06F opt-in local source/toolchain/backend lockfile (explicit --compiler required)"); pb.add_argument("--verify-cache",action="store_true",help="Compare cache with a fresh build; publish only fresh artifacts"); pb.add_argument("--out")
    tp=sub.add_parser("own-toolchain-pin"); tp.add_argument("--compiler",required=True); tp.add_argument("--pin",required=True); tp.add_argument("--out")
    pk=sub.add_parser("own-package-lock"); pk.add_argument("manifest"); pk.add_argument("--compiler",required=True); pk.add_argument("--lockfile",required=True); pk.add_argument("--out")
    pv=sub.add_parser("post-mvp-validate"); pv.add_argument("--out")
    g2=sub.add_parser("gpc02-validate"); g2.add_argument("--out")
    g8=sub.add_parser("gpc08-validate"); g8.add_argument("--out")
    g9=sub.add_parser("gpc09-validate"); g9.add_argument("--out")
    g10=sub.add_parser("gpc10-validate"); g10.add_argument("--out")
    pw=sub.add_parser("own-program-wasm"); pw.add_argument("files",nargs="+"); pw.add_argument("--entry",required=True); pw.add_argument("--wasm",required=True); pw.add_argument("--emit-llvm"); pw.add_argument("--opt",choices=["0"],default="0"); pw.add_argument("--out")
    rm=sub.add_parser("research-math"); rm.add_argument("request"); rm.add_argument("--out")
    pq=sub.add_parser("research-pauli"); pq.add_argument("request"); pq.add_argument("--out")
    ns=ap.parse_args()
    conflict = _conflicting_output_paths(ns)
    if conflict is not None:
        print(json.dumps({"ok": False, "error": "conflicting_output_paths", "options": conflict}, indent=2))
        return
    input_conflict = _input_output_conflict(ns)
    if input_conflict is not None:
        print(json.dumps(input_conflict, indent=2))
        if ns.cmd in {"own-verify-contracts", "own-verify-vc", "own-proof", "own-verify-translation", "research-math", "research-pauli"}:
            raise SystemExit(1)
        return
    if ns.cmd=="analyze":
        f=Path(ns.file); obj=analyze_source(f.read_text(encoding="utf-8"),ns.lang,f.name).to_dict()
    elif ns.cmd=="self-audit": obj=audit(Path(ns.prime_src) if ns.prime_src else None)
    elif ns.cmd=="typecheck":
        f=Path(ns.file); obj=check_types(f.read_text(encoding="utf-8"),ns.lang,f.name).to_dict()
    elif ns.cmd=="type-validate": obj=run_type_validation()
    elif ns.cmd=="ownership-check":
        f=Path(ns.file); obj=check_source_ownership(f.read_text(encoding="utf-8"),ns.lang,f.name).to_dict()
    elif ns.cmd=="ownership-validate": obj=run_ownership_validation()
    elif ns.cmd=="effect-check":
        f=Path(ns.file); obj=check_effect_program(json.loads(f.read_text(encoding="utf-8")),f.name).to_dict()
    elif ns.cmd=="effect-source-check":
        f=Path(ns.file); obj=check_source_effects(f.read_text(encoding="utf-8"),ns.lang,f.name).to_dict()
    elif ns.cmd=="effect-validate": obj=run_effect_validation()
    elif ns.cmd=="cfg-validate": obj=run_cfg_validation()
    elif ns.cmd=="cfg-lower":
        f=Path(ns.file); low=lower_typed_semantic_function(json.loads(f.read_text(encoding="utf-8"))); obj=low.to_dict();
        if low.function: obj["verification"]=verify_cfg_ssa(low.function)
    elif ns.cmd=="backend-validate": obj=run_backend_validation()
    elif ns.cmd=="backend-lower":
        f=Path(ns.file); low=lower_typed_semantic_function(json.loads(f.read_text(encoding="utf-8"))); obj=low.to_dict()
        if low.function:
            b=lower_cfg_to_c(low.function); obj["backend"]=b.to_dict()
    elif ns.cmd=="own-compile":
        f=Path(ns.file); obj=build_own_executable(f.read_text(encoding="utf-8"),Path(ns.exe),source_name=f.name,compiler=ns.compiler,emit_c=Path(ns.emit_c) if ns.emit_c else None)
    elif ns.cmd=="own-e2e-validate": obj=run_own_language_e2e_validation()
    elif ns.cmd=="own-diagnostics":
        srcs={str(Path(x)):Path(x).read_text(encoding="utf-8") for x in ns.files}; obj=diagnose_own_sources(srcs,ns.entry)
    elif ns.cmd=="own-debug-map":
        srcs={str(Path(x)):Path(x).read_text(encoding="utf-8") for x in ns.files}; obj=build_own_debug_map(srcs,ns.entry)
        if ns.emit_c and obj["accepted"]:
            csrc=compile_own_program(srcs,ns.entry).artifact.source
            Path(ns.emit_c).write_text(csrc,encoding="utf-8")
            obj["generated_c_path"]=str(Path(ns.emit_c))
    elif ns.cmd=="own-verify-contracts":
        obj=verify_contract_files([Path(x) for x in ns.files],Path(ns.contract))
    elif ns.cmd=="own-verify-translation":
        obj=translation_files([Path(x) for x in ns.files],Path(ns.contract),ns.compiler,Path(ns.certificate) if ns.certificate else None)
    elif ns.cmd=="research-math": obj=request_file(Path(ns.request))
    elif ns.cmd=="research-pauli": obj=pauli_request_file(Path(ns.request))
    elif ns.cmd=="own-proof":
        obj=proof_files([Path(x) for x in ns.files],Path(ns.contract),Path(ns.certificate) if ns.certificate else None)
    elif ns.cmd=="own-verify-vc":
        obj=verify_plan_files([Path(x) for x in ns.files],Path(ns.contract),Path(ns.plan) if ns.plan else None)
    elif ns.cmd=="own-program-compile":
        srcs={str(Path(x)):Path(x).read_text(encoding="utf-8") for x in ns.files}; obj=(build_optimized_program_executable(srcs,ns.entry,Path(ns.exe),compiler=ns.compiler,emit_c=Path(ns.emit_c) if ns.emit_c else None,link_inputs=[Path(x) for x in ns.link],c_opt="-O0" if ns.debug else "-O2") if ns.optimize else build_own_program_executable(srcs,ns.entry,Path(ns.exe),compiler=ns.compiler,emit_c=Path(ns.emit_c) if ns.emit_c else None,link_inputs=[Path(x) for x in ns.link],c_opt="-O0" if ns.debug else "-O2"))
    elif ns.cmd=="own-toolchain-pin": obj=write_native_toolchain_pin(ns.compiler,Path(ns.pin))
    elif ns.cmd=="own-package-lock": obj=create_local_package_lock(Path(ns.manifest), Path(ns.lockfile), compiler=ns.compiler)
    elif ns.cmd=="own-package-build":
        if not ns.incremental and (ns.abi_dir or ns.abi_baseline or ns.toolchain_pin):
            ap.error("--abi-dir/--abi-baseline/--toolchain-pin require --incremental")
        if ns.incremental:
            obj=build_local_package_incremental(Path(ns.manifest), Path(ns.exe), compiler=ns.compiler, emit_c=Path(ns.emit_c) if ns.emit_c else None, cache_dir=Path(ns.cache_dir) if ns.cache_dir else None, abi_dir=Path(ns.abi_dir) if ns.abi_dir else None, abi_baseline=Path(ns.abi_baseline) if ns.abi_baseline else None, toolchain_pin=Path(ns.toolchain_pin) if ns.toolchain_pin else None, lockfile=Path(ns.lockfile) if ns.lockfile else None, verify_cache=ns.verify_cache)
        else:
            obj=build_local_package(Path(ns.manifest), Path(ns.exe), compiler=ns.compiler, emit_c=Path(ns.emit_c) if ns.emit_c else None, cache_dir=Path(ns.cache_dir) if ns.cache_dir else None, lockfile=Path(ns.lockfile) if ns.lockfile else None, verify_cache=ns.verify_cache)
    elif ns.cmd=="post-mvp-validate": obj=run_post_mvp_validation()
    elif ns.cmd=="gpc02-validate": obj=run_gpc02_validation()
    elif ns.cmd=="gpc08-validate": obj=run_gpc08_validation()
    elif ns.cmd=="gpc09-validate": obj=run_gpc09_validation()
    elif ns.cmd=="gpc10-validate": obj=run_gpc10_validation()
    elif ns.cmd=="own-program-wasm":
        srcs={str(Path(x)):Path(x).read_text(encoding="utf-8") for x in ns.files}; obj=build_own_program_wasm(srcs,ns.entry,Path(ns.wasm),optimization=ns.opt,emit_llvm=Path(ns.emit_llvm) if ns.emit_llvm else None)
    else:
        rep=run_probes(ns.langs); obj={"report":rep,"inferred_facts":infer_facts(rep)}
    text=json.dumps(obj,ensure_ascii=False,indent=2)
    if ns.out: Path(ns.out).write_text(text+"\n",encoding="utf-8")
    print(text)
    if ns.cmd in {"own-verify-contracts", "own-verify-vc", "own-proof", "own-verify-translation"} and not obj.get("proved"): raise SystemExit(1)
    if ns.cmd in {"research-math", "research-pauli"} and not obj.get("ok"): raise SystemExit(1)
if __name__=="__main__": main()
