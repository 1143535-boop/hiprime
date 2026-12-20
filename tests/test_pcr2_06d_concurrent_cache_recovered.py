"""PCR2-06D: finite two-process cache writer exclusion on the host POSIX runtime."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from compiler_lab import module_objects as objects


def _pkg(root: Path) -> Path:
    root.mkdir(exist_ok=True, parents=True)
    (root / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
    (root / "app.prime").write_text("module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n", encoding="utf-8")
    mf = root / "prime-package.json"
    mf.write_text(json.dumps({"schema": "PRIME_LOCAL_PACKAGE_R1", "entry": "app.main",
                              "modules": {"lib": "lib.prime", "app": "app.prime"}}), encoding="utf-8")
    return mf


@pytest.mark.skipif(os.name != "posix", reason="host POSIX lock proof only")
def test_two_concurrent_processes_serialize_object_snapshot_and_abi(tmp_path: Path):
    pkg = _pkg(tmp_path)
    exe = tmp_path / "app.out"
    abi = tmp_path / "abi"
    script = ("import json,sys; from pathlib import Path; "
              "from compiler_lab.module_objects import build_local_package_incremental as b; "
              "print(json.dumps(b(Path(sys.argv[1]),Path(sys.argv[2]),abi_dir=Path(sys.argv[3]))))")
    command = [sys.executable, "-c", script, str(pkg), str(exe), str(abi)]
    one = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    two = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    o1, e1 = one.communicate(timeout=50)
    o2, e2 = two.communicate(timeout=50)
    assert one.returncode == two.returncode == 0, (e1, e2)
    a, b = json.loads(o1), json.loads(o2)
    assert a["ok"] and b["ok"], (a, b)
    assert sorted([len(a["rebuilt_modules"]), len(b["rebuilt_modules"])]) == [0, 2]
    assert a["module_keys"] == b["module_keys"]
    assert (abi / "prime-abi.json").is_file()
    snapshot = json.loads((tmp_path / ".prime-build-cache" / "last-incremental-build.json").read_text())
    assert snapshot["source_sha256"] == a["graph"]["source_sha256"]
    p = subprocess.run([str(exe)], text=True, capture_output=True, check=True, timeout=10)
    assert "RESULT:I:12" in p.stdout


@pytest.mark.skipif(os.name != "posix", reason="host POSIX lock proof only")
def test_cache_lock_timeout_then_process_exit_releases_lock(tmp_path: Path, monkeypatch):
    pkg = _pkg(tmp_path)
    exe = tmp_path / "app.out"
    cache = tmp_path / ".prime-build-cache"
    cache.mkdir()
    lock = cache / ".prime-incremental.lock"
    hold = ("import fcntl,sys,time; "
            "f=open(sys.argv[1],'a+'); fcntl.flock(f,fcntl.LOCK_EX); "
            "print('READY',flush=True);time.sleep(10)")
    holder = subprocess.Popen([sys.executable, "-c", hold, str(lock)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "READY"
        monkeypatch.setattr(objects, "_LOCK_TIMEOUT_SECONDS", 0.25)
        failed = objects.build_local_package_incremental(pkg, exe)
        assert not failed["ok"] and failed["error"] == "cache_lock_timeout"
        assert not exe.exists()
    finally:
        holder.kill()
        holder.communicate(timeout=10)
    monkeypatch.setattr(objects, "_LOCK_TIMEOUT_SECONDS", 5.0)
    good = objects.build_local_package_incremental(pkg, exe)
    assert good["ok"] and exe.exists()
