from compiler_lab.pcr2_03a_validation import run
from compiler_lab.text_bytes import BytesValue, TextValue, InvalidUTF8


def test_pcr203a_proved():
    r = run()
    assert r["proved"]
    assert r["selected"] == "H_BYTES_INDEX_TEXT_EXPLICIT_SCALAR_AT"
    assert all(x["ok"] for x in r["valid_rows"])
    assert all(x["ok"] for x in r["invalid_rows"])


def test_text_bytes_semantic_separation():
    t = TextValue.from_str("A🙂")
    assert t.byte_len == 5
    assert t.scalar_len == 2
    assert t.to_bytes().byte_at(1) == 0xF0
    assert t.scalar_at(1) == 0x1F642


def test_invalid_utf8_is_not_text():
    try:
        TextValue.from_bytes(BytesValue(b"\xed\xa0\x80"))
        assert False
    except InvalidUTF8:
        pass
