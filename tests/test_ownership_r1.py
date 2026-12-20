from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from compiler_lab.ownership import check_ownership_events
from compiler_lab.ownership_adapter import adapt_source_ownership
from compiler_lab.ownership_validation import run_ownership_validation


def test_take_invalidates_value():
    r=check_ownership_events([
        {"op":"declare","name":"x"},
        {"op":"take","name":"x"},
        {"op":"read","name":"x"},
    ])
    assert not r.accepted
    assert any(d.code=="USE_AFTER_MOVE" for d in r.diagnostics)


def test_shared_read_borrows_can_overlap():
    r=check_ownership_events([
        {"op":"declare","name":"x"},
        {"op":"borrow_read","name":"x","borrow":"a"},
        {"op":"borrow_read","name":"x","borrow":"b"},
        {"op":"end_borrow","borrow":"b"},
        {"op":"end_borrow","borrow":"a"},
    ])
    assert r.accepted


def test_mut_borrow_is_exclusive():
    r=check_ownership_events([
        {"op":"declare","name":"x","mutable":True},
        {"op":"borrow_read","name":"x","borrow":"a"},
        {"op":"borrow_mut","name":"x","borrow":"m"},
    ])
    assert not r.accepted
    assert any(d.code=="MUT_BORROW_CONFLICT" for d in r.diagnostics)


def test_reinit_restores_mutable_moved_binding():
    r=check_ownership_events([
        {"op":"declare","name":"x","mutable":True},
        {"op":"take","name":"x"},
        {"op":"reinit","name":"x"},
        {"op":"read","name":"x"},
    ])
    assert r.accepted
    assert r.final_symbols["x"]["generation"]==1


def test_non_escapable_borrow_is_rejected():
    r=check_ownership_events([
        {"op":"declare","name":"x"},
        {"op":"borrow_read","name":"x","borrow":"r"},
        {"op":"escape_borrow","borrow":"r"},
    ])
    assert not r.accepted
    assert any(d.code=="BORROW_ESCAPES_OWNER" for d in r.diagnostics)


def test_swift_adapter_has_all_three_access_modes():
    src='''
func inspect(_ x: borrowing Int) {}
func bump(_ x: inout Int) { x += 1 }
func sink(_ x: consuming Int) {}
func test() {
  var a = 1
  inspect(a)
  bump(&a)
  sink(consume a)
}
'''
    a=adapt_source_ownership(src,"swift")
    ops=[e["op"] for e in a.events]
    assert "borrow_read" in ops
    assert "borrow_mut" in ops
    assert "take" in ops


def test_ownership_validation_proved():
    r=run_ownership_validation()
    assert r["proved"], {
        "semantic_ok":r["semantic_ok"],
        "oracle":r["bounded_independent_oracle"],
        "swift_reference":r["swift_comparable_reference_fixtures"],
        "adapter":r["swift_adapter_smoke"],
    }
