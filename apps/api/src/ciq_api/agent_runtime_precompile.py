"""Compile the installed agent runtime once, at installation, before it is sealed.

Each service role starts Python twice under half a CPU. Without compiled code
both starts spend most of that time compiling the same reviewed source again.

This module runs only while a package is being built, inside its own private
installation. The result is ordinary inventory: any later difference from the
reviewed record refuses the installation. Python also compares every compiled
file with a hash of its source on import, so the source remains the authority.
"""

import os
import py_compile
import sys
from pathlib import Path

ERROR = "Agent runtime precompilation unconfirmed"
MAX_FILES = 5_000
MAX_TOTAL = 64_000_000
MODE = py_compile.PycInvalidationMode.CHECKED_HASH
# Never imported by a service role: installers, editors, graphics and test suites.
SKIPPED = frozenset({
    "__pycache__", "ensurepip", "idlelib", "lib2to3", "pip", "pydoc_data", "setuptools",
    "test", "testing", "tests", "tkinter", "turtledemo",
})


def require(value):
    if not value:
        raise ValueError(ERROR)


def sources(root):
    """Return reviewed regular source files below one library root, in name order."""
    found = []
    for parent, directories, files in os.walk(root):
        directories[:] = sorted(name for name in directories if name not in SKIPPED)
        for name in sorted(files):
            path = Path(parent) / name
            if name.endswith(".py") and not path.is_symlink():
                found.append(path)
    require(0 < len(found) <= MAX_FILES)
    return found


def precompile(roots):
    total = count = 0
    for root in roots:
        for path in sources(root):
            try:
                compiled = py_compile.compile(
                    str(path), doraise=True, invalidation_mode=MODE, optimize=0)
            except py_compile.PyCompileError:
                # A few packaged templates are not valid source for this version.
                # They stay as source and would fail an import with or without us.
                require("ciq_api" not in path.parts and "cashlessiq_domain" not in path.parts)
                continue
            total += os.stat(compiled).st_size
            count += 1
            require(total <= MAX_TOTAL)
    return count, total


def main():
    require(sys.platform == "linux" and sys.flags.isolated and sys.prefix != sys.base_prefix)
    version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    print(*precompile(Path(prefix) / "lib" / version
                      for prefix in (sys.base_prefix, sys.prefix)))


if __name__ == "__main__":
    main()
