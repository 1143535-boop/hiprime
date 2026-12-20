from compiler_lab.r59_binary_validation import run


def test_binary_identity():
    result = run()
    assert result['status'] == 'PROVED', result
    assert all(result['checks'].values()), result
