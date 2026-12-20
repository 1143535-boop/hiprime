"""Optimization-independent benchmark entry points; original snapshots stay intact."""
import ast
import inspect
from .vendor import c217_dependency_reasoner as c217
from .vendor import c220_poly_scientific_solver as c220


def _checked_benchmark(function):
    tree = ast.parse(inspect.getsource(function))
    class MandatoryChecks(ast.NodeTransformer):
        def visit_Assert(self, node):
            return ast.copy_location(ast.If(
                test=ast.UnaryOp(op=ast.Not(), operand=node.test),
                body=[ast.Raise(exc=ast.Call(func=ast.Name(id='AssertionError', ctx=ast.Load()),
                    args=[] if node.msg is None else [node.msg], keywords=[]), cause=None)],
                orelse=[]), node)
    tree = ast.fix_missing_locations(MandatoryChecks().visit(tree))
    namespace = dict(function.__globals__)
    exec(compile(tree, inspect.getfile(function), 'exec'), namespace)
    return namespace[function.__name__]


def perf_suite(seed=217):
    return _checked_benchmark(c217.perf_suite)(seed)


def benchmark_dominance(seed=220):
    return _checked_benchmark(c220.benchmark_dominance)(seed)
