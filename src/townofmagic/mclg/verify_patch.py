"""Static check: every change of the MCLG port is covered by zz_mclg_patch.rpy.

    uv run python -m townofmagic.mclg.verify_patch

Runs the no-game tests (mods/mclg/tests/test_static.py) against the committed snapshot.
"""

import sys

import pytest

from townofmagic.paths import ROOT

TESTS = ROOT / "mods" / "mclg" / "tests"


def main() -> int:
    return int(pytest.main(["-q", "-o", "addopts=", str(TESTS / "test_static.py")]))


if __name__ == "__main__":
    sys.exit(main())
