"""Let a stock unrpyc checkout run on Python 3.15 (loaded by Python at start-up).

unrpyc (https://github.com/CensoredUsername/unrpyc, tested with v2.0.4) mounts a fake
`renpy` package through a loader that only has the old `load_module`; Python 3.15
removed that fallback. `update.decompile` puts this folder on PYTHONPATH and names the
checkout in TOM_UNRPYC_CHECKOUT. Python imports this file in every interpreter it
starts, which matters because unrpyc decompiles in worker processes. Third-party
code stays unedited. Without the variable this file does nothing.
"""

import importlib.util
import os
import sys
from pathlib import Path
lazy from importlib.machinery import ModuleSpec
lazy from types import ModuleType


def _patch(checkout: Path) -> None:
    sys.path.insert(0, str(checkout))
    # `import decompiler` already mounts the fake package, so load magic.py on its own
    # first, patch it, and leave it in sys.modules for the package to pick up.
    name = "decompiler.magic"
    spec = importlib.util.spec_from_file_location(
        name, checkout / "decompiler" / "magic.py"
    )
    if spec is None or spec.loader is None or name in sys.modules:
        return
    magic = importlib.util.module_from_spec(spec)
    sys.modules[name] = magic
    spec.loader.exec_module(magic)
    loader = magic.FakePackageLoader

    def create_module(self: object, spec: ModuleSpec) -> ModuleType:  # noqa: ARG001
        return magic.FakePackage(spec.name)  # type: ignore[no-any-return]

    def exec_module(self: object, module: ModuleType) -> None:  # noqa: ARG001
        return None

    loader.create_module = create_module
    loader.exec_module = exec_module


if _checkout := os.environ.get("TOM_UNRPYC_CHECKOUT"):
    _patch(Path(_checkout))
