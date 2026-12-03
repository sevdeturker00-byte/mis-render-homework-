"""Async Google Gemini REST API client with explicit error mapping."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiError(Exception):
    """Base error mapped to clean HTTP responses by the API layer."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.retry_after = retry_after


@dataclass(frozen=True)
class GeminiReply:
    text: str
    model: str


class GeminiClient:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        fallback_models: tuple[str, ...] = (),
        timeout_seconds: float = 25.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._fallback_models = fallback_models
        self._timeout = timeout_seconds
        self._transport = transport

    @staticmethod
    def _build_payload(
        *,
        system_instruction: str,
        message: str,
        history: list[dict[str, str]],
    ) -> dict[str, Any]:
        contents: list[dict[str, Any]] = []
        for turn in history:
            role = "model" if turn["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": turn["content"]}]})
        contents.append({"role": "user", "parts": [{"text": message}]})

        return {
            "system_instruction": {"parts": [{"text": system_instruction}]},
            "contents": contents,
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": 700,
            },
        }

    @staticmethod
    def _extract_text(body: Any) -> str:
        if not isinstance(body, dict):
            raise GeminiError("Malformed response from Gemini upstream.", status_code=502)
        candidates = body.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise GeminiError("No response candidate returned by Gemini.", status_code=502)
        first = candidates[0]
        if not isinstance(first, dict):
            raise GeminiError("Malformed candidate returned by Gemini.", status_code=502)
        content = first.get("content")
        if not isinstance(content, dict):
            raise GeminiError("Missing content in Gemini response.", status_code=502)
        parts = content.get("parts")
        if not isinstance(parts, list):
            raise GeminiError("Missing parts in Gemini response.", status_code=502)
        texts = [
            part["text"]
            for part in parts
            if isinstance(part, dict) and isinstance(part.get("text"), str) and part["text"].strip()
        ]
        if not texts:
            raise GeminiError("Empty response text returned by Gemini.", status_code=502)
        return "\n".join(texts).strip()

    @staticmethod
    def _parse_retry_after(headers: httpx.Headers) -> int:
        raw = headers.get("retry-after", "").strip()
        if raw.isdigit():
            return max(1, int(raw))
        return 15

    async def generate_reply(
        self,
        *,
        system_instruction: str,
        message: str,
        history: list[dict[str, str]],
    ) -> GeminiReply:
        if not self._api_key:
            raise GeminiError(
                "Gemini API key is not configured on the server.",
                status_code=503,
            )

        payload = self._build_payload(
            system_instruction=system_instruction,
            message=message,
            history=history,
        )
        candidate_models = (self._model, *self._fallback_models)

        async with httpx.AsyncClient(
            timeout=self._timeout,
            transport=self._transport,
        ) as client:
            last_error: GeminiError | None = None
            for idx, model_name in enumerate(candidate_models):
                url = f"{GEMINI_API_BASE}/{model_name}:generateContent"
                headers = {
                    "Content-Type": "application/json",
                    "x-goog-api-key": self._api_key,
                }
                try:
                    response = await client.post(url, headers=headers, json=payload)
                except httpx.TimeoutException as exc:
                    raise GeminiError(
                        "Gemini API request timed out. Please try again.",
                        status_code=504,
                    ) from exc
                except httpx.HTTPError as exc:
                    raise GeminiError(
                        "Unable to reach Gemini API upstream.",
                        status_code=502,
                    ) from exc

                if response.status_code in (404, 503) and idx < len(candidate_models) - 1:
                    last_error = GeminiError(
                        f"Configured model '{model_name}' was temporarily unavailable ({response.status_code}).",
                        status_code=502 if response.status_code == 404 else 503,
                    )
                    continue

                if response.status_code == 429:
                    retry_after = self._parse_retry_after(response.headers)
                    raise GeminiError(
                        "Gemini API quota or rate limit reached. Please retry shortly.",
                        status_code=503,
                        retry_after=retry_after,
                    )

                if response.status_code in (401, 403):
                    raise GeminiError(
                        "Gemini API authentication failed on the server.",
                        status_code=503,
                    )

                if response.status_code >= 500:
                    raise GeminiError(
                        "Gemini API upstream returned a server error.",
                        status_code=502,
                    )

                if response.status_code != 200:
                    raise GeminiError(
                        f"Gemini API request failed with status {response.status_code}.",
                        status_code=502,
                    )

                try:
                    data = response.json()
                except ValueError as exc:
                    raise GeminiError(
                        "Gemini API returned malformed JSON.",
                        status_code=502,
                    ) from exc

                text = self._extract_text(data)
                return GeminiReply(text=text, model=model_name)

            raise last_error or GeminiError("Gemini API call failed.", status_code=502)
