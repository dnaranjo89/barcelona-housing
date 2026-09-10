from __future__ import annotations

import base64
import hashlib
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.map_site import MAP_FILES, MAP_ROOT
from test_api import settings


AUTH = ("admin", "a-secure-test-password")


@pytest.fixture
def client(tmp_path: Path, market_file: Path):
    return TestClient(create_app(settings(tmp_path, market_file)))


@pytest.mark.parametrize("filename", MAP_FILES)
def test_map_assets_are_served_unchanged_with_correct_type(client, filename):
    response = client.get("/mapa/" + filename, auth=AUTH)
    assert response.status_code == 200
    assert response.content == (MAP_ROOT / filename).read_bytes()
    assert response.headers["content-type"].startswith(MAP_FILES[filename])
    assert response.headers["cache-control"] == "private, no-cache"


def test_map_home_and_navigation(client):
    response = client.get("/mapa/", auth=AUTH)
    assert response.content == (MAP_ROOT / "index.html").read_bytes()
    assert client.get("/mapa", auth=AUTH, follow_redirects=False).status_code == 307
    assert 'href="/mapa/"' in client.get("/", auth=AUTH).text
    assert "calculadora.html" in response.text
    assert "sagrera.html" in response.text


@pytest.mark.parametrize("path", ["/mapa/", "/mapa/index.html", "/mapa/datasets.json"])
def test_map_requires_existing_login(client, path):
    response = client.get(path, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].startswith("/login?next=")


@pytest.mark.parametrize("path", [
    "/mapa/.env", "/mapa/README.md", "/mapa/main.py",
    "/mapa/app/main.py", "/mapa/..%2F.env", "/mapa/data/housing.db",
])
def test_map_does_not_expose_repository_or_local_state(client, path):
    assert client.get(path, auth=AUTH).status_code == 404


@pytest.mark.parametrize("filename", ["index.html", "calculadora.html", "sagrera.html"])
def test_map_inline_scripts_have_exact_csp_hashes(client, filename):
    response = client.get("/mapa/" + filename, auth=AUTH)
    csp = response.headers["content-security-policy"]
    scripts = re.findall(r"<script>(.*?)</script>", response.text, flags=re.S)
    assert scripts
    for script in scripts:
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        assert f"'sha256-{digest}'" in csp
    script_policy = csp.split("script-src ", 1)[1].split(";", 1)[0]
    assert "'unsafe-inline'" not in script_policy
    assert "https://cdn.jsdelivr.net" in script_policy
    assert "https://unpkg.com" in csp
    assert "https://*.basemaps.cartocdn.com" in csp
    dashboard_csp = client.get("/", auth=AUTH).headers["content-security-policy"]
    assert "cdn.jsdelivr.net" not in dashboard_csp
    assert "unpkg.com" not in dashboard_csp


def test_missing_map_asset_is_reported(client, monkeypatch, tmp_path):
    monkeypatch.setattr("app.main.MAP_ROOT", tmp_path)
    response = client.get("/mapa/", auth=AUTH)
    assert response.status_code == 503
    assert "Falta un archivo" in response.json()["detail"]
