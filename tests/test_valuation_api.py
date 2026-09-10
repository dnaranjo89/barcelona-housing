from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.database import connect
from app.main import create_app
from app.models import AIAnalysis
from app.security import issue_capture_token
from test_api import settings


AUTH = ("admin", "a-secure-test-password")
LISTING = {
    "external_id": "valuation-test", "title": "Piso", "price": 300000,
    "built_area_m2": 80, "neighborhood": "la Sagrera",
    "source_url": "https://www.idealista.com/inmueble/123456/",
}


def ai_analysis(criterion="good"):
    return AIAnalysis(
        summary="Resumen", recommendation="vigilar", condition_assessment="Estado",
        quality_score=60, risk_penalty=5, pros=[], risks=[], questions=[], evidence=[],
        valuation_factors=[{
            "key": "condition", "criterion": criterion, "evidence": "Estado según anuncio",
            "source": "anuncio", "confidence": 0.8,
        }],
    )


@pytest.fixture
def imported_app(tmp_path: Path, market_file: Path):
    app = create_app(settings(tmp_path, market_file))
    app.state.ai.client = Mock()
    app.state.ai.analyze = Mock(return_value=ai_analysis())
    client = TestClient(app)
    response = client.post("/imports", data={"input_text": json.dumps(LISTING)},
                           headers={"accept": "application/json"}, auth=AUTH)
    assert response.status_code == 200, response.text
    return app, client


def factor(valuation, key="condition"):
    return next(f for f in valuation["factors"] if f["key"] == key)


def edit(key="condition", coefficient=1.06, reason="Revisado en visita"):
    return {"changes": [{
        "key": key, "override": {"coefficient": coefficient, "reason": reason},
    }]}


def test_import_autofills_and_exposes_factors(imported_app):
    app, client = imported_app
    item = client.get("/api/listings/1", auth=AUTH).json()
    valuation = item["analysis"]["valuation"]
    assert factor(valuation)["proposed_coefficient"] == 1.05
    assert valuation["estimated_value"] == 327600
    assert len(valuation["factors"]) == 7


def test_preview_does_not_persist_and_save_does_not_change_ranking(imported_app):
    app, client = imported_app
    original = client.get("/api/listings/1", auth=AUTH).json()
    snapshots = len(app.state.repository.price_history(1))
    response = client.post("/api/listings/1/valuation/preview", json=edit(), auth=AUTH)
    assert response.status_code == 200
    assert response.json()["estimated_value"] == 330720
    assert client.get("/api/listings/1", auth=AUTH).json() == original
    assert len(app.state.repository.price_history(1)) == snapshots

    saved = client.patch("/api/listings/1/valuation", json=edit(), auth=AUTH)
    assert saved.status_code == 200
    item = client.get("/api/listings/1", auth=AUTH).json()
    assert item["analysis"]["valuation"] == saved.json()
    assert item["analysis"]["opportunity_score"] == original["analysis"]["opportunity_score"]
    assert item["analysis"]["breakdown"] == original["analysis"]["breakdown"]
    assert item["analysis"]["acquisition_cost"] == original["analysis"]["acquisition_cost"]
    assert item["analysis"]["ai"] == original["analysis"]["ai"]
    assert len(app.state.repository.price_history(1)) == snapshots + 1
    with connect(app.state.repository.path) as connection:
        latest = connection.execute(
            "SELECT analysis_json FROM listing_snapshots ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert json.loads(latest["analysis_json"])["valuation"] == saved.json()

    restarted = TestClient(create_app(app.state.settings))
    assert restarted.get("/api/listings/1", auth=AUTH).json()["analysis"]["valuation"] == saved.json()


@pytest.mark.parametrize("route", ["reanalysis", "import", "bookmarklet"])
def test_manual_overrides_survive_all_reanalysis_paths(imported_app, route):
    app, client = imported_app
    assert client.patch("/api/listings/1/valuation", json=edit(), auth=AUTH).status_code == 200
    app.state.ai.analyze.return_value = ai_analysis("renovated")
    if route == "reanalysis":
        response = client.post("/listings/1/reanalyze", auth=AUTH, follow_redirects=False)
        assert response.status_code == 303
    elif route == "import":
        response = client.post(
            "/imports", data={"input_text": json.dumps({**LISTING, "price": 310000})},
            headers={"accept": "application/json"}, auth=AUTH,
        )
        assert response.status_code == 200
        assert response.json()["updated"] == 1
    else:
        response = client.post("/bookmarklet/import", data={
            "token": issue_capture_token(*AUTH),
            "payload": json.dumps({
                "source_url": LISTING["source_url"], "title": "Piso", "text": "",
                "cards": [{**LISTING, "price": 310000}],
            }),
        })
        assert response.status_code == 200
        assert response.json()["created"] == 0
    item = client.get("/api/listings/1", auth=AUTH).json()
    current = factor(item["analysis"]["valuation"])
    assert current["proposed_coefficient"] == 1.125
    assert current["applied_coefficient"] == 1.06
    assert current["override"]["reason"] == "Revisado en visita"
    assert item["analysis"]["valuation"]["estimated_value"] == 330720

    response = client.patch("/api/listings/1/valuation", auth=AUTH, json={
        "changes": [{"key": "condition", "override": None}],
    })
    assert response.status_code == 200
    assert factor(response.json())["applied_coefficient"] == 1.125
    assert factor(response.json())["override"] is None


def test_independent_manual_changes_are_merged(imported_app):
    _, client = imported_app
    assert client.patch("/api/listings/1/valuation", json=edit(), auth=AUTH).status_code == 200
    response = client.patch("/api/listings/1/valuation", json=edit("floor", 0.97), auth=AUTH)
    assert response.status_code == 200
    assert factor(response.json())["applied_coefficient"] == 1.06
    assert factor(response.json(), "floor")["applied_coefficient"] == 0.97
    response = client.patch("/api/listings/1/valuation", auth=AUTH, json={
        "changes": [{"key": "floor", "override": None}],
    })
    assert factor(response.json())["override"] is not None
    assert factor(response.json(), "floor")["override"] is None


@pytest.mark.parametrize("payload", [
    edit(coefficient=2),
    edit("energy", 0.9),
    {"changes": [{"key": "unknown_key", "override": None}]},
    {"changes": [{"key": "condition", "override": {"coefficient": 1.1, "criterion": "high_lift"}}]},
    {"changes": [{"key": "floor", "override": None}, {"key": "floor", "override": None}]},
    {"changes": [{"key": "condition", "override": {"coefficient": "NaN"}}]},
    {"changes": [{"key": "condition", "override": {"coefficient": 1, "reason": "a" * 501}}]},
])
def test_invalid_requests_do_not_mutate_storage(imported_app, payload):
    _, client = imported_app
    before = client.get("/api/listings/1", auth=AUTH).json()
    for method, path in [
        (client.patch, "/api/listings/1/valuation"),
        (client.post, "/api/listings/1/valuation/preview"),
    ]:
        response = method(path, json=payload, auth=AUTH)
        assert response.status_code == 422, response.text
        assert client.get("/api/listings/1", auth=AUTH).json() == before


def test_authentication_and_not_found(imported_app):
    _, client = imported_app
    for method, suffix in [(client.patch, ""), (client.post, "/preview")]:
        path = "/api/listings/1/valuation" + suffix
        assert method(path, json=edit()).status_code == 401
        assert method("/api/listings/999/valuation" + suffix, json=edit(), auth=AUTH).status_code == 404


def test_legacy_data_without_valuation_remains_editable(imported_app):
    app, client = imported_app
    with connect(app.state.repository.path) as connection:
        row = connection.execute("SELECT analysis_json FROM listings WHERE id = 1").fetchone()
        old = json.loads(row["analysis_json"])
        old.pop("valuation")
        old["ai"].pop("valuation_factors")
        connection.execute("UPDATE listings SET analysis_json = ? WHERE id = 1", (json.dumps(old),))
    assert client.get("/listings/1", auth=AUTH).status_code == 200
    response = client.post("/api/listings/1/valuation/preview", json={"changes": []}, auth=AUTH)
    assert response.status_code == 200
    assert all(f["observation"]["criterion"] == "unknown" for f in response.json()["factors"])
    assert client.patch("/api/listings/1/valuation", json=edit(), auth=AUTH).status_code == 200


def test_unconfigured_ai_allows_manual_factors_without_price_base(tmp_path, market_file):
    app = create_app(settings(tmp_path, market_file))
    client = TestClient(app)
    response = client.post("/imports", data={
        "input_text": json.dumps({**LISTING, "neighborhood": None}),
    }, headers={"accept": "application/json"}, auth=AUTH)
    assert response.status_code == 200
    response = client.patch("/api/listings/1/valuation", json=edit(), auth=AUTH)
    assert response.status_code == 200
    assert response.json()["estimated_value"] is None
    assert factor(response.json())["override"]["coefficient"] == 1.06


def test_saved_override_survives_reanalysis_without_ai(imported_app):
    app, client = imported_app
    assert client.patch("/api/listings/1/valuation", json=edit(), auth=AUTH).status_code == 200
    app.state.ai.client = None
    response = client.post("/listings/1/reanalyze", auth=AUTH, follow_redirects=False)
    assert response.status_code == 303
    item = client.get("/api/listings/1", auth=AUTH).json()
    assert item["analysis"]["ai_used"] is False
    assert factor(item["analysis"]["valuation"])["applied_coefficient"] == 1.06
    assert factor(item["analysis"]["valuation"])["observation"]["source"] == "pendiente"


def test_failed_reanalysis_keeps_manual_edits_and_old_proposals(imported_app):
    from app.ai import AIServiceError

    app, client = imported_app
    client.patch("/api/listings/1/valuation", json=edit(), auth=AUTH)
    original = client.get("/api/listings/1", auth=AUTH).json()
    app.state.ai.analyze.side_effect = AIServiceError("Modelo no disponible")
    response = client.post("/listings/1/reanalyze", auth=AUTH, follow_redirects=False)
    assert response.status_code == 503
    assert client.get("/api/listings/1", auth=AUTH).json() == original


def test_parallel_factor_patches_do_not_lose_other_manual_changes(imported_app):
    from concurrent.futures import ThreadPoolExecutor

    from app.valuation import ValuationEdits

    app, client = imported_app

    def save(payload):
        return app.state.repository.edit_valuation(
            1, ValuationEdits.model_validate(payload), persist=True
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(save, [edit(), edit("floor", 0.97)]))
    assert all(result is not None for result in results)
    valuation = client.get("/api/listings/1", auth=AUTH).json()["analysis"]["valuation"]
    assert factor(valuation)["applied_coefficient"] == 1.06
    assert factor(valuation, "floor")["applied_coefficient"] == 0.97


def test_detail_has_independent_editor_and_escaped_evidence(imported_app):
    from html.parser import HTMLParser

    class DetailParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.stack = []
            self.valuation_parent = None
            self.factor_count = 0
            self.ids = []
            self.scripts = []

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if attributes.get("id"):
                self.ids.append(attributes["id"])
            if attributes.get("id") == "valuation":
                self.valuation_parent = self.stack[-1]
            if "data-factor" in attributes:
                self.factor_count += 1
            if tag == "script":
                self.scripts.append(attributes.get("src"))
            if tag not in {"input", "img", "link", "meta", "br", "hr"}:
                self.stack.append(tag)

        def handle_endtag(self, tag):
            assert self.stack.pop() == tag

    app, client = imported_app
    malicious = ai_analysis().model_dump()
    malicious["valuation_factors"][0]["evidence"] = '<script>alert("evidence")</script>'
    app.state.ai.analyze.return_value = AIAnalysis.model_validate(malicious)
    assert client.post("/listings/1/reanalyze", auth=AUTH, follow_redirects=False).status_code == 303
    response = client.get("/listings/1", auth=AUTH)
    assert response.status_code == 200
    parser = DetailParser()
    parser.feed(response.text)
    assert not parser.stack
    assert parser.valuation_parent == "main"
    assert parser.factor_count == 7
    assert len(parser.ids) == len(set(parser.ids))
    assert parser.scripts == ["/static/valuation.js"]
    assert '<script>alert("evidence")</script>' not in response.text
    assert "&lt;script&gt;" in response.text
    assert "Guardar cambios" in response.text
    assert "Restaurar todos a IA" in response.text
    assert "Precio frente a mercado" in response.text
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert client.get("/static/valuation.js").status_code == 200
