from compiler_lab.pcr2_04b_validation import run


def test_pcr2_04b_proved():
    out = run()
    assert out["proved"] is True
    assert out["status"] == "PROVED"
    assert out["selected"] == "H_EXPLICIT_FILESYSTEM_CAPABILITY_TYPED_FILE_OUTCOME"
    assert out["os_reference_ok"] is True
    assert all(out["static_negative"].values())
