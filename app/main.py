from __future__ import annotations

import logging
import json
import secrets
from pathlib import Path
from typing import Annotated
from urllib.parse import parse_qs, quote, urlparse

from fastapi import (
    Depends,
    FastAPI,
    Form,
    HTTPException,
    Request,
    status,
)
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.middleware.gzip import GZipMiddleware
from starlette.concurrency import run_in_threadpool

from app.ai import AIServiceError, AIUnavailableError, HousingAI
from app.config import Settings
from app.database import HousingRepository
from app.importers import build_material
from app.market import MarketData
from app.map_site import MAP_FILES, MAP_ROOT, map_content_security_policy
from app.models import ImportResult, ListingInput, StoredListing
from app.scoring import score_listing
from app.valuation import (
    FACTOR_RULES,
    AdjustedValuation,
    ValuationEdits,
    manual_overrides,
    valuation_for_listing,
)
from app.security import (
    SESSION_COOKIE,
    SESSION_MAX_AGE_SECONDS,
    LoginThrottle,
    issue_capture_token,
    issue_session,
    verify_capture_token,
    verify_session,
)

BASE_DIR = Path(__file__).resolve().parent
LOGGER = logging.getLogger(__name__)
security = HTTPBasic(auto_error=False)
MAX_LOGIN_BODY_BYTES = 4096
MAX_CAPTURE_PAYLOAD_BYTES = 200_000
WIKIBARRIO_URL = (
    "https://www.wikibarrio.es/"
    "#v=net_income_pc&z=11.00&c=41.3874%2C2.1686&lang=es"
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "connect-src 'self'; img-src 'self' data: https://idealista.com "
        "https://*.idealista.com; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'"
    ),
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        response = await call_next(request)
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        return response


def _parse_form(body: bytes) -> dict[str, str]:
    if len(body) > MAX_LOGIN_BODY_BYTES:
        return {}
    try:
        parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True)
    except UnicodeDecodeError:
        return {}
    return {key: values[0] for key, values in parsed.items() if values}


def _secure_request(request: Request) -> bool:
    forwarded = request.headers.get("x-forwarded-proto", "")
    return (forwarded.split(",")[0].strip().lower() or request.url.scheme) == "https"


def _safe_next(target: str) -> str:
    if not target.startswith("/") or target.startswith("//") or "\\" in target:
        return "/"
    return target


def _bookmarklet(origin: str, token: str) -> str:
    receiver = f"{origin}/bookmarklet/receiver?token={token}"
    script = (
        "(()=>{try{"
        "const n=s=>{const m=(s||'').replace(/\\./g,'').match(/[\\d]+/);return m?Number(m[0]):null};"
        "const imgs=e=>[...e.querySelectorAll('img')].map(i=>i.currentSrc||i.src||i.dataset.src)"
        ".filter((u,i,a)=>u&&/^https:\\/\\/([^.]+\\.)*idealista\\.com\\//i.test(u)&&a.indexOf(u)===i).slice(0,20);"
        "const cards=[...document.querySelectorAll('article.item')].map(a=>{"
        "const l=a.querySelector('a.item-link');"
        "const ds=[...a.querySelectorAll('.item-detail')].map(x=>x.innerText.trim());"
        "const area=ds.map(x=>{const m=x.match(/([\\d.,]+)\\s*m[²2]/i);return m?n(m[1]):null}).find(Boolean);"
        "return {external_id:a.dataset.adid||null,source_url:l?new URL(l.getAttribute('href'),location.href).href:null,"
        "title:(l&&(l.title||l.innerText.trim()))||'Anuncio Idealista',"
        "price:n(a.querySelector('.item-price')?.innerText),built_area_m2:area,"
        "description:ds.join(' · '),image_urls:imgs(a)}"
        "}).filter(x=>x.price&&x.built_area_m2);"
        "const limit=cards.length?2500:12000;"
        "const payload=JSON.stringify({source_url:location.href,title:document.title,"
        "text:(document.body?.innerText||'').slice(0,limit),cards,image_urls:imgs(document)});"
        "const bytes=new TextEncoder().encode(payload);let binary='';"
        "for(const byte of bytes)binary+=String.fromCharCode(byte);"
        "const encoded=btoa(binary).replace(/\\+/g,'-').replace(/\\//g,'_').replace(/=+$/,'');"
        f"location.href={json.dumps(receiver)}+'#capture='+encoded;"
        "}catch(e){alert('Housing Analyzer: '+e.message)}})()"
    )
    return f"javascript:{script}"


def _capture_source(payload: object) -> tuple[str, str, list[ListingInput], list[str]]:
    if not isinstance(payload, dict):
        raise ValueError("capture payload must be an object")
    source_url = payload.get("source_url")
    text = payload.get("text")
    cards = payload.get("cards", [])
    if not isinstance(source_url, str) or not isinstance(text, str):
        raise ValueError("capture payload is missing source_url or text")
    parsed = urlparse(source_url)
    hostname = (parsed.hostname or "").lower()
    if hostname != "idealista.com" and not hostname.endswith(".idealista.com"):
        raise ValueError("only idealista.com pages can be captured")
    if len(text) > 60_000:
        raise ValueError("captured page text exceeds 60,000 characters")
    lowered = f"{payload.get('title', '')}\n{text[:1000]}".lower()
    if "raspa" in lowered or "captcha" in lowered or "verificación del dispositivo" in lowered:
        raise ValueError("Idealista is showing a verification page; open the listing normally first")
    if not isinstance(cards, list) or len(cards) > 20:
        raise ValueError("captured cards must be a list of at most 20 items")
    image_urls = payload.get("image_urls", [])
    if not isinstance(image_urls, list):
        raise ValueError("captured image URLs must be a list")
    validated_images = ListingInput.validate_image_urls(image_urls)
    structured: list[ListingInput] = []
    for card in cards:
        if not isinstance(card, dict):
            continue
        card.setdefault("source_url", source_url)
        structured.append(ListingInput.model_validate(card))
    return source_url, text, structured, validated_images


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or Settings.from_env()
    logging.basicConfig(
        level=getattr(logging, resolved.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    repository = HousingRepository(resolved.database_path)
    repository.initialize()
    market = MarketData(resolved.market_data_path)
    ai = HousingAI(resolved)
    throttle = LoginThrottle()

    app = FastAPI(title="Barcelona Housing Opportunities", version="0.1.0")
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
    templates = Jinja2Templates(directory=BASE_DIR / "templates")

    app.state.settings = resolved
    app.state.repository = repository
    app.state.market = market
    app.state.ai = ai

    accepted_passwords = (resolved.password, *resolved.alternate_passwords)

    def credentials_valid(username: str, password: str) -> bool:
        username_ok = secrets.compare_digest(username, resolved.username)
        password_ok = False
        for candidate in accepted_passwords:
            if secrets.compare_digest(password, candidate):
                password_ok = True
        return username_ok and password_ok

    def require_auth(
        request: Request,
        credentials: Annotated[HTTPBasicCredentials | None, Depends(security)],
    ) -> None:
        client = request.client.host if request.client else "unknown"
        if throttle.blocked(client):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers={"Retry-After": str(throttle.retry_after(client))},
            )
        token = request.cookies.get(SESSION_COOKIE)
        if token and verify_session(token, resolved.username, resolved.password):
            return
        if credentials and credentials_valid(credentials.username, credentials.password):
            throttle.reset(client)
            return
        if credentials:
            throttle.record_failure(client)
        if request.url.path.startswith("/api/"):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
        target = request.url.path
        if request.url.query:
            target += f"?{request.url.query}"
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Location": f"/login?next={target}"},
        )

    @app.exception_handler(status.HTTP_307_TEMPORARY_REDIRECT)
    async def redirect_handler(_: Request, exc: HTTPException) -> Response:
        location = (exc.headers or {}).get("Location", "/login")
        return RedirectResponse(location, status_code=303)

    @app.get("/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "ai_configured": ai.configured,
            "market_data": str(resolved.market_data_path),
        }

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request, next: str = "/") -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "login.html",
            {"next": _safe_next(next), "error": None},
        )

    @app.post("/login", response_model=None)
    async def login(request: Request) -> Response:
        client = request.client.host if request.client else "unknown"
        if throttle.blocked(client):
            return templates.TemplateResponse(
                request,
                "login.html",
                {
                    "next": "/",
                    "error": (
                        "Demasiados intentos. Vuelve a intentarlo en "
                        f"{throttle.retry_after(client)} segundos."
                    ),
                },
                status_code=429,
            )
        form = _parse_form(await request.body())
        username = form.get("username", "")
        password = form.get("password", "")
        target = _safe_next(form.get("next", "/"))
        if not credentials_valid(username, password):
            throttle.record_failure(client)
            return templates.TemplateResponse(
                request,
                "login.html",
                {"next": target, "error": "Credenciales incorrectas."},
                status_code=401,
            )
        throttle.reset(client)
        response = RedirectResponse(target, status_code=303)
        response.set_cookie(
            SESSION_COOKIE,
            issue_session(resolved.username, resolved.password),
            max_age=SESSION_MAX_AGE_SECONDS,
            httponly=True,
            secure=_secure_request(request),
            samesite="lax",
        )
        return response

    @app.post("/logout")
    def logout() -> Response:
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(SESSION_COOKIE)
        return response

    @app.get("/", response_class=HTMLResponse)
    def dashboard(
        request: Request,
        _auth: None = Depends(require_auth),
        message: str | None = None,
        error: str | None = None,
    ) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "dashboard.html",
            {
                "listings": repository.list(),
                "message": message,
                "error": error,
                "ai_configured": ai.configured,
                "idealista_list_url": resolved.idealista_list_url,
                "wikibarrio_url": WIKIBARRIO_URL,
                "bookmarklet": _bookmarklet(
                    str(request.base_url).rstrip("/"),
                    issue_capture_token(resolved.username, resolved.password),
                ),
            },
        )

    def serve_map_file(filename: str) -> FileResponse:
        if filename not in MAP_FILES:
            raise HTTPException(status_code=404)
        path = MAP_ROOT / filename
        if not path.is_file():
            LOGGER.error("Map deployment is missing required asset: %s", filename)
            raise HTTPException(status_code=503, detail="Falta un archivo del mapa en el despliegue.")
        headers = {"Cache-Control": "private, no-cache"}
        if MAP_FILES[filename] == "text/html":
            headers["Content-Security-Policy"] = map_content_security_policy(path)
        return FileResponse(path, media_type=MAP_FILES[filename], headers=headers)

    @app.get("/mapa/", response_class=FileResponse)
    def map_home(_auth: None = Depends(require_auth)) -> FileResponse:
        return serve_map_file("index.html")

    @app.get("/mapa/{filename}", response_class=FileResponse)
    def map_asset(filename: str, _auth: None = Depends(require_auth)) -> FileResponse:
        return serve_map_file(filename)

    @app.post("/imports", response_model=None)
    async def import_listings(
        request: Request,
        _auth: None = Depends(require_auth),
        input_text: Annotated[str, Form()] = "",
    ) -> Response:
        run_id = repository.start_import("texto pegado")
        try:
            material = build_material(input_text, [])
            listings = list(material.structured)
            if material.text or material.images:
                extracted = await run_in_threadpool(
                    ai.extract, material.text, material.images
                )
                listings.extend(extracted)
            if not listings:
                raise ValueError("no se ha encontrado ningún anuncio para importar")
            if len(listings) > 20:
                raise ValueError("una importación está limitada a 20 anuncios")

            pending = []
            for listing in listings:
                context = market.context(listing.neighborhood)
                ai_analysis = (
                    await run_in_threadpool(ai.analyze, listing, context)
                    if ai.configured
                    else None
                )
                analysis = score_listing(listing, market, ai_analysis)
                pending.append((listing, analysis))
            stored, created_count = repository.upsert_many(run_id, pending)
            repository.finish_import(
                run_id,
                imported=len(stored),
                created=created_count,
                updated=len(stored) - created_count,
            )
        except (ValueError, AIUnavailableError) as exc:
            repository.fail_import(run_id, str(exc))
            if request.headers.get("accept", "").startswith("application/json"):
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            return RedirectResponse(
                f"/?error={quote(str(exc))}",
                status_code=303,
            )
        except AIServiceError as exc:
            LOGGER.warning("Import run %s could not reach Azure OpenAI: %s", run_id, exc)
            repository.fail_import(run_id, str(exc))
            if request.headers.get("accept", "").startswith("application/json"):
                raise HTTPException(status_code=503, detail=str(exc)) from exc
            return RedirectResponse(f"/?error={quote(str(exc))}", status_code=303)
        except Exception as exc:
            LOGGER.exception("Import run %s failed", run_id)
            repository.fail_import(run_id, str(exc))
            if request.headers.get("accept", "").startswith("application/json"):
                raise HTTPException(status_code=502, detail="falló el análisis") from exc
            return RedirectResponse("/?error=Falló el análisis de la importación", status_code=303)

        result = ImportResult(
            run_id=run_id,
            imported=len(stored),
            created=created_count,
            updated=len(stored) - created_count,
            listings=stored,
        )
        if request.headers.get("accept", "").startswith("application/json"):
            return JSONResponse(result.model_dump(mode="json"))
        return RedirectResponse(
            f"/?message=Importados {len(stored)} anuncios",
            status_code=303,
        )

    @app.get("/bookmarklet/receiver", response_class=HTMLResponse)
    def bookmarklet_receiver(request: Request, token: str) -> HTMLResponse:
        if not verify_capture_token(token, resolved.username, resolved.password):
            raise HTTPException(status_code=401, detail="invalid capture token")
        return templates.TemplateResponse(
            request,
            "bookmarklet_receiver.html",
            {"token": token},
        )

    @app.post("/bookmarklet/import")
    async def bookmarklet_import(
        token: Annotated[str, Form()],
        payload: Annotated[str, Form()],
    ) -> dict[str, object]:
        if not verify_capture_token(token, resolved.username, resolved.password):
            raise HTTPException(status_code=401, detail="invalid capture token")
        if len(payload.encode()) > MAX_CAPTURE_PAYLOAD_BYTES:
            raise HTTPException(status_code=413, detail="capture payload is too large")
        run_id = repository.start_import("bookmarklet Idealista")
        try:
            source_url, text, listings, page_image_urls = _capture_source(
                json.loads(payload)
            )
            if not listings:
                listings = await run_in_threadpool(
                    ai.extract,
                    f"URL original: {source_url}\n\n{text}",
                    [],
                )
            normalized = [
                listing.model_copy(
                    update={
                        "source_url": listing.source_url or source_url,
                        "image_urls": (
                            listing.image_urls
                            or (page_image_urls if len(listings) == 1 else [])
                        ),
                    }
                )
                for listing in listings
            ]
            pending = []
            for listing in normalized:
                context = market.context(listing.neighborhood)
                ai_analysis = (
                    await run_in_threadpool(ai.analyze, listing, context)
                    if ai.configured
                    else None
                )
                pending.append((listing, score_listing(listing, market, ai_analysis)))
            stored, created_count = repository.upsert_many(run_id, pending)
            repository.finish_import(
                run_id,
                imported=len(stored),
                created=created_count,
                updated=len(stored) - created_count,
            )
            return {
                "imported": len(stored),
                "created": created_count,
                "dashboard_url": "/",
            }
        except (json.JSONDecodeError, ValueError, AIUnavailableError) as exc:
            repository.fail_import(run_id, str(exc))
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except AIServiceError as exc:
            LOGGER.warning(
                "Bookmarklet import run %s could not reach Azure OpenAI: %s",
                run_id,
                exc,
            )
            repository.fail_import(run_id, str(exc))
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            LOGGER.exception("Bookmarklet import run %s failed", run_id)
            repository.fail_import(run_id, str(exc))
            raise HTTPException(status_code=502, detail="falló el análisis") from exc

    @app.get("/listings/{listing_id}", response_class=HTMLResponse)
    def listing_detail(
        listing_id: int,
        request: Request,
        _auth: None = Depends(require_auth),
    ) -> HTMLResponse:
        listing = repository.get(listing_id)
        if listing is None:
            raise HTTPException(status_code=404)
        return templates.TemplateResponse(
            request,
            "detail.html",
            {
                "item": listing,
                "history": repository.price_history(listing_id),
                "valuation": valuation_for_listing(
                    listing.listing, listing.analysis,
                    manual_overrides(listing.analysis.valuation),
                ),
                "factor_rules": FACTOR_RULES,
            },
        )

    @app.post("/api/listings/{listing_id}/valuation/preview")
    def preview_valuation(
        listing_id: int,
        edits: ValuationEdits,
        _auth: None = Depends(require_auth),
    ) -> AdjustedValuation:
        valuation = repository.edit_valuation(listing_id, edits, persist=False)
        if valuation is None:
            raise HTTPException(status_code=404, detail="No se ha encontrado el inmueble.")
        return valuation

    @app.patch("/api/listings/{listing_id}/valuation")
    def save_valuation(
        listing_id: int,
        edits: ValuationEdits,
        _auth: None = Depends(require_auth),
    ) -> AdjustedValuation:
        valuation = repository.edit_valuation(listing_id, edits, persist=True)
        if valuation is None:
            raise HTTPException(status_code=404, detail="No se ha encontrado el inmueble.")
        return valuation

    @app.post("/listings/{listing_id}/reanalyze", response_model=None)
    def reanalyze(
        listing_id: int,
        _auth: None = Depends(require_auth),
    ) -> Response:
        existing = repository.get(listing_id)
        if existing is None:
            raise HTTPException(status_code=404)
        run_id = repository.start_import(f"reanálisis #{listing_id}")
        try:
            context = market.context(existing.listing.neighborhood)
            ai_analysis = ai.analyze(existing.listing, context) if ai.configured else None
            analysis = score_listing(existing.listing, market, ai_analysis)
            repository.upsert(run_id, existing.listing, analysis)
            repository.finish_import(run_id, 1, 0, 1)
        except AIServiceError as exc:
            LOGGER.warning(
                "Reanalysis for listing %s could not reach Azure OpenAI: %s",
                listing_id,
                exc,
            )
            repository.fail_import(run_id, str(exc))
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            LOGGER.exception("Reanalysis failed for listing %s", listing_id)
            repository.fail_import(run_id, str(exc))
            raise HTTPException(status_code=502, detail="falló el reanálisis") from exc
        return RedirectResponse(f"/listings/{listing_id}", status_code=303)

    @app.get("/api/listings")
    def api_listings(
        _auth: None = Depends(require_auth),
    ) -> list[dict[str, object]]:
        return [item.model_dump(mode="json") for item in repository.list()]

    @app.get("/api/listings/{listing_id}")
    def api_listing(
        listing_id: int,
        _auth: None = Depends(require_auth),
    ) -> dict[str, object]:
        listing = repository.get(listing_id)
        if listing is None:
            raise HTTPException(status_code=404)
        return listing.model_dump(mode="json")

    return app
