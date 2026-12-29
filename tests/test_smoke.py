"""Smoke tests: check that the development setup itself works."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_python_version_is_supported() -> None:
    assert sys.version_info >= (3, 12)


def test_ruff_has_the_same_version_everywhere() -> None:
    """CI and the commit hook must agree, or code that passes here can fail there."""
    requirements = (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    hooks = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    in_ci = re.search(r"^ruff==(\S+)", requirements, re.MULTILINE).group(1)
    in_hook = re.search(r"ruff-pre-commit\s+rev: v(\S+)", hooks).group(1)
    assert in_ci == in_hook
