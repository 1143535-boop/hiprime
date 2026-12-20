"""PCR2-05C: desugar local Vec<Int> algorithms over the PCR2-05B iterator law.

This supports complete RHS collection calls and integer arithmetic trees with ordinary call operands
in declarations, assignments and returns. The existing for lowering owns iterator borrow and release semantics.
No runtime method, CFG operation, or native backend rule is added here.
"""

from __future__ import annotations

from .own_language import ExprAst, FunctionAst, ModuleAst, StmtAst


def _expr_name(expr: ExprAst | None) -> str | None:
    if expr is not None and expr.kind == "call" and expr.name:
        return expr.name
    return None


def _names_in_function(fn: FunctionAst) -> set[str]:
    names = {param.name for param in fn.params}

    def collect_expr(expr: ExprAst | None) -> None:
        if expr is None:
            return
        if expr.kind == "var" and expr.name:
            names.add(expr.name)
        for arg in expr.args:
            collect_expr(arg)

    def collect_seq(stmts: list[StmtAst]) -> None:
        for stmt in stmts:
            if stmt.name:
                names.add(stmt.name)
            collect_expr(stmt.expr)
            collect_seq(stmt.then_body)
            collect_seq(stmt.else_body)
            collect_seq(stmt.loop_body)
            for arm in stmt.match_arms:
                if arm.bind:
                    names.add(arm.bind)
                collect_seq(arm.body)

    collect_seq(fn.body)
    return names


def _inferred_type(expr: ExprAst | None, env: dict[str, str]) -> str:
    if expr is None:
        return "Unknown"
    if expr.kind == "int":
        return "Int"
    if expr.kind == "bool":
        return "Bool"
    if expr.kind == "var":
        return env.get(expr.name or "", "Unknown")
    if expr.kind == "call" and expr.name == "Vec":
        return "Vec<Int>"
    return "Unknown"


def _expand_function(fn: FunctionAst, scalar_functions: dict[str, str] | None = None, generic_functions: dict[str, FunctionAst] | None = None, vec_functions: set[str] | None = None) -> list[tuple[str, str]]:
    errors: list[tuple[str, str]] = []
    scalar_functions = scalar_functions or {}
    generic_functions = generic_functions or {}
    vec_functions = vec_functions or set()
    used = _names_in_function(fn)
    counter = 0

    def fresh(prefix: str) -> str:
        nonlocal counter
        while True:
            counter += 1
            name = f"__pcr2_05c_{prefix}_{counter}"
            if name not in used:
                used.add(name)
                return name

    def arithmetic_tree(expr: ExprAst, env: dict[str, str]) -> tuple[bool, bool]:
        if expr.kind == "int" or (expr.kind == "var" and env.get(expr.name or "") == "Int"):
            return True, False
        if expr.kind == "call" and expr.name:
            owner, dot, method = expr.name.rpartition(".")
            if dot and owner in env and method in {"sum", "count"}:
                return True, True
            # The generated Int declaration is checked by the existing type checker.
            typ, contains = scalar_tree(expr, env)
            return True, typ == "Int" and contains
        if expr.kind == "index":
            typ, contains = scalar_tree(expr, env)
            return typ == "Int", contains
        if expr.kind == "binary" and expr.op in {"add", "sub", "mul", "div", "rem", "band", "bor", "bxor", "shl", "shr"} and len(expr.args) == 2:
            left, right = (arithmetic_tree(arg, env) for arg in expr.args)
            return left[0] and right[0], left[1] or right[1]
        return False, False

    def linearize(expr: ExprAst, env: dict[str, str], output: list[StmtAst]) -> ExprAst:
        if expr.kind == "int":
            return expr
        if expr.kind == "binary":
            expr.args = [linearize(arg, env, output) for arg in expr.args]
        name = fresh("expr")
        output.extend(rewrite([StmtAst(kind="decl", name=name, type_text="Int", expr=expr)], env))
        return ExprAst(kind="var", name=name)

    def local_scalar_arguments(owner_type: str, method: str) -> bool:
        # Only named receivers with scalar operands; never materialize an
        # owned collection or a borrowed slice into a temporary.
        return ((owner_type == "Vec<Int>" and method in {"push", "set", "slice", "sliceMut"})
                or (owner_type == "MutSlice<Int>" and method == "set")
                or (owner_type == "Bytes" and method == "byteAt")
                or (owner_type == "Text" and method == "scalarAt"))

    def rewrite_single_argument(expr: ExprAst, env: dict[str, str], output: list[StmtAst]) -> None:
        # A single argument has no sibling whose evaluation or borrow could
        # be moved across the generated iterator. Keep the outer call intact.
        if expr.kind != "call" or len(expr.args) != 1:
            return
        owner, dot, method = (expr.name or "").rpartition(".")
        if dot and owner in env and not local_scalar_arguments(env[owner], method):
            return
        arg = expr.args[0]
        valid, contains = arithmetic_tree(arg, env)
        if valid and contains:
            expr.args[0] = linearize(arg, env, output)
        elif scalar_tree(arg, env) == ("Bool", True):
            name = fresh("expr")
            output.extend(rewrite([StmtAst(kind="decl", name=name, type_text="Bool", expr=arg)], env))
            expr.args[0] = ExprAst(kind="var", name=name)
        else:
            rewrite_single_argument(arg, env, output)
            rewrite_multiple_arguments(arg, env, output)

    def scalar_tree(arg: ExprAst, env: dict[str, str]) -> tuple[str | None, bool]:
        if arg.kind == "int":
            return "Int", False
        if arg.kind == "bool":
            return "Bool", False
        if arg.kind == "var":
            typ = env.get(arg.name or "")
            return (typ if typ in {"Int", "Bool"} else None), False
        if arg.kind == "index" and len(arg.args) == 2 and arg.args[0].kind == "var":
            base = env.get(arg.args[0].name or "", "")
            index_type, contains = scalar_tree(arg.args[1], env)
            if base in {"Vec<Int>", "Slice<Int>", "MutSlice<Int>"}:
                elem = "Int"
            elif base.startswith("Array<Int,"):
                elem = "Int"
            elif base.startswith("Array<Bool,"):
                elem = "Bool"
            else:
                elem = None
            return (elem if index_type == "Int" else None), contains
        if arg.kind == "binary" and arg.op in {"add", "sub", "mul", "div", "rem", "band", "bor", "bxor", "shl", "shr"} and len(arg.args) == 2:
            left, right = (scalar_tree(child, env) for child in arg.args)
            return ("Int" if left[0] == right[0] == "Int" else None), left[1] or right[1]
        if arg.kind == "binary" and arg.op in {"eq", "ne", "lt", "le", "gt", "ge"} and len(arg.args) == 2:
            left, right = (scalar_tree(child, env) for child in arg.args)
            valid = left[0] == right[0] and (left[0] == "Int" or (left[0] == "Bool" and arg.op in {"eq", "ne"}))
            return ("Bool" if valid else None), left[1] or right[1]
        if arg.kind == "call":
            owner, dot, method = (arg.name or "").rpartition(".")
            if dot and owner in env and method in {"sum", "count"}:
                # Preserve existing collection diagnostics, including wrong owner type/arity.
                return "Int", True
            if dot and owner in env:
                ot = env[owner]
                # pop is intentionally included: it is a scalar-producing
                # mutation and must happen before the following sibling.
                if ((ot == "Vec<Int>" and method in {"pop", "len"})
                        or (ot in {"Slice<Int>", "MutSlice<Int>"} and method == "len")
                        or (ot in {"Text", "Bytes"} and method == "byteLen")
                        or (ot == "Text" and method == "scalarLen")) and not arg.args:
                    return "Int", False
                if ((ot == "Bytes" and method == "byteAt")
                        or (ot == "Text" and method == "scalarAt")) and len(arg.args) == 1:
                    index_type, contains = scalar_tree(arg.args[0], env)
                    return ("Int" if index_type == "Int" else None), contains
                return None, False
            typ = scalar_functions.get(arg.name or "")
            if typ is not None:
                children = [scalar_tree(child, env) for child in arg.args]
                return (typ if all(t is not None for t, _ in children) else None), any(c for _, c in children)
            generic = generic_functions.get(arg.name or "")
            if generic is not None and len(arg.args) == len(generic.params):
                children = [scalar_tree(child, env) for child in arg.args]
                mapping: dict[str, str] = {}
                valid = True
                for param, (actual, _) in zip(generic.params, children):
                    formal = param.type_text
                    if actual is None:
                        valid = False
                    elif formal in generic.generic_params:
                        if mapping.setdefault(formal, actual) != actual:
                            valid = False
                    elif actual != formal:
                        valid = False
                ret = mapping.get(generic.return_type, generic.return_type)
                return (ret if valid and ret in {"Int", "Bool"} else None), any(c for _, c in children)
        return None, False

    def rewrite_multiple_arguments(expr: ExprAst, env: dict[str, str], output: list[StmtAst]) -> None:
        if expr.kind != "call" or len(expr.args) < 2:
            return
        owner, dot, method = (expr.name or "").rpartition(".")
        if dot and owner in env and not local_scalar_arguments(env[owner], method):
            return

        trees = [scalar_tree(arg, env) for arg in expr.args]
        if not any(contains for _, contains in trees):
            return
        last = max(i for i, (_, contains) in enumerate(trees) if contains)
        # Materialize known scalar operands in source order, including
        # local scalar-producing mutations. Never move affine values.
        if not all(typ is not None for typ, _ in trees[:last + 1]):
            return
        for i in range(last + 1):
            arg = expr.args[i]
            if trees[i][0] == "Int":
                expr.args[i] = linearize(arg, env, output)
            else:
                name = fresh("expr")
                output.extend(rewrite([StmtAst(kind="decl", name=name, type_text="Bool", expr=arg)], env))
                expr.args[i] = ExprAst(kind="var", name=name)

    def rewrite_index(expr: ExprAst, env: dict[str, str], output: list[StmtAst]) -> None:
        if expr.kind == "index" and scalar_tree(expr, env) in {("Int", True), ("Bool", True)}:
            expr.args[1] = linearize(expr.args[1], env, output)

    def rewrite_comparison(expr: ExprAst, env: dict[str, str], output: list[StmtAst]) -> None:
        if expr.kind != "binary" or expr.op not in {"eq", "ne", "lt", "le", "gt", "ge"}:
            return
        typ, contains = scalar_tree(expr, env)
        if typ != "Bool" or not contains:
            return
        for i, arg in enumerate(expr.args):
            arg_type, _ = scalar_tree(arg, env)
            if arg_type == "Int":
                expr.args[i] = linearize(arg, env, output)
            else:
                name = fresh("expr")
                output.extend(rewrite([StmtAst(kind="decl", name=name, type_text="Bool", expr=arg)], env))
                expr.args[i] = ExprAst(kind="var", name=name)

    def rewrite(stmts: list[StmtAst], env: dict[str, str]) -> list[StmtAst]:
        output: list[StmtAst] = []
        for stmt in stmts:
            reduced = False
            if stmt.kind in {"decl", "assign", "return"}:
                if stmt.expr is not None and stmt.expr.kind == "binary":
                    valid, contains = arithmetic_tree(stmt.expr, env)
                    if valid and contains:
                        # Materialize each arithmetic node before evaluating its
                        # next sibling, preserving left-to-right evaluation.
                        stmt.expr.args = [linearize(arg, env, output) for arg in stmt.expr.args]
                        reduced = True
                if stmt.expr is not None:
                    rewrite_index(stmt.expr, env, output)
                    rewrite_comparison(stmt.expr, env, output)
                    rewrite_single_argument(stmt.expr, env, output)
                    rewrite_multiple_arguments(stmt.expr, env, output)
                    if stmt.expr.kind in {"attempt", "spawn"} and len(stmt.expr.args) == 1:
                        rewrite_single_argument(stmt.expr.args[0], env, output)
                        rewrite_multiple_arguments(stmt.expr.args[0], env, output)
                name = _expr_name(stmt.expr)
                if name is not None:
                    owner, dot, method = name.rpartition(".")
                    # Only a lexical local triggers this extension. Qualified
                    # function calls like lib.sum() remain ordinary calls.
                    if dot and method in {"sum", "count"} and owner in env:
                        if env[owner] != "Vec<Int>":
                            errors.append(("COLLECTION_ALGORITHM_REQUIRES_VEC", f"{name} requires a named Vec<Int>, got {env[owner]}"))
                        elif stmt.expr is not None and stmt.expr.args:
                            errors.append(("METHOD_ARITY", f"{name} expects no arguments"))
                        else:
                            accumulator = fresh("acc")
                            element = fresh("item")
                            output.append(StmtAst(kind="decl", name=accumulator, mutable=True,
                                                  type_text="Int", expr=ExprAst(kind="int", value=0)))
                            rhs = ExprAst(kind="var", name=element) if method == "sum" else ExprAst(kind="int", value=1)
                            output.append(StmtAst(kind="for", name=element, expr=ExprAst(kind="var", name=owner),
                                                  loop_body=[StmtAst(kind="assign", name=accumulator,
                                                                      expr=ExprAst(kind="binary", op="add", args=[ExprAst(kind="var", name=accumulator), rhs]))]))
                            stmt.expr = ExprAst(kind="var", name=accumulator)
                            reduced = True
            if stmt.kind == "expr" and stmt.expr is not None and stmt.expr.kind == "call":
                owner, dot, method = (stmt.expr.name or "").rpartition(".")
                if dot and owner in env and local_scalar_arguments(env[owner], method):
                    rewrite_single_argument(stmt.expr, env, output)
                    rewrite_multiple_arguments(stmt.expr, env, output)
            if stmt.kind == "if":
                if stmt.expr is not None:
                    typ, contains = scalar_tree(stmt.expr, env)
                    if typ == "Bool" and contains:
                        name = fresh("condition")
                        output.extend(rewrite([StmtAst(kind="decl", name=name, type_text="Bool", expr=stmt.expr)], env))
                        stmt.expr = ExprAst(kind="var", name=name)
                stmt.then_body = rewrite(stmt.then_body, dict(env))
                stmt.else_body = rewrite(stmt.else_body, dict(env))
            elif stmt.kind in {"while", "for"}:
                if stmt.kind == "while" and stmt.expr is not None:
                    typ, contains = scalar_tree(stmt.expr, env)
                    if typ == "Bool" and contains:
                        # Recompute at every header, including the terminating
                        # check. Keep the original body in its own lexical scope
                        # so local resources are cleaned up before the next check.
                        active = fresh("while_active")
                        output.append(StmtAst(kind="decl", name=active, mutable=True,
                                              type_text="Bool", expr=ExprAst(kind="bool", value=True)))
                        branch = StmtAst(kind="if", expr=stmt.expr, then_body=stmt.loop_body,
                                         else_body=[StmtAst(kind="assign", name=active,
                                                            expr=ExprAst(kind="bool", value=False))])
                        stmt.expr = ExprAst(kind="var", name=active)
                        stmt.loop_body = [branch]
                inner = dict(env)
                if stmt.kind == "for" and stmt.name:
                    inner[stmt.name] = "Int"
                stmt.loop_body = rewrite(stmt.loop_body, inner)
            elif stmt.kind == "match":
                if stmt.expr is not None:
                    target = stmt.expr
                    if target.kind == "attempt" and len(target.args) == 1:
                        target = target.args[0]
                    rewrite_single_argument(target, env, output)
                    rewrite_multiple_arguments(target, env, output)
                for arm in stmt.match_arms:
                    inner = dict(env)
                    if arm.bind:
                        inner[arm.bind] = "Unknown"
                    arm.body = rewrite(arm.body, inner)
            output.append(stmt)
            if stmt.kind == "decl" and stmt.name:
                inferred = scalar_tree(stmt.expr, env)[0] if stmt.expr is not None else None
                if stmt.expr is not None and stmt.expr.kind == "call" and stmt.expr.name in vec_functions:
                    owner, dot, _ = stmt.expr.name.rpartition(".")
                    if not (dot and owner in env):
                        inferred = "Vec<Int>"
                env[stmt.name] = stmt.type_text or ("Int" if reduced else inferred or _inferred_type(stmt.expr, env))
        return output

    env = {param.name: param.type_text for param in fn.params}
    fn.body = rewrite(fn.body, env)
    return errors


def expand_collection_algorithms(module: ModuleAst, modules: dict[str, ModuleAst] | None = None) -> list[tuple[str, str]]:
    """Expand a parsed module in place and return semantic diagnostics.

    In an accepted program these AST nodes are the same nodes consumed by the
    AST evaluator, semantic lowerer, CFG and native compilation.
    """
    diagnostics: list[tuple[str, str]] = []
    # Only concrete, pure, by-value scalar CPU functions. Qualified calls
    # must refer to the current module or a declared import with an export.
    # The normal resolver/type/effect checker remains authoritative.
    def eligible(fn: FunctionAst) -> bool:
        return (fn.extern_abi is None and not fn.generic_params and not fn.effects
                and not fn.capabilities and fn.domain == "cpu"
                and fn.return_type in {"Int", "Bool"}
                and fn.name not in {"Vec", "Bytes"}
                and all(p.type_text in {"Int", "Bool"} and p.mode == "read" for p in fn.params))

    def eligible_generic(fn: FunctionAst) -> bool:
        scalar_types = {"Int", "Bool", *fn.generic_params}
        return (fn.extern_abi is None and bool(fn.generic_params) and not fn.effects
                and not fn.capabilities and fn.domain == "cpu"
                and fn.return_type in scalar_types and fn.name not in {"Vec", "Bytes"}
                and all(p.type_text in scalar_types and p.mode == "read" for p in fn.params))

    def eligible_vec(fn: FunctionAst) -> bool:
        return (fn.extern_abi is None and not fn.generic_params and not fn.effects
                and not fn.capabilities and fn.domain == "cpu"
                and fn.return_type == "Vec<Int>" and fn.name not in {"Vec", "Bytes"}
                and all((p.type_text == "Vec<Int>" and p.mode in {"read", "mut", "take"})
                        or (p.type_text in {"Int", "Bool"} and p.mode == "read") for p in fn.params))

    vec_functions = {fn.name for fn in module.functions if eligible_vec(fn)}
    generic_functions = {fn.name: fn for fn in module.functions if eligible_generic(fn)}
    scalar_functions = {fn.name: fn.return_type for fn in module.functions if eligible(fn)}
    if module.name:
        vec_functions.update(f"{module.name}.{fn.name}" for fn in module.functions if eligible_vec(fn))
        scalar_functions.update({f"{module.name}.{fn.name}": fn.return_type
                                 for fn in module.functions if eligible(fn)})
        generic_functions.update({f"{module.name}.{fn.name}": fn
                                  for fn in module.functions if eligible_generic(fn)})
    for imported in module.imports:
        other = (modules or {}).get(imported)
        if other is not None:
            vec_functions.update(f"{imported}.{fn.name}" for fn in other.functions if fn.exported and eligible_vec(fn))
            scalar_functions.update({f"{imported}.{fn.name}": fn.return_type
                                     for fn in other.functions if fn.exported and eligible(fn)})
            generic_functions.update({f"{imported}.{fn.name}": fn
                                      for fn in other.functions if fn.exported and eligible_generic(fn)})
    for fn in module.functions:
        if fn.extern_abi is None and not fn.generic_params:
            diagnostics.extend(_expand_function(fn, scalar_functions, generic_functions, vec_functions))
    return diagnostics
