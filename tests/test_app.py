"""ASGI and fault-injection tests for the AI-Powered CV & Resume Assistant."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx

from app.config import DATA_DIR, Settings
from app.gemini_client import GeminiClient
from app.main import create_app


def _make_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "gemini_api_key": "test-fake-key",
        "gemini_model": "gemini-3.8-flash",
        "gemini_fallback_models": ("gemini-3.5-flash-lite",),
        "gemini_timeout_seconds": 5.0,
        "cv_path": DATA_DIR / "cv.json",
        "max_body_bytes": 16 * 1024,
        "max_message_chars": 1000,
        "max_history_turns": 10,
        "rate_limit_requests": 20,
        "rate_limit_window_seconds": 60,
        "faq_cache_ttl_seconds": 300,
        "faq_cache_max_entries": 64,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _ok_gemini_response(text: str = "Deniz Kaya is an MIS student.") -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [
                {
                    "content": {
                        "parts": [{"text": text}],
                    }
                }
            ]
        },
    )


def _make_async_client(handler: Any, **settings_overrides: Any) -> httpx.AsyncClient:
    cfg = _make_settings(**settings_overrides)
    transport = httpx.MockTransport(handler)
    gemini = GeminiClient(
        api_key=cfg.gemini_api_key,
        model=cfg.gemini_model,
        fallback_models=cfg.gemini_fallback_models,
        timeout_seconds=cfg.gemini_timeout_seconds,
        transport=transport,
    )
    app = create_app(settings=cfg, gemini_client=gemini)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    )


def test_core_get_endpoints() -> None:
    async def run() -> None:
        async with _make_async_client(lambda req: _ok_gemini_response()) as client:
            res_health = await client.get("/healthz")
            assert res_health.status_code == 200
            assert res_health.json() == {"status": "ok"}

            res_index = await client.get("/")
            assert res_index.status_code == 200
            assert "Resume Assistant" in res_index.text

            res_cv = await client.get("/api/cv")
            assert res_cv.status_code == 200
            cv = res_cv.json()
            assert isinstance(cv.get("name"), str) and cv["name"]
            assert isinstance(cv.get("skills"), dict)

    asyncio.run(run())


def test_validation_error_paths() -> None:
    async def run() -> None:
        async with _make_async_client(lambda req: _ok_gemini_response()) as client:
            # 400 malformed JSON
            res_bad_json = await client.post(
                "/api/chat",
                content=b"{not-valid-json",
                headers={"Content-Type": "application/json"},
            )
            assert res_bad_json.status_code == 400

            # 413 payload > 16 KB
            huge_payload = b'{"message":"' + (b"a" * (17 * 1024)) + b'"}'
            res_too_large = await client.post(
                "/api/chat",
                content=huge_payload,
                headers={"Content-Type": "application/json"},
            )
            assert res_too_large.status_code == 413

            # 422 blank message
            res_blank = await client.post("/api/chat", json={"message": "   "})
            assert res_blank.status_code == 422

            # 422 > 10 history turns
            long_history = [{"role": "user", "content": f"msg {i}"} for i in range(11)]
            res_history = await client.post(
                "/api/chat",
                json={"message": "hello", "history": long_history},
            )
            assert res_history.status_code == 422

    asyncio.run(run())


def test_rate_limiting_returns_429_with_retry_after() -> None:
    async def run() -> None:
        async with _make_async_client(
            lambda req: _ok_gemini_response(),
            rate_limit_requests=2,
            rate_limit_window_seconds=60,
        ) as client:
            assert (await client.post("/api/chat", json={"message": "one"})).status_code == 200
            assert (await client.post("/api/chat", json={"message": "two"})).status_code == 200
            res_limited = await client.post("/api/chat", json={"message": "three"})
            assert res_limited.status_code == 429
            assert int(res_limited.headers["Retry-After"]) >= 1

    asyncio.run(run())


def test_upstream_fault_injection() -> None:
    async def run() -> None:
        # 502 malformed upstream JSON
        async with _make_async_client(lambda req: httpx.Response(200, content=b"not json")) as c_502:
            assert (await c_502.post("/api/chat", json={"message": "hello"})).status_code == 502

        # 503 upstream 429 + Retry-After
        async with _make_async_client(
            lambda req: httpx.Response(429, headers={"Retry-After": "12"}, json={"error": "quota"})
        ) as c_503:
            res_503 = await c_503.post("/api/chat", json={"message": "hello"})
            assert res_503.status_code == 503
            assert res_503.headers["Retry-After"] == "12"

        # 504 upstream ReadTimeout
        def _raise_timeout(req: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timed out", request=req)

        async with _make_async_client(_raise_timeout) as c_504:
            assert (await c_504.post("/api/chat", json={"message": "hello"})).status_code == 504

        # 503 missing API key
        async with _make_async_client(lambda req: _ok_gemini_response(), gemini_api_key="") as c_nokey:
            assert (await c_nokey.post("/api/chat", json={"message": "hello"})).status_code == 503

    asyncio.run(run())


def test_faq_cache_hit_and_multiturn_bypass() -> None:
    async def run() -> None:
        calls = {"count": 0}

        def _handler(req: httpx.Request) -> httpx.Response:
            calls["count"] += 1
            return _ok_gemini_response(f"Reply #{calls['count']}")

        async with _make_async_client(_handler) as client:
            first = await client.post("/api/chat", json={"message": "Summarize CV"})
            assert first.status_code == 200
            assert first.json()["cached"] is False
            assert calls["count"] == 1

            # Single-turn cache hit (normalized spacing/casing)
            second = await client.post("/api/chat", json={"message": "  summarize   cv  "})
            assert second.status_code == 200
            assert second.json()["cached"] is True
            assert second.json()["reply"] == "Reply #1"
            assert calls["count"] == 1

            # Multi-turn bypasses cache
            third = await client.post(
                "/api/chat",
                json={
                    "message": "Summarize CV",
                    "history": [{"role": "user", "content": "hi"}],
                },
            )
            assert third.status_code == 200
            assert third.json()["cached"] is False
            assert third.json()["reply"] == "Reply #2"
            assert calls["count"] == 2

    asyncio.run(run())


def test_model_fallback_on_404() -> None:
    async def run() -> None:
        seen_urls: list[str] = []

        def _handler(req: httpx.Request) -> httpx.Response:
            seen_urls.append(str(req.url))
            if "gemini-3.8-flash" in str(req.url):
                return httpx.Response(404, json={"error": "not found"})
            return _ok_gemini_response("Fallback reply")

        async with _make_async_client(_handler) as client:
            res = await client.post("/api/chat", json={"message": "hello"})
            assert res.status_code == 200
            body = res.json()
            assert body["reply"] == "Fallback reply"
            assert body["model"] == "gemini-3.5-flash-lite"
            assert len(seen_urls) == 2

    asyncio.run(run())


def test_env_is_gitignored() -> None:
    gitignore = (Path(__file__).resolve().parent.parent / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore
