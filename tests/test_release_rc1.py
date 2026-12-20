"""RC1 acceptance requires Linux, cc, clang+wasm-ld, Node and Python venv."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from release_rc1_validation import run


def test_rc1_clean_install():
    result = run(ROOT)
    assert result["proved"], result
    assert all(result["evidence"].values())
