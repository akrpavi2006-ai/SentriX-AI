"""Pytest fixtures isolating test runs to a temporary SQLite DB so live dashboard history is untouched."""

from __future__ import annotations

import pytest

from app.storage import repository as repo_module


@pytest.fixture(autouse=True, scope="session")
def isolated_test_database(tmp_path_factory):
    tmp_db = tmp_path_factory.mktemp("sentrix_test_db") / "test_sentrix.db"
    original = repo_module._repo_instance
    repo_module._repo_instance = repo_module.SentrixRepository(db_path=tmp_db)
    yield
    repo_module._repo_instance = original
