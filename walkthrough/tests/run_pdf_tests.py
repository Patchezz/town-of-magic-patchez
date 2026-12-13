#!/usr/bin/env python3
# /// script
# requires-python = ">=3.15"
# dependencies = []
# ///
"""pre-push hook entry: run the PDF tests; FAIL (not skip) if Chromium is missing."""

import os
import subprocess
import sys
from pathlib import Path

repo = Path(__file__).resolve().parents[2]
env = dict(os.environ, PDF_REQUIRE="1")
# the parallel settings (-n auto, loadgroup) come from addopts in pyproject.toml;
# the -m here replaces only its marker filter
cmd = ["uv", "run", "pytest", "walkthrough", "-m", "pdf", "-q"]
sys.exit(subprocess.call(cmd, cwd=repo, env=env))
