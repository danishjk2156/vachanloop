"""Shared pytest configuration.

Enables AUTH_DISABLED=true by default so the 8 existing feature test suites focus
on domain behavior against an isolated SQLite DB, while `test_auth_isolation.py`
explicitly enables strict Supabase JWT verification and tests cross-user IDOR isolation.
"""

import pytest

from backend.config import get_settings


@pytest.fixture(autouse=True)
def _default_test_auth_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_DISABLED", "true")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "")
    monkeypatch.setenv("DATABASE_URL", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
