"""Fixtures of the tests of the agent skill."""

from pathlib import Path
from typing import Any

import pytest

from pipeline.tests.skills.example import build_cache, obslib


@pytest.fixture
def cache(tmp_path: Path) -> Path:
    return build_cache(tmp_path / "cache")


@pytest.fixture
def manifest(cache: Path) -> dict[str, Any]:
    return obslib.require_cache(cache)
