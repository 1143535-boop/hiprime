from __future__ import annotations
from .invariants import require as _require
import hashlib, importlib.util, json
from pathlib import Path
from typing import Any
from .text_bytes import BytesValue, TextValue, InvalidUTF8, BytesBounds, ScalarBounds

CONTRACT = "PCR2-03A_BYTES_UTF8_TEXT_INDEXING_R1"

ATTACKS = [
    "causal_failure","confounding","toxicity_or_safety","adaptive_resistance",
    "population_heterogeneity","translation_failure","off_target_effects",
    "delivery_failure","manufacturing_or_scaling","evidence_quality",
    "replication_failure","alternative_mechanism",
]


def _load(name: str):
    p = Path(__file__).resolve().parent / "vendor" / name
    spec = importlib.util.spec_from_file_location("prime_local_" + name.replace(".py", ""), p)
    mod = importlib.util.module_from_spec(spec)
    _require((spec and spec.loader))
    spec.loader.exec_module(mod)
    return mod, hashlib.sha256(p.read_bytes()).hexdigest()


def _h(hid: str, support: int, scores: tuple[int,int,int,int,int,int], hits: tuple[str,...]=()):
    em, td, fals, risk, lev, unk = scores
    return {
        "id": hid, "support": support,
        "attack_checks": {x: ("HIT" if x in hits else "CLEAR") for x in ATTACKS},
        "dependency_root": "e_pcr202",
        "evidence_maturity": em, "translational_distance": td, "falsifiability": fals,
        "toxicity_uncertainty": risk, "specificity": lev, "critical_unknowns": unk,
    }


def _manual_utf8_scalars(data: bytes) -> list[int]:
    # Independent strict UTF-8 reference decoder for bounded validation.
    out: list[int] = []
    i = 0
    n = len(data)
    while i < n:
        b0 = data[i]
        if b0 <= 0x7F:
            out.append(b0); i += 1; continue
        if 0xC2 <= b0 <= 0xDF:
            if i + 1 >= n: raise ValueError("truncated")
            b1 = data[i+1]
            if not 0x80 <= b1 <= 0xBF: raise ValueError("continuation")
            out.append(((b0 & 0x1F) << 6) | (b1 & 0x3F)); i += 2; continue
        if 0xE0 <= b0 <= 0xEF:
            if i + 2 >= n: raise ValueError("truncated")
            b1,b2 = data[i+1],data[i+2]
            if not (0x80 <= b1 <= 0xBF and 0x80 <= b2 <= 0xBF): raise ValueError("continuation")
            if b0 == 0xE0 and b1 < 0xA0: raise ValueError("overlong")
            if b0 == 0xED and b1 > 0x9F: raise ValueError("surrogate")
            cp = ((b0 & 0x0F)<<12)|((b1&0x3F)<<6)|(b2&0x3F)
            out.append(cp); i += 3; continue
        if 0xF0 <= b0 <= 0xF4:
            if i + 3 >= n: raise ValueError("truncated")
            b1,b2,b3 = data[i+1],data[i+2],data[i+3]
            if not (0x80 <= b1 <= 0xBF and 0x80 <= b2 <= 0xBF and 0x80 <= b3 <= 0xBF): raise ValueError("continuation")
            if b0 == 0xF0 and b1 < 0x90: raise ValueError("overlong")
            if b0 == 0xF4 and b1 > 0x8F: raise ValueError("too_large")
            cp = ((b0&0x07)<<18)|((b1&0x3F)<<12)|((b2&0x3F)<<6)|(b3&0x3F)
            out.append(cp); i += 4; continue
        raise ValueError("invalid_lead")
    return out


def run() -> dict[str, Any]:
    c220, c220_sha = _load("c220_poly_scientific_solver.py")
    universe = {
        "schema": "PCR203A_TEXT_INDEXING_C220_R1",
        "hypotheses": [
            _h("H_BYTES_INDEX_TEXT_EXPLICIT_SCALAR_AT", 5, (5,1,5,0,5,1)),
            _h("H_TEXT_BYTE_INDEX_OPERATOR", 3, (4,1,5,4,3,3), ("toxicity_or_safety","alternative_mechanism")),
            _h("H_TEXT_SCALAR_INDEX_OPERATOR", 4, (4,1,5,2,4,2), ("toxicity_or_safety",)),
            _h("H_TEXT_GRAPHEME_INDEX_OPERATOR", 2, (2,5,3,2,4,5), ("manufacturing_or_scaling","evidence_quality","replication_failure")),
        ],
        "experiments": [],
        "dependency_nodes": [{"id":"e_pcr202","kind":"evidence","state":"VALID"}],
    }
    sel = c220.solve(universe, Path("."))
    survivors = [k for k,v in sel["status_by_hypothesis"].items() if v == "SURVIVES"]
    selection_ok = survivors == ["H_BYTES_INDEX_TEXT_EXPLICIT_SCALAR_AT"]

    valid_strings = [
        "", "ASCII", "Привет", "Zażółć", "猫", "🙂", "a🙂猫Z", "e\u0301", "𝄞",
    ]
    rows = []
    valid_ok = True
    for s in valid_strings:
        raw = s.encode("utf-8")
        b = BytesValue(raw)
        t = TextValue.from_bytes(b)
        ref = _manual_utf8_scalars(raw)
        got = [t.scalar_at(i) for i in range(t.scalar_len)]
        row_ok = (
            got == ref
            and t.byte_len == len(raw)
            and t.scalar_len == len(ref)
            and t.to_bytes().raw() == raw
            and t.to_str() == s
        )
        rows.append({"text":s,"byte_len":len(raw),"scalar_len":len(ref),"scalars":ref,"ok":row_ok})
        valid_ok &= row_ok

    invalid_sequences = [
        b"\x80", b"\xc0\x80", b"\xc1\xbf", b"\xe0\x80\x80", b"\xed\xa0\x80",
        b"\xf0\x80\x80\x80", b"\xf4\x90\x80\x80", b"\xf5\x80\x80\x80",
        b"\xc2", b"\xe2\x82", b"\xf0\x9f\x99", b"\xe2(\xa1",
    ]
    invalid_ok = True
    invalid_rows = []
    for raw in invalid_sequences:
        ref_reject = False
        impl_reject = False
        try: _manual_utf8_scalars(raw)
        except ValueError: ref_reject = True
        try: TextValue.from_bytes(BytesValue(raw))
        except InvalidUTF8: impl_reject = True
        ok = ref_reject and impl_reject
        invalid_rows.append({"hex":raw.hex(),"ok":ok})
        invalid_ok &= ok

    raw_bytes = BytesValue.from_values([0, 1, 127, 128, 255])
    bytes_ok = [raw_bytes.byte_at(i) for i in range(raw_bytes.byte_len)] == [0,1,127,128,255]
    try: raw_bytes.byte_at(5); bytes_ok = False
    except BytesBounds: pass

    scalar_bounds_ok = True
    t = TextValue.from_str("A🙂")
    try: t.scalar_at(2); scalar_bounds_ok = False
    except ScalarBounds: pass
    try: t.scalar_at(-1); scalar_bounds_ok = False
    except ScalarBounds: pass

    # Critical semantic separation: byte offset 1 points inside the emoji encoding,
    # while scalar index 1 identifies the whole U+1F642 scalar.
    separation = TextValue.from_str("A🙂")
    separation_ok = (
        separation.byte_len == 5 and separation.scalar_len == 2
        and separation.to_bytes().byte_at(1) == 0xF0
        and separation.scalar_at(1) == 0x1F642
    )

    # Choose the next short PCR2-03 micro-cycle only after the value/indexing law is fixed.
    next_universe = {
        "schema": "POST_PCR203A_C220_R1",
        "hypotheses": [
            _h("H_PCR203B_SOURCE_E2E", 5, (5,1,5,0,5,1)),
            _h("H_PCR203_NORMALIZATION", 3, (3,4,3,2,4,4), ("manufacturing_or_scaling","evidence_quality")),
            _h("H_PCR203_GRAPHEME_ALGORITHMS", 2, (2,5,3,2,4,5), ("manufacturing_or_scaling","replication_failure")),
            _h("H_PCR203_FORMATTING_LIBRARY", 3, (3,3,4,1,3,3), ("alternative_mechanism",)),
        ],
        "experiments": [],
        "dependency_nodes": [{"id":"e_pcr202","kind":"evidence","state":"VALID"}],
    }
    next_sel = c220.solve(next_universe, Path("."))
    next_survivors = [k for k,v in next_sel["status_by_hypothesis"].items() if v == "SURVIVES"]
    next_selected = next_survivors[0] if len(next_survivors) == 1 else None

    evidence = {
        "e_design_selected": selection_ok,
        "e_raw_bytes_are_unvalidated_octets": bytes_ok,
        "e_utf8_validation_matches_independent_decoder": valid_ok and invalid_ok,
        "e_text_byte_scalar_lengths_are_distinct": separation_ok,
        "e_scalar_access_is_checked_and_explicit": scalar_bounds_ok,
        "e_validated_text_roundtrips_exact_utf8": valid_ok,
    }
    c217, c217_sha = _load("c217_dependency_reasoner.py")
    R = c217.DependencyReasoner
    nodes = [{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_pcr202","kind":"evidence","state":"VALID"},
        {"id":"r_pcr203a_bytes_utf8_text_indexing","kind":"claim","deps":["r_pcr202",*evidence.keys()],"rule_valid":True},
    ]
    rr = R(nodes)
    status = rr.status("r_pcr203a_bytes_utf8_text_indexing")
    return {
        "schema":"PCR203A_VALIDATION_R1", "contract":CONTRACT, "authority_effect":"NONE",
        "scope":"Partial PCR2-03 subgate only: immutable raw Bytes and validated UTF-8 Text value laws, explicit byteLen/scalarLen distinction, checked Bytes.byteAt and Text.scalarAt using Unicode scalar values. No source-language syntax, grapheme clusters, normalization, mutation, concatenation, formatting or I/O in this subgate.",
        "selection_unique":selection_ok, "selected":survivors[0] if len(survivors)==1 else None,
        "status_by_hypothesis":sel["status_by_hypothesis"], "c220_sha256":c220_sha, "c217_sha256":c217_sha,
        "next_selected": next_selected, "next_selection_unique": next_survivors == ["H_PCR203B_SOURCE_E2E"],
        "next_status_by_hypothesis": next_sel["status_by_hypothesis"],
        "valid_rows":rows, "invalid_rows":invalid_rows, "evidence":evidence,
        "status":status, "blockers":rr.leaf_blockers("r_pcr203a_bytes_utf8_text_indexing"),
        "proved":status=="PROVED" and all(evidence.values()),
    }


def main():
    print(json.dumps(run(), indent=2, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main()
