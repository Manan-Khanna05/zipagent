"""Environment fail-closed tests (spec part 15)."""

from __future__ import annotations

import pytest

from app.config import Settings


@pytest.mark.parametrize("env", ["prod", "production", "Prod", "PROD", "staging", "prd", ""])
def test_unknown_or_prod_envs_are_treated_as_prod(env):
    assert Settings(env=env).is_prod is True


@pytest.mark.parametrize("env", ["dev", "test", "local", "ci", "DEV", "  dev  "])
def test_explicit_non_prod_envs(env):
    assert Settings(env=env).is_prod is False
