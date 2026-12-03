"""FastAPI application serving the Interactive CV & Gemini Resume Assistant."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import STATIC_DIR, Settings, load_settings
from app.cv_store import CvStore
from app.gemini_client import GeminiClient, GeminiError
from app.rate_limit import FaqCache, RateLimiter

logger = logging.getLogger("cv_app")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        first_ip = forwarded.split(",")[0].strip()
        if first_ip:
            return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _validate_chat_payload(
    raw_data: Any,
    *,
    max_message_chars: int,
    max_history_turns: int,
) -> tuple[str, list[dict[str, str]]]:
    if not isinstance(raw_data, dict):
        raise ValueError("JSON body must be an object.")

    raw_message = raw_data.get("message")
    if not isinstance(raw_message, str) or not raw_message.strip():
        raise LookupError("Message cannot be empty.")

    message = raw_message.strip()
    if len(message) > max_message_chars:
        raise LookupError(f"Message exceeds maximum length of {max_message_chars} characters.")

    raw_history = raw_data.get("history", [])
    if not isinstance(raw_history, list):
        raise LookupError("History must be a list of conversation turns.")
    if len(raw_history) > max_history_turns:
        raise LookupError(f"History cannot exceed {max_history_turns} turns.")

    clean_history: list[dict[str, str]] = []
    for item in raw_history:
        if not isinstance(item, dict):
            raise LookupError("Each history turn must be an object.")
        role = item.get("role")
        content = item.get("content")
        if role not in ("user", "assistant"):
            raise LookupError("History role must be 'user' or 'assistant'.")
        if not isinstance(content, str) or not content.strip():
            raise LookupError("History content must be a non-empty string.")
        if len(content) > max_message_chars * 2:
            raise LookupError("History content entry is too long.")
        clean_history.append({"role": role, "content": content.strip()})

    return message, clean_history


def create_app(
    *,
    settings: Settings | None = None,
    gemini_client: GeminiClient | None = None,
    rate_limiter: RateLimiter | None = None,
    faq_cache: FaqCache | None = None,
) -> FastAPI:
    cfg = settings or load_settings()
    cv_store = CvStore(cfg.cv_path)
    client = gemini_client or GeminiClient(
        api_key=cfg.gemini_api_key,
        model=cfg.gemini_model,
        fallback_models=cfg.gemini_fallback_models,
        timeout_seconds=cfg.gemini_timeout_seconds,
    )
    limiter = rate_limiter or RateLimiter(
        max_requests=cfg.rate_limit_requests,
        window_seconds=cfg.rate_limit_window_seconds,
    )
    cache = faq_cache or FaqCache(
        ttl_seconds=cfg.faq_cache_ttl_seconds,
        max_entries=cfg.faq_cache_max_entries,
    )

    app = FastAPI(
        title="AI-Powered CV & Resume Assistant",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
    )

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.middleware("http")
    async def structured_logging_middleware(request: Request, call_next: Any) -> Any:
        started = time.perf_counter()
        response = await call_next(request)
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        log_record = {
            "event": "http_request",
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "latency_ms": latency_ms,
            "client_ip": _client_ip(request),
        }
        logger.info(json.dumps(log_record))
        return response

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/cv")
    async def get_cv() -> dict[str, Any]:
        return cv_store.data

    @app.post("/api/chat")
    async def post_chat(request: Request) -> JSONResponse:
        raw_body = await request.body()
        if len(raw_body) > cfg.max_body_bytes:
            return JSONResponse(
                status_code=413,
                content={"detail": f"Request payload exceeds {cfg.max_body_bytes} bytes."},
            )

        try:
            parsed = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return JSONResponse(
                status_code=400,
                content={"detail": "Malformed JSON request body."},
            )

        try:
            message, history = _validate_chat_payload(
                parsed,
                max_message_chars=cfg.max_message_chars,
                max_history_turns=cfg.max_history_turns,
            )
        except ValueError as exc:
            return JSONResponse(status_code=400, content={"detail": str(exc)})
        except LookupError as exc:
            return JSONResponse(status_code=422, content={"detail": str(exc)})

        allowed, retry_after = limiter.check(_client_ip(request))
        if not allowed:
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": str(retry_after)},
                content={"detail": "Too many requests. Please wait before trying again."},
            )

        # Single-turn FAQ cache (bypassed on multi-turn conversations)
        if not history:
            cached = cache.get(message)
            if cached is not None:
                reply_text, model_name = cached
                return JSONResponse(
                    status_code=200,
                    content={"reply": reply_text, "model": model_name, "cached": True},
                )

        try:
            result = await client.generate_reply(
                system_instruction=cv_store.system_instruction,
                message=message,
                history=history,
            )
        except GeminiError as exc:
            headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
            return JSONResponse(
                status_code=exc.status_code,
                headers=headers,
                content={"detail": exc.message},
            )

        if not history:
            cache.set(message, result.text, result.model)

        return JSONResponse(
            status_code=200,
            content={"reply": result.text, "model": result.model, "cached": False},
        )

    return app


app = create_app()
