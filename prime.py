"""Prime release launcher. All existing subcommands are delegated unchanged."""
from pathlib import Path
import sys

VERSION = "0.1.0rc3.dev37"
CANON_REVISION = 90


def main() -> None:
    if sys.argv[1:] == ["--version"]:
        print(f"Prime {VERSION} (RECON REV{CANON_REVISION})")
        return
    # The installed launcher runs under Python -I, which omits the script directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from compiler_lab.cli import main as compiler_main
    compiler_main()


if __name__ == "__main__":
    main()
