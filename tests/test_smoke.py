"""Smoke test: checks that the test setup itself works."""

import sys


def test_python_version_is_supported() -> None:
    assert sys.version_info >= (3, 12)
