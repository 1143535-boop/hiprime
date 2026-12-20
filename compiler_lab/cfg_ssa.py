from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any
from .c11_checked_int import eval_checked_int64, validate_int64_argument


@dataclass
class CFGDiagnostic:
    code: str
    severity: str
    message: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class SSAValue:
    id: str
    source_name: str | None
    type: str
    ownership: str = "value"
    effects: tuple[str, ...] = ()
    def_block: str = ""
    def_index: int = -1
    kind: str = "instruction"  # param | instruction | phi


@dataclass
class Instruction:
    op: str
    result: str | None = None
    args: list[str] = field(default_factory=list)
    literal: Any = None
    annotations: dict[str, Any] = field(default_factory=dict)
    phi_inputs: dict[str, str] = field(default_factory=dict)


@dataclass
class Terminator:
    kind: str  # jump | branch | return
    target: str | None = None
    true: str | None = None
    false: str | None = None
    cond: str | None = None
    value: str | None = None


@dataclass
class BasicBlock:
    id: str
    instructions: list[Instruction] = field(default_factory=list)
    terminator: Terminator | None = None


@dataclass
class CFGFunction:
    name: str
    params: list[str]
    return_type: str
    function_effects: tuple[str, ...]
    entry: str
    blocks: list[BasicBlock]
    values: dict[str, SSAValue]
    source_contract: str = "TYPED_SEMANTIC_IR_R1"
    cfg_contract: str = "CFG_SSA_SUBSET_R1"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class LoweringReport:
    function: CFGFunction | None
    diagnostics: list[CFGDiagnostic] = field(default_factory=list)
    unsupported: list[dict[str, Any]] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return self.function is not None and not self.unsupported and not any(d.severity == "error" for d in self.diagnostics)

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract":"CFG_SSA_SUBSET_R1",
            "accepted":self.accepted,
            "function":self.function.to_dict() if self.function else None,
            "diagnostics":[asdict(x) for x in self.diagnostics],
            "unsupported":self.unsupported,
        }


class _Lowerer:
    def __init__(self, fn: dict[str, Any]):
        self.fn = fn
        self.blocks: list[BasicBlock] = []
        self.by_id: dict[str, BasicBlock] = {}
        self.values: dict[str, SSAValue] = {}
        self.diags: list[CFGDiagnostic] = []
        self.unsupported: list[dict[str, Any]] = []
        self.block_n = 0
        self.value_n = 0
        self.entry = self._new_block("entry")
        self.env: dict[str, str] = {}
        self.param_values: list[str] = []
        for p in fn.get("params", []):
            name=p["name"]
            vid=self._new_value(name,p.get("type","Unknown"),p.get("ownership","value"),tuple(p.get("effects",())),self.entry.id,-1,"param")
            self.env[name]=vid
            self.param_values.append(vid)

    def _new_block(self, stem: str) -> BasicBlock:
        bid=f"b{self.block_n}_{stem}"; self.block_n += 1
        b=BasicBlock(bid); self.blocks.append(b); self.by_id[bid]=b; return b

    def _new_value(self, source: str | None, typ: str, ownership: str, effects: tuple[str,...], block: str, idx: int, kind: str="instruction") -> str:
        vid=f"v{self.value_n}"; self.value_n += 1
        self.values[vid]=SSAValue(vid,source,typ,ownership,effects,block,idx,kind)
        return vid

    def _emit(self, block: BasicBlock, op: str, args: list[str], *, source: str | None, typ: str, ownership="value", effects: tuple[str,...]=(), literal=None) -> str:
        idx=len(block.instructions)
        vid=self._new_value(source,typ,ownership,effects,block.id,idx)
        block.instructions.append(Instruction(op,vid,args,literal,{"type":typ,"ownership":ownership,"effects":list(effects)}))
        return vid

    def _expr(self, block: BasicBlock, expr: dict[str, Any], env: dict[str,str]) -> str | None:
        if not isinstance(expr,dict):
            self.unsupported.append({"kind":"expression","value":repr(expr)}); return None
        op=expr.get("op")
        if op=="var":
            name=expr.get("name")
            if name not in env:
                self.diags.append(CFGDiagnostic("USE_BEFORE_DEF","error",f"{name} has no reaching definition",{"name":name,"block":block.id}))
                return None
            return env[name]
        if op=="const":
            typ=expr.get("type","Unknown")
            return self._emit(block,"const",[],source=None,typ=typ,ownership=expr.get("ownership","value"),effects=tuple(expr.get("effects",())),literal=expr.get("value"))
        if op=="text_const":
            return self._emit(block,"text_const",[],source=None,typ="Text",ownership="value",literal=list(expr.get("bytes",[])))
        if op=="bytes_new":
            args=[]
            for x in expr.get("items",[]):
                v=self._expr(block,x,env)
                if v is None: return None
                args.append(v)
            return self._emit(block,"bytes_new",args,source=None,typ="Bytes",ownership="value",literal={"capacity":int(expr.get("capacity",64))})
        if op in {"bytes_len","text_byte_len","text_scalar_len"}:
            base=self._expr(block,expr.get("base",{}),env)
            if base is None: return None
            return self._emit(block,op,[base],source=None,typ="Int",ownership="value")
        if op in {"bytes_at","text_scalar_at"}:
            base=self._expr(block,expr.get("base",{}),env); idx=self._expr(block,expr.get("index",{}),env)
            if base is None or idx is None: return None
            return self._emit(block,op,[base,idx],source=None,typ="Int",ownership="value")
        if op=="text_to_bytes":
            base=self._expr(block,expr.get("base",{}),env)
            if base is None: return None
            return self._emit(block,"text_to_bytes",[base],source=None,typ="Bytes",ownership="value")
        if op=="text_from_bytes":
            base=self._expr(block,expr.get("bytes",{}),env)
            if base is None: return None
            return self._emit(block,"text_from_bytes",[base],source=None,typ="Option<Text>",ownership="value")
        if op in {"file_open_read","file_open_write"}:
            path=self._expr(block,expr.get("path",{}),env)
            if path is None: return None
            return self._emit(block,op,[path],source=None,typ="Outcome<File, FileError>",ownership="owned",effects=("io","throw:FileError"))
        if op=="file_read_all":
            fh=self._expr(block,expr.get("file",{}),env)
            if fh is None: return None
            return self._emit(block,op,[fh],source=None,typ="Outcome<Bytes, FileError>",ownership="value",effects=("io","throw:FileError"))
        if op=="file_write_all":
            fh=self._expr(block,expr.get("file",{}),env); data=self._expr(block,expr.get("bytes",{}),env)
            if fh is None or data is None: return None
            return self._emit(block,op,[fh,data],source=None,typ="Outcome<Int, FileError>",ownership="value",effects=("io","throw:FileError"))
        if op in {"add","sub","mul","div","rem","band","bor","bxor","shl","shr","eq","ne","lt","le","gt","ge"}:
            raw=expr.get("args",[])
            if len(raw)!=2:
                self.unsupported.append({"kind":"arity","op":op,"args":raw}); return None
            args=[]
            for x in raw:
                v=self._expr(block,x,env)
                if v is None: return None
                args.append(v)
            typ=expr.get("type","Bool" if op in {"eq","ne","lt","le","gt","ge"} else "Unknown")
            return self._emit(block,op,args,source=None,typ=typ,ownership=expr.get("ownership","value"),effects=tuple(expr.get("effects",())))
        if op=="spawn":
            raw=expr.get("args",[]); args=[]
            for x in raw:
                v=self._expr(block,x,env)
                if v is None: return None
                args.append(v)
            callee=expr.get("callee")
            if not isinstance(callee,str) or not callee:
                self.unsupported.append({"kind":"spawn_target","callee":callee}); return None
            typ=expr.get("type","Unknown")
            return self._emit(block,"spawn",args,source=None,typ=typ,ownership="task",effects=tuple(expr.get("effects",())),literal=callee)
        if op=="await":
            task=self._expr(block,expr.get("task",{}),env)
            if task is None: return None
            callee=expr.get("callee")
            typ=expr.get("type","Unknown")
            return self._emit(block,"await",[task],source=None,typ=typ,ownership="value",effects=tuple(expr.get("effects",())),literal=callee)
        if op=="call":
            raw=expr.get("args",[])
            args=[]
            for x in raw:
                v=self._expr(block,x,env)
                if v is None: return None
                args.append(v)
            callee=expr.get("callee")
            if not isinstance(callee,str) or not callee:
                self.unsupported.append({"kind":"call_target","callee":callee}); return None
            typ=expr.get("type","Unknown")
            return self._emit(block,"call",args,source=None,typ=typ,ownership=expr.get("ownership","value"),effects=tuple(expr.get("effects",())),literal=callee)
        if op=="record":
            args=[]
            for x in expr.get("args",[]):
                v=self._expr(block,x,env)
                if v is None: return None
                args.append(v)
            typ=expr.get("type","Unknown")
            fields=list(expr.get("fields",[]))
            return self._emit(block,"record",args,source=None,typ=typ,ownership=expr.get("ownership","value"),effects=tuple(expr.get("effects",())),literal={"fields":fields})
        if op=="field":
            base=self._expr(block,expr.get("base",{}),env)
            if base is None: return None
            typ=expr.get("type","Unknown")
            return self._emit(block,"field",[base],source=None,typ=typ,ownership=expr.get("ownership","value"),effects=tuple(expr.get("effects",())),literal={"field":expr.get("field"),"field_index":int(expr.get("field_index",-1)),"record_type":expr.get("record_type")})
        if op=="array":
            args=[]
            for x in expr.get("items",[]):
                v=self._expr(block,x,env)
                if v is None: return None
                args.append(v)
            typ=expr.get("type","Unknown")
            return self._emit(block,"array",args,source=None,typ=typ,ownership=expr.get("ownership","value"),effects=tuple(expr.get("effects",())),literal={"length":int(expr.get("length",len(args))),"element_type":expr.get("element_type")})
        if op=="index":
            base=self._expr(block,expr.get("base",{}),env); idx=self._expr(block,expr.get("index",{}),env)
            if base is None or idx is None: return None
            typ=expr.get("type","Unknown")
            return self._emit(block,"index",[base,idx],source=None,typ=typ,ownership=expr.get("ownership","value"),effects=tuple(expr.get("effects",())),literal={"length":int(expr.get("length",0))})
        if op=="vec_new":
            args=[]
            for x in expr.get("items",[]):
                v=self._expr(block,x,env)
                if v is None: return None
                args.append(v)
            return self._emit(block,"vec_new",args,source=None,typ=expr.get("type","Unknown"),ownership="owned",literal={"element_type":expr.get("element_type")})
        if op=="vec_push":
            vec=self._expr(block,expr.get("vec",{}),env); val=self._expr(block,expr.get("value",{}),env)
            if vec is None or val is None: return None
            return self._emit(block,"vec_push",[vec,val],source=None,typ="Void",ownership="effect",literal={"element_type":expr.get("element_type")})
        if op=="vec_pop":
            vec=self._expr(block,expr.get("vec",{}),env)
            if vec is None: return None
            return self._emit(block,"vec_pop",[vec],source=None,typ=expr.get("type","Unknown"),ownership="value")
        if op=="vec_set":
            vec=self._expr(block,expr.get("vec",{}),env); idx=self._expr(block,expr.get("index",{}),env); val=self._expr(block,expr.get("value",{}),env)
            if vec is None or idx is None or val is None: return None
            return self._emit(block,"vec_set",[vec,idx,val],source=None,typ="Void",ownership="effect")
        if op=="slice_borrow":
            vec=self._expr(block,expr.get("vec",{}),env); start=self._expr(block,expr.get("start",{}),env); length=self._expr(block,expr.get("length",{}),env)
            if vec is None or start is None or length is None: return None
            return self._emit(block,"slice_borrow",[vec,start,length],source=None,typ=expr.get("type","Unknown"),ownership="borrow",literal={"mode":expr.get("mode"),"owner":expr.get("owner")})
        if op=="iter_start":
            vec=self._expr(block,expr.get("vec",{}),env)
            if vec is None: return None
            return self._emit(block,"iter_start",[vec],source=None,typ="ReadIter<Int>",ownership="borrow")
        if op=="iter_next":
            it=self._expr(block,expr.get("iter",{}),env)
            if it is None: return None
            return self._emit(block,"iter_next",[it],source=None,typ="Option<Int>",ownership="value")
        if op=="slice_release":
            sl=self._expr(block,expr.get("slice",{}),env)
            if sl is None: return None
            return self._emit(block,"slice_release",[sl],source=None,typ="Void",ownership="effect",literal={"owner":expr.get("owner"),"mode":expr.get("mode")})
        if op=="slice_set":
            sl=self._expr(block,expr.get("slice",{}),env); idx=self._expr(block,expr.get("index",{}),env); val=self._expr(block,expr.get("value",{}),env)
            if sl is None or idx is None or val is None: return None
            return self._emit(block,"slice_set",[sl,idx,val],source=None,typ="Void",ownership="effect")
        if op=="collection_len":
            base=self._expr(block,expr.get("base",{}),env)
            if base is None: return None
            return self._emit(block,"collection_len",[base],source=None,typ="Int",ownership="value")
        if op in {"vec_index","slice_index"}:
            base=self._expr(block,expr.get("base",{}),env); idx=self._expr(block,expr.get("index",{}),env)
            if base is None or idx is None: return None
            return self._emit(block,op,[base,idx],source=None,typ=expr.get("type","Unknown"),ownership="value")
        if op=="variant":
            args=[]
            if "payload" in expr:
                v=self._expr(block,expr["payload"],env)
                if v is None: return None
                args.append(v)
            typ=expr.get("type","Unknown")
            lit={"tag":int(expr.get("tag",-1)),"variant":expr.get("variant")}
            return self._emit(block,"variant",args,source=None,typ=typ,ownership=expr.get("ownership","value"),effects=tuple(expr.get("effects",())),literal=lit)
        self.unsupported.append({"kind":"expression_op","op":op}); return None

    def _assigned_visible(self, stmts: list[dict[str,Any]], visible: set[str]) -> set[str]:
        out: set[str] = set()
        for stmt in stmts:
            op = stmt.get("op")
            if op == "assign" and stmt.get("name") in visible:
                out.add(stmt.get("name"))
            elif op == "if":
                out |= self._assigned_visible(stmt.get("then", []), visible)
                out |= self._assigned_visible(stmt.get("else", []), visible)
            elif op in {"while","for"}:
                out |= self._assigned_visible(stmt.get("body", []), visible)
            elif op == "match":
                for arm in stmt.get("arms", []):
                    out |= self._assigned_visible(arm.get("body", []), visible)
        return out

    def _finalize_files(self, block: BasicBlock, env: dict[str,str], names: set[str] | None = None) -> None:
        chosen=sorted((names if names is not None else set(env.keys())))
        seen=set()
        for name in reversed(chosen):
            vid=env.get(name)
            if not vid or vid in seen: continue
            meta=self.values.get(vid)
            if meta is not None and meta.type == "File":
                self._emit(block,"file_finalize",[vid],source=None,typ="Void",ownership="effect",effects=("io",))
                seen.add(vid)

    def _lower_seq(self, stmts: list[dict[str,Any]], block: BasicBlock, env: dict[str,str]) -> tuple[BasicBlock,dict[str,str],bool]:
        terminated=False
        for stmt in stmts:
            if terminated:
                self.unsupported.append({"kind":"unreachable_statement","stmt":stmt}); break
            op=stmt.get("op")
            if op in {"let","assign"}:
                name=stmt.get("name")
                if op=="assign" and name not in env:
                    self.diags.append(CFGDiagnostic("ASSIGN_BEFORE_DEF","error",f"{name} assigned before definition",{"name":name,"block":block.id}))
                    continue
                value=self._expr(block,stmt.get("value",{}),env)
                if value is None: continue
                src=self.values[value]
                expected=stmt.get("type",src.type)
                if src.type!=expected:
                    self.diags.append(CFGDiagnostic("TYPED_IR_MISMATCH","error",f"{name}: {src.type} does not match {expected}",{"name":name,"actual":src.type,"expected":expected}))
                    continue
                # Binding gets its own SSA copy node so annotations remain explicit and auditable.
                own=stmt.get("ownership",src.ownership); eff=tuple(stmt.get("effects",src.effects))
                if op=="let" and expected.startswith("Task<"):
                    src.source_name=name; src.ownership="task"; env[name]=value
                else:
                    bound=self._emit(block,"bind" if op=="let" else "assign",[value],source=name,typ=expected,ownership=own,effects=eff)
                    env[name]=bound
            elif op=="vec_reinit":
                name=stmt.get("name")
                dst=env.get(name)
                fresh=stmt.get("value",{})
                if (dst is None or self.values[dst].type != "Vec<Int>"
                        or self.values[dst].ownership != "owned"
                        or fresh.get("op") not in {"vec_new", "call"} or fresh.get("type") != "Vec<Int>"):
                    self.diags.append(CFGDiagnostic("INVALID_VEC_REINIT","error",f"invalid Vec reinitialization of {name}"))
                    continue
                src=self._expr(block,fresh,env)
                if src is not None:
                    self._emit(block,"vec_reinit",[dst,src],source=None,typ="Void",ownership="effect")
            elif op=="expr":
                self._expr(block,stmt.get("value",{}),env)
            elif op=="task_cancel":
                task=self._expr(block,stmt.get("task",{}),env)
                if task is not None:
                    self._emit(block,"task_cancel",[task],source=None,typ="Void",ownership="value",effects=(),literal=stmt.get("callee"))
            elif op=="if":
                cond=self._expr(block,stmt.get("cond",{}),env)
                if cond is None: continue
                if self.values[cond].type!="Bool":
                    self.diags.append(CFGDiagnostic("NON_BOOL_BRANCH","error","branch condition must be Bool",{"actual":self.values[cond].type}))
                then_b=self._new_block("then"); else_b=self._new_block("else"); merge_b=self._new_block("merge")
                block.terminator=Terminator("branch",true=then_b.id,false=else_b.id,cond=cond)
                then_end,then_env,then_term=self._lower_seq(stmt.get("then",[]),then_b,dict(env))
                else_end,else_env,else_term=self._lower_seq(stmt.get("else",[]),else_b,dict(env))
                preds=[]
                if not then_term:
                    self._finalize_files(then_end,then_env,set(then_env)-set(env))
                    then_end.terminator=Terminator("jump",target=merge_b.id); preds.append((then_end.id,then_env))
                if not else_term:
                    self._finalize_files(else_end,else_env,set(else_env)-set(env))
                    else_end.terminator=Terminator("jump",target=merge_b.id); preds.append((else_end.id,else_env))
                if not preds:
                    if merge_b in self.blocks: self.blocks.remove(merge_b)
                    self.by_id.pop(merge_b.id,None)
                    return block,dict(env),True
                merged=dict(env)
                # Only names visible before the branch may escape it. Block-local declarations die at the block boundary.
                names=set(env.keys())
                for name in sorted(names):
                    incoming={pred:e[name] for pred,e in preds if name in e}
                    if len(incoming)!=len(preds):
                        self.diags.append(CFGDiagnostic("PARTIAL_BRANCH_DEF","error",f"{name} is not defined on all reaching branches",{"name":name,"preds":[p for p,_ in preds]}))
                        continue
                    vals=list(incoming.values())
                    if all(v==vals[0] for v in vals):
                        merged[name]=vals[0]; continue
                    metas=[self.values[v] for v in vals]
                    if len({m.type for m in metas})!=1 or len({m.ownership for m in metas})!=1 or len({m.effects for m in metas})!=1:
                        self.diags.append(CFGDiagnostic("PHI_ANNOTATION_MISMATCH","error",f"{name} branch annotations differ",{"name":name}))
                        continue
                    idx=len(merge_b.instructions)
                    vid=self._new_value(name,metas[0].type,metas[0].ownership,metas[0].effects,merge_b.id,idx,"phi")
                    merge_b.instructions.append(Instruction("phi",vid,[],annotations={"type":metas[0].type,"ownership":metas[0].ownership,"effects":list(metas[0].effects)},phi_inputs=incoming))
                    merged[name]=vid
                block=merge_b; env=merged
            elif op=="match":
                value=self._expr(block,stmt.get("value",{}),env)
                if value is None: continue
                arms=list(stmt.get("arms",[]))
                if not arms:
                    self.diags.append(CFGDiagnostic("EMPTY_MATCH","error","match has no arms")); continue
                merge_b=self._new_block("match_merge")
                preds=[]; test_block=block
                for i,arm in enumerate(arms):
                    arm_b=self._new_block(f"match_{arm.get('variant','arm')}")
                    if i < len(arms)-1:
                        next_b=self._new_block("match_next")
                        check=self._emit(test_block,"variant_is",[value],source=None,typ="Bool",literal=int(arm.get("tag",-1)))
                        test_block.terminator=Terminator("branch",true=arm_b.id,false=next_b.id,cond=check)
                    else:
                        test_block.terminator=Terminator("jump",target=arm_b.id)
                        next_b=None
                    arm_env=dict(env)
                    bind=arm.get("bind"); payload_type=arm.get("payload_type")
                    if bind and payload_type:
                        payload=self._emit(arm_b,"variant_payload",[value],source=bind,typ=payload_type,literal=int(arm.get("tag",-1)))
                        arm_env[bind]=payload
                    arm_end,arm_env,arm_term=self._lower_seq(arm.get("body",[]),arm_b,arm_env)
                    if not arm_term:
                        self._finalize_files(arm_end,arm_env,set(arm_env)-set(env))
                        arm_end.terminator=Terminator("jump",target=merge_b.id); preds.append((arm_end.id,arm_env))
                    if next_b is not None:
                        test_block=next_b
                if not preds:
                    if merge_b in self.blocks: self.blocks.remove(merge_b)
                    self.by_id.pop(merge_b.id,None)
                    return block,dict(env),True
                merged=dict(env)
                for name in sorted(env):
                    incoming={pred:e[name] for pred,e in preds if name in e}
                    if len(incoming)!=len(preds):
                        self.diags.append(CFGDiagnostic("PARTIAL_MATCH_DEF","error",f"{name} is not defined on all reaching match arms",{"name":name}))
                        continue
                    vals=list(incoming.values())
                    if all(v==vals[0] for v in vals):
                        merged[name]=vals[0]; continue
                    metas=[self.values[v] for v in vals]
                    if len({m.type for m in metas})!=1 or len({m.ownership for m in metas})!=1 or len({m.effects for m in metas})!=1:
                        self.diags.append(CFGDiagnostic("PHI_ANNOTATION_MISMATCH","error",f"{name} match annotations differ",{"name":name}))
                        continue
                    idx=len(merge_b.instructions)
                    vid=self._new_value(name,metas[0].type,metas[0].ownership,metas[0].effects,merge_b.id,idx,"phi")
                    merge_b.instructions.append(Instruction("phi",vid,[],annotations={"type":metas[0].type,"ownership":metas[0].ownership,"effects":list(metas[0].effects)},phi_inputs=incoming))
                    merged[name]=vid
                block=merge_b; env=merged
            elif op=="for":
                # One loop primitive: for expands into the existing while/match
                # control flow, with Option.some/none returned by iter_next.
                used=set(env)
                def fresh(stem):
                    i=0
                    while f"__prime_{stem}_{i}" in used: i+=1
                    name=f"__prime_{stem}_{i}"; used.add(name); return name
                it_name=fresh("for_iter"); active_name=fresh("for_active")
                expanded=[
                    {"op":"let","name":it_name,"type":"ReadIter<Int>","ownership":"borrow","value":stmt["iter"]},
                    {"op":"let","name":active_name,"type":"Bool","ownership":"owned","value":{"op":"const","type":"Bool","value":True}},
                    {"op":"while","cond":{"op":"var","name":active_name,"type":"Bool"},"body":[
                        {"op":"match","value":{"op":"iter_next","iter":{"op":"var","name":it_name},"type":"Option<Int>"},"type":"Option<Int>","arms":[
                            {"variant":"some","tag":1,"bind":stmt["item"],"payload_type":"Int","body":stmt["body"]},
                            {"variant":"none","tag":0,"bind":None,"payload_type":None,"body":[
                                {"op":"assign","name":active_name,"type":"Bool","ownership":"owned","value":{"op":"const","type":"Bool","value":False}}
                            ]}
                        ]}
                    ]}
                ]
                block,generated,terminated=self._lower_seq(expanded,block,dict(env))
                env={name:generated.get(name,value) for name,value in env.items()}
            elif op=="while":
                visible=set(env.keys())
                carried=sorted(self._assigned_visible(stmt.get("body",[]),visible))
                preheader=block
                header=self._new_block("loop_header"); body_b=self._new_block("loop_body"); exit_b=self._new_block("loop_exit")
                preheader.terminator=Terminator("jump",target=header.id)
                header_env=dict(env)
                phi_by_name: dict[str, Instruction] = {}
                for name in carried:
                    incoming={preheader.id:env[name]}
                    meta=self.values[env[name]]; idx=len(header.instructions)
                    vid=self._new_value(name,meta.type,meta.ownership,meta.effects,header.id,idx,"phi")
                    ins=Instruction("phi",vid,[],annotations={"type":meta.type,"ownership":meta.ownership,"effects":list(meta.effects)},phi_inputs=incoming)
                    header.instructions.append(ins); header_env[name]=vid; phi_by_name[name]=ins
                cond=self._expr(header,stmt.get("cond",{}),header_env)
                if cond is None:
                    return exit_b,dict(header_env),False
                if self.values[cond].type!="Bool":
                    self.diags.append(CFGDiagnostic("NON_BOOL_LOOP","error","while condition must be Bool",{"actual":self.values[cond].type}))
                header.terminator=Terminator("branch",true=body_b.id,false=exit_b.id,cond=cond)
                body_end,body_env,body_term=self._lower_seq(stmt.get("body",[]),body_b,dict(header_env))
                if not body_term:
                    self._finalize_files(body_end,body_env,set(body_env)-set(header_env))
                    body_end.terminator=Terminator("jump",target=header.id)
                    for name,ins in phi_by_name.items():
                        ins.phi_inputs[body_end.id]=body_env.get(name,header_env[name])
                # Loop-local declarations never escape; outer assigned values are represented by header phis.
                env=dict(header_env); block=exit_b
            elif op=="return":
                val=self._expr(block,stmt.get("value",{}),env) if "value" in stmt else None
                expected=self.fn.get("return_type","Void")
                actual="Void" if val is None else self.values[val].type
                if actual!=expected:
                    self.diags.append(CFGDiagnostic("RETURN_TYPE_MISMATCH","error",f"return {actual} != {expected}",{"actual":actual,"expected":expected}))
                self._finalize_files(block,env)
                block.terminator=Terminator("return",value=val); terminated=True
            else:
                self.unsupported.append({"kind":"statement_op","op":op})
        return block,env,terminated

    def run(self) -> LoweringReport:
        end,_,term=self._lower_seq(self.fn.get("body",[]),self.entry,self.env)
        if not term:
            if self.fn.get("return_type","Void")=="Void":
                self._finalize_files(end,self.env)
                end.terminator=Terminator("return")
            else: self.diags.append(CFGDiagnostic("MISSING_RETURN","error","non-Void function has a reachable path without return"))
        f=CFGFunction(self.fn.get("name","<anon>"),list(self.param_values),self.fn.get("return_type","Void"),tuple(self.fn.get("effects",())),self.entry.id,self.blocks,self.values)
        return LoweringReport(f,self.diags,self.unsupported)


def lower_typed_semantic_function(fn: dict[str,Any]) -> LoweringReport:
    return _Lowerer(fn).run()


def _edges(fn: CFGFunction) -> tuple[dict[str,set[str]],dict[str,set[str]]]:
    succ={b.id:set() for b in fn.blocks}; pred={b.id:set() for b in fn.blocks}
    for b in fn.blocks:
        t=b.terminator
        if not t: continue
        targets=[]
        if t.kind=="jump" and t.target: targets=[t.target]
        elif t.kind=="branch": targets=[x for x in (t.true,t.false) if x]
        for x in targets:
            if x in pred:
                succ[b.id].add(x); pred[x].add(b.id)
    return succ,pred


def compute_dominators(fn: CFGFunction) -> dict[str,set[str]]:
    """Full dominator sets (same result as the REV88 maximal-fixpoint iteration).

    REV89: reachable blocks use Cooper-Harvey-Kennedy immediate dominators in reverse
    postorder, then dom(n) = {n} | dom(idom(n)). REV88 iterated full sets in string order
    ("b10" < "b2"), which grew ~n^2.4 (1600 sequential branches: 10 s). The fixpoint is
    unique, so only cost changes. Unreachable blocks (whose predecessors are unreachable)
    keep the original iteration verbatim.
    """
    succ,pred=_edges(fn); nodes={b.id for b in fn.blocks}
    if fn.entry not in nodes:
        return _compute_dominators_iterative(nodes, pred, fn.entry, nodes)
    order: list[str]=[]; seen={fn.entry}; stack=[(fn.entry, iter(sorted(succ[fn.entry])))]
    while stack:
        n,it=stack[-1]
        for m in it:
            if m in nodes and m not in seen:
                seen.add(m); stack.append((m, iter(sorted(succ[m])))); break
        else:
            stack.pop(); order.append(n)
    rpo=list(reversed(order)); index={n:i for i,n in enumerate(rpo)}
    if any(p not in seen for n in rpo for p in pred[n]):
        # A reachable block with an unreachable predecessor: the REV88 fixpoint intersects
        # that predecessor's set too, so keep the original iteration for exact equality.
        return _compute_dominators_iterative(nodes, pred, fn.entry, nodes)
    idom: dict[str,str]={fn.entry:fn.entry}
    def intersect(a: str, b: str) -> str:
        while a!=b:
            while index[a]>index[b]: a=idom[a]
            while index[b]>index[a]: b=idom[b]
        return a
    changed=True
    while changed:
        changed=False
        for n in rpo[1:]:
            ps=[p for p in pred[n] if p in idom]
            if not ps: continue
            new=ps[0]
            for p in ps[1:]: new=intersect(p,new)
            if idom.get(n)!=new: idom[n]=new; changed=True
    dom: dict[str,set[str]]={fn.entry:{fn.entry}}
    for n in rpo[1:]:
        d=set(dom[idom[n]]); d.add(n); dom[n]=d
    rest=nodes-set(dom)
    if rest:
        dom.update(_compute_dominators_iterative(rest, pred, fn.entry, nodes))
    return dom


def _compute_dominators_iterative(subset: set[str], pred: dict[str,set[str]], entry: str, nodes: set[str]) -> dict[str,set[str]]:
    dom={n:({n} if n==entry else set(nodes)) for n in subset}
    changed=True
    while changed:
        changed=False
        for n in sorted(subset):
            if n==entry: continue
            ps=pred[n]
            new={n} if not ps else {n}|set.intersection(*(dom[p] for p in ps))
            if new!=dom[n]: dom[n]=new; changed=True
    return dom


def verify_cfg_ssa(fn: CFGFunction, *, include_maps: bool = True) -> dict[str,Any]:
    """REV90: include_maps=False skips only the O(n^2) sorted dominator/edge maps in the report
    (G2 closure: compute what the consumer needs). Acceptance and diagnostics are identical."""
    diags: list[CFGDiagnostic]=[]
    by={b.id:b for b in fn.blocks}; succ,pred=_edges(fn); dom=compute_dominators(fn)
    if fn.entry not in by: diags.append(CFGDiagnostic("MISSING_ENTRY","error","entry block missing"))
    for b in fn.blocks:
        if b.terminator is None: diags.append(CFGDiagnostic("MISSING_TERMINATOR","error",f"{b.id} missing terminator"))
        elif b.terminator.kind not in {"jump","branch","return"}: diags.append(CFGDiagnostic("BAD_TERMINATOR","error",f"{b.id} has unsupported terminator"))
        for target in succ[b.id]:
            if target not in by: diags.append(CFGDiagnostic("BAD_EDGE","error",f"edge {b.id}->{target} missing target"))
    # Definitions from explicit value table plus instruction identity.
    seen=set()
    for vid,v in fn.values.items():
        if vid in seen: diags.append(CFGDiagnostic("MULTI_DEF","error",f"{vid} defined multiple times"))
        seen.add(vid)
        if v.def_block not in by: diags.append(CFGDiagnostic("BAD_DEF_BLOCK","error",f"{vid} def block missing"))
    order={}
    for b in fn.blocks:
        for i,ins in enumerate(b.instructions):
            if ins.result:
                order[ins.result]=(b.id,i)
                if ins.result not in fn.values: diags.append(CFGDiagnostic("VALUE_TABLE_MISSING","error",f"{ins.result} missing value metadata"))
                else:
                    meta=fn.values[ins.result]
                    anns=ins.annotations
                    if meta.type!=anns.get("type") or meta.ownership!=anns.get("ownership") or list(meta.effects)!=anns.get("effects",[]):
                        diags.append(CFGDiagnostic("ANNOTATION_LOSS","error",f"{ins.result} metadata differs from instruction annotations"))
            if ins.op=="phi":
                if set(ins.phi_inputs)!=pred[b.id]:
                    diags.append(CFGDiagnostic("PHI_PREDECESSOR_MISMATCH","error",f"phi in {b.id} does not match predecessors",{"expected":sorted(pred[b.id]),"actual":sorted(ins.phi_inputs)}))
                for p,u in ins.phi_inputs.items():
                    if u not in fn.values:
                        diags.append(CFGDiagnostic("UNKNOWN_USE","error",f"phi uses unknown {u}")); continue
                    d=fn.values[u].def_block
                    if d not in dom.get(p,set()):
                        diags.append(CFGDiagnostic("NON_DOMINATING_DEF","error",f"{u} does not dominate predecessor {p}"))
            else:
                for u in ins.args:
                    if u not in fn.values:
                        diags.append(CFGDiagnostic("UNKNOWN_USE","error",f"instruction uses unknown {u}")); continue
                    dv=fn.values[u]; d=dv.def_block
                    if d==b.id and dv.kind!="param" and dv.def_index>=i:
                        diags.append(CFGDiagnostic("USE_BEFORE_DEF","error",f"{u} used before definition in {b.id}"))
                    elif d!=b.id and d not in dom.get(b.id,set()):
                        diags.append(CFGDiagnostic("NON_DOMINATING_DEF","error",f"{u} from {d} does not dominate {b.id}"))
        t=b.terminator
        for u in ([t.cond] if t and t.cond else []) + ([t.value] if t and t.value else []):
            if u not in fn.values:
                diags.append(CFGDiagnostic("UNKNOWN_USE","error",f"terminator uses unknown {u}")); continue
            dv=fn.values[u]; d=dv.def_block
            # all instructions precede terminator in same block
            if d!=b.id and d not in dom.get(b.id,set()):
                diags.append(CFGDiagnostic("NON_DOMINATING_DEF","error",f"{u} does not dominate terminator in {b.id}"))
    if not include_maps:
        return {"accepted":not any(d.severity=="error" for d in diags),"diagnostics":[asdict(d) for d in diags]}
    return {"accepted":not any(d.severity=="error" for d in diags),"diagnostics":[asdict(d) for d in diags],"dominators":{k:sorted(v) for k,v in sorted(dom.items())},"predecessors":{k:sorted(v) for k,v in sorted(pred.items())},"successors":{k:sorted(v) for k,v in sorted(succ.items())}}


def eval_semantic_function(fn: dict[str,Any], args: dict[str,Any]) -> Any:
    env=dict(args); steps=0
    for p in fn.get("params", []):
        if p["type"] == "Int": validate_int64_argument(env[p["name"]])
    def expr(e, local):
        op=e["op"]
        if op=="var": return local[e["name"]]
        if op=="const": return e.get("value")
        a=[expr(x,local) for x in e.get("args",[])]
        if op in {"div","rem","band","bor","bxor","shl","shr"}: return eval_checked_int64(op,a[0],a[1])
        return {
            "add":lambda:eval_checked_int64("add",a[0],a[1]),"sub":lambda:eval_checked_int64("sub",a[0],a[1]),"mul":lambda:eval_checked_int64("mul",a[0],a[1]),
            "eq":lambda:a[0]==a[1],"ne":lambda:a[0]!=a[1],"lt":lambda:a[0]<a[1],
            "le":lambda:a[0]<=a[1],"gt":lambda:a[0]>a[1],"ge":lambda:a[0]>=a[1],
        }[op]()
    def scoped(stmts,parent):
        child=dict(parent); r=seq(stmts,child)
        for k in list(parent):
            if k in child: parent[k]=child[k]
        return r
    def seq(stmts, local):
        nonlocal steps
        for st in stmts:
            op=st["op"]
            if op in {"let","assign"}: local[st["name"]]=expr(st["value"],local)
            elif op=="if":
                r=scoped(st["then"] if expr(st["cond"],local) else st["else"],local)
                if r[0]: return r
            elif op=="while":
                while expr(st["cond"],local):
                    steps+=1
                    if steps>10000: raise RuntimeError("semantic loop step bound exceeded")
                    r=scoped(st["body"],local)
                    if r[0]: return r
            elif op=="return": return True,expr(st["value"],local) if "value" in st else None
        return False,None
    return seq(fn.get("body",[]),env)[1]


def eval_cfg(fn: CFGFunction, args: dict[str,Any]) -> Any:
    vals={}
    for vid in fn.params:
        meta=fn.values[vid]; value=args[meta.source_name]
        vals[vid]=validate_int64_argument(value) if meta.type == "Int" else value
    by={b.id:b for b in fn.blocks}; cur=fn.entry; prev=None; steps=0
    while True:
        steps+=1
        if steps>100000: raise RuntimeError("CFG step bound exceeded")
        b=by[cur]
        vals.update({ins.result: vals[ins.phi_inputs[prev]] for ins in b.instructions if ins.op == "phi"})
        for ins in b.instructions:
            if ins.op == "phi": continue
            elif ins.op=="const": vals[ins.result]=ins.literal
            elif ins.op in {"bind","assign"}: vals[ins.result]=vals[ins.args[0]]
            elif ins.op in {"div","rem","band","bor","bxor","shl","shr"}: vals[ins.result]=eval_checked_int64(ins.op,vals[ins.args[0]],vals[ins.args[1]])
            elif ins.op in {"add","sub","mul","eq","ne","lt","le","gt","ge"}:
                a=vals[ins.args[0]]; c=vals[ins.args[1]]
                vals[ins.result]={
                    "add":lambda:eval_checked_int64("add",a,c),"sub":lambda:eval_checked_int64("sub",a,c),"mul":lambda:eval_checked_int64("mul",a,c),"eq":lambda:a==c,
                    "ne":lambda:a!=c,"lt":lambda:a<c,"le":lambda:a<=c,"gt":lambda:a>c,"ge":lambda:a>=c,
                }[ins.op]()
            else: raise RuntimeError(ins.op)
        t=b.terminator
        if t is None: raise RuntimeError("missing terminator")
        if t.kind=="return": return vals[t.value] if t.value else None
        prev=cur
        if t.kind=="jump": cur=t.target
        elif t.kind=="branch": cur=t.true if vals[t.cond] else t.false
        else: raise RuntimeError(t.kind)
