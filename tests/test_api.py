from __future__ import annotations

from pathlib import Path
import json
from unittest.mock import Mock

from fastapi.testclient import TestClient

from app.ai import AIServiceError
from app.config import Settings
from app.main import _bookmarklet, create_app


def settings(tmp_path: Path, market_file: Path) -> Settings:
    return Settings(
        username="admin",
        password="a-secure-test-password",
        alternate_passwords=(),
        database_path=tmp_path / "housing.db",
        market_data_path=market_file,
        log_level="INFO",
        max_upload_bytes=1024 * 1024,
        azure_openai_endpoint=None,
        azure_openai_deployment="gpt-4-1-mini",
        azure_openai_api_version="2024-10-21",
        azure_openai_api_key=None,
        azure_openai_use_managed_identity=False,
    )


def test_json_import_and_ranking(tmp_path: Path, market_file: Path) -> None:
    app = create_app(settings(tmp_path, market_file))
    client = TestClient(app)
    auth = ("admin", "a-secure-test-password")
    response = client.post(
        "/imports",
        data={
            "input_text": (
                '{"title":"Piso Sagrera","price":300000,"built_area_m2":80,'
                '"neighborhood":"la Sagrera","description":"Exterior"}'
            )
        },
        headers={"accept": "application/json"},
        auth=auth,
    )
    assert response.status_code == 200
    assert response.json()["created"] == 1

    listings = client.get("/api/listings", auth=auth)
    assert listings.status_code == 200
    assert listings.json()[0]["listing"]["title"] == "Piso Sagrera"


def test_unstructured_import_requires_ai(tmp_path: Path, market_file: Path) -> None:
    app = create_app(settings(tmp_path, market_file))
    client = TestClient(app)
    response = client.post(
        "/imports",
        data={"input_text": "Piso de 80 m2 por 300.000 euros"},
        headers={"accept": "application/json"},
        auth=("admin", "a-secure-test-password"),
    )
    assert response.status_code == 422


def test_bookmarklet_receiver_rejects_invalid_token(
    tmp_path: Path, market_file: Path
) -> None:
    client = TestClient(create_app(settings(tmp_path, market_file)))
    response = client.get("/bookmarklet/receiver?token=invalid")
    assert response.status_code == 401


def test_bookmarklet_import_accepts_structured_cards(
    tmp_path: Path, market_file: Path
) -> None:
    app = create_app(settings(tmp_path, market_file))
    client = TestClient(app)
    from app.security import issue_capture_token

    token = issue_capture_token("admin", "a-secure-test-password")
    payload = {
        "source_url": "https://www.idealista.com/fav-list/8509868",
        "title": "Lista de favoritos",
        "text": "Piso Sagrera 300.000 euros 80 m2",
        "cards": [
            {
                "external_id": "123456",
                "source_url": "https://www.idealista.com/inmueble/123456/",
                "title": "Piso Sagrera",
                "price": 300000,
                "built_area_m2": 80,
                "neighborhood": "la Sagrera",
                "image_urls": [
                    "https://img4.idealista.com/blur/WEB_LISTING/0/id.provided.webp"
                ],
            }
        ],
    }
    response = client.post(
        "/bookmarklet/import",
        data={"token": token, "payload": json.dumps(payload)},
    )
    assert response.status_code == 200
    assert response.json()["created"] == 1
    assert response.json()["dashboard_url"] == "/"

    listing = client.get("/api/listings/1", auth=("admin", "a-secure-test-password"))
    assert listing.json()["listing"]["image_urls"] == [
        "https://img4.idealista.com/blur/WEB_LISTING/0/id.provided.webp"
    ]
    dashboard = client.get("/", auth=("admin", "a-secure-test-password"))
    assert "img4.idealista.com/blur/WEB_LISTING" in dashboard.text
    detail = client.get("/listings/1", auth=("admin", "a-secure-test-password"))
    assert "Foto 1 de Piso Sagrera" in detail.text


def test_bookmarklet_reports_azure_model_error(
    tmp_path: Path, market_file: Path
) -> None:
    app = create_app(settings(tmp_path, market_file))
    app.state.ai.client = Mock()
    app.state.ai.analyze = Mock(
        side_effect=AIServiceError(
            "El modelo de Azure no está disponible por un problema de acceso."
        )
    )
    client = TestClient(app)
    from app.security import issue_capture_token

    token = issue_capture_token("admin", "a-secure-test-password")
    payload = {
        "source_url": "https://www.idealista.com/inmueble/123456/",
        "title": "Piso Sagrera",
        "text": "Piso Sagrera 300.000 euros 80 m2",
        "cards": [
            {
                "external_id": "123456",
                "title": "Piso Sagrera",
                "price": 300000,
                "built_area_m2": 80,
                "neighborhood": "la Sagrera",
            }
        ],
    }
    response = client.post(
        "/bookmarklet/import",
        data={"token": token, "payload": json.dumps(payload)},
    )
    assert response.status_code == 503
    assert response.json()["detail"].startswith("El modelo de Azure")


def test_bookmarklet_uses_fragment_transport() -> None:
    bookmarklet = _bookmarklet("https://example.test", "token")
    assert "#capture=" in bookmarklet
    assert "location.href=" in bookmarklet
    assert "currentSrc" in bookmarklet
    assert "image_urls" in bookmarklet
    assert "setInterval" not in bookmarklet
