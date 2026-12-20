import shutil
import pytest
from compiler_lab.package_build import PackageError
from compiler_lab.toolchain_profile import native_toolchain_profile, verify_native_toolchain_profile

@pytest.mark.skipif(not shutil.which('gcc'), reason='GCC unavailable')
def test_profile_replay_and_drift(monkeypatch):
    profile = native_toolchain_profile('gcc')
    assert profile['coverage'] == 'PARTIAL'
    assert 'prog:ld' in profile['dependencies']
    assert verify_native_toolchain_profile('gcc', profile) == profile
    profile['dependencies']['prog:ld']['sha256'] = '0' * 64
    with pytest.raises(PackageError):
        verify_native_toolchain_profile('gcc', profile)
    profile = native_toolchain_profile('gcc')
    monkeypatch.setenv('CPATH', '/nonexistent/prime-test')
    with pytest.raises(PackageError):
        verify_native_toolchain_profile('gcc', profile)

@pytest.mark.parametrize('incremental', [False, True])
@pytest.mark.skipif(not shutil.which('gcc'), reason='GCC unavailable')
def test_verified_build_reports_profile(tmp_path, incremental):
    from compiler_lab.package_build import build_local_package
    from compiler_lab.module_objects import build_local_package_incremental
    from test_pcr2_06a_package_build_recovered import package, native_result
    build = build_local_package_incremental if incremental else build_local_package
    manifest = package(tmp_path)
    output = tmp_path / 'out'
    result = build(manifest, output, compiler='gcc', verify_cache=True)
    assert result['ok'], result
    assert result['toolchain_profile'] == native_toolchain_profile('gcc')
    assert native_result(output) == 12
