# TYPE_CONSTRAINT_SUBSET_R1

## Purpose

A deliberately finite, deterministic type-checking contract built on `SCOPE_GRAPH_SUBSET_R1`. It exists to prove real semantic progress without claiming standards-complete Swift/C++/Go/TypeScript typing.

## Verified surface

Languages: Swift, C++, Go, TypeScript.

The R1 checker deterministically supports:

- primitive scalar annotations normalized into a small canonical type domain;
- integer, floating-point, string and boolean literal constraints;
- simple variable initializers;
- parameter and simple return constraints;
- function-call arity/type constraints;
- finite candidate ranking for name-level overload sets;
- type-directed selection when exactly one supported candidate has the best score;
- explicit `TYPE_MISMATCH`, `NO_MATCHING_OVERLOAD`, and `AMBIGUOUS_OVERLOAD` diagnostics.

## Deliberately outside this proof

- standards-complete conversion/coercion rules;
- generics/templates/type parameters;
- protocols/traits/concepts/interfaces as constraints;
- member lookup and method dispatch;
- user-defined conversions;
- tuple/destructuring/closure typing;
- full control-flow-sensitive inference;
- cross-module type lookup;
- complete overload rules of any source language.

Unknown or unsupported type forms do not become proof evidence. They are reported under `unsupported` and are excluded from candidate viability.

## Proof rule

`e_type_checker=VALID` only when every fixture in `compiler_lab/type_validation.py` satisfies the local semantic expectation and the corresponding available reference compiler agrees on accept/reject behavior.

This proves only `TYPE_CONSTRAINT_SUBSET_R1`, not full language typing.
