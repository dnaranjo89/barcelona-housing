from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from test_api import settings


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "http://www.idealista.com/", "https://idealista.com.other.test/",
])
def test_reject_invalid_idealista_configuration(monkeypatch, url):
    monkeypatch.setenv("APP_USERNAME", "admin")
    monkeypatch.setenv("APP_PASSWORD", "a-secure-test-password")
    monkeypatch.setenv("AZURE_OPENAI_USE_MANAGED_IDENTITY", "false")
    monkeypatch.setenv("IDEALISTA_LIST_URL", url)
    with pytest.raises(ValueError, match="IDEALISTA_LIST_URL"):
        Settings.from_env()


def test_idealista_link_comes_from_private_configuration(tmp_path, market_file):
    config = replace(settings(tmp_path, market_file), idealista_list_url="https://www.idealista.com/fav-list/example/")
    response = TestClient(create_app(config)).get("/", auth=("admin", "a-secure-test-password"))
    assert 'href="https://www.idealista.com/fav-list/example/"' in response.text
