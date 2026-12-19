"""Judge adapter for any OpenAI-compatible Chat Completions endpoint (OpenRouter, Groq, ...).

It only turns a JudgeRequest into raw text or a classified JudgeError. Retries, backoff and
verdict parsing stay in `call_judge`, the same as for every other provider.

The verdict JSON schema is not sent to the provider yet (plan stage G4).
"""

from __future__ import annotations

import httpx

from gatebench.judges.base import JudgeError, JudgeRequest, ModelInfo, RawCompletion

# connect = establishing the TCP/TLS connection; read = max wait between bytes of the response.
DEFAULT_TIMEOUT = httpx.Timeout(connect=10.0, read=60.0, write=10.0, pool=10.0)
_MAX_ERROR_CHARS = 300  # provider error text is untrusted; keep only a short excerpt


def _retry_after(response: httpx.Response) -> float | None:
    """Retry-After in seconds. The HTTP-date form is not supported and is ignored."""
    value = response.headers.get("retry-after")
    try:
        return max(0.0, float(value)) if value is not None else None
    except ValueError:
        return None


def _error_message(response: httpx.Response) -> str:
    try:
        error = response.json().get("error") or {}
        message = str(error.get("message", "")) if isinstance(error, dict) else str(error)
    except (ValueError, AttributeError):
        message = response.text
    return f"HTTP {response.status_code}: {message[:_MAX_ERROR_CHARS]}"


class OpenAICompatibleJudge:
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str,
        provider: str,
        timeout: httpx.Timeout = DEFAULT_TIMEOUT,
        transport: httpx.BaseTransport | None = None,  # tests inject httpx.MockTransport
        send_seed: bool = True,  # some providers reject `seed` (Gemini: HTTP 400, seen 2026-12-19)
    ):
        self._model = model
        self._send_seed = send_seed
        self._provider = provider
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> OpenAICompatibleJudge:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def model_info(self) -> ModelInfo:
        return ModelInfo(provider=self._provider, model_id=self._model, kind="live")

    def complete(self, request: JudgeRequest) -> RawCompletion:
        s = request.settings
        body = {
            "model": self._model,
            "messages": list(request.messages),
            "temperature": s.temperature,
            "max_tokens": s.max_tokens,
            "top_p": s.top_p,
        }
        if self._send_seed:
            body["seed"] = s.seed
        try:
            response = self._client.post("/chat/completions", json=body)
        except httpx.TimeoutException as exc:  # subclass of TransportError: check it first
            raise JudgeError("timeout", type(exc).__name__, retryable=True) from exc
        except httpx.TransportError as exc:
            raise JudgeError("connection", type(exc).__name__, retryable=True) from exc

        status = response.status_code
        if status == 429:
            raise JudgeError(
                "rate_limited",
                _error_message(response),
                retryable=True,
                retry_after_s=_retry_after(response),
            )
        if status == 408:
            raise JudgeError("timeout", _error_message(response), retryable=True)
        if status >= 500:
            raise JudgeError(
                "server_error",
                _error_message(response),
                retryable=True,
                retry_after_s=_retry_after(response),
            )
        if status != 200:
            # 400/401/402/403/404: retrying cannot help and would only use up the daily quota.
            raise JudgeError("client_error", _error_message(response), retryable=False)
        raw = self._parse_ok(response)
        raw.provider_meta["seed_sent"] = self._send_seed  # settings.seed alone would mislead
        return raw

    def _parse_ok(self, response: httpx.Response) -> RawCompletion:
        try:
            data = response.json()
        except ValueError as exc:
            raise JudgeError("bad_response", "body is not JSON", retryable=False) from exc
        if not isinstance(data, dict):
            raise JudgeError("bad_response", "body is not a JSON object", retryable=False)
        # OpenRouter can report a generation failure inside a 200 response.
        if data.get("error"):
            raise JudgeError("server_error", _error_message(response), retryable=True)
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise JudgeError("bad_response", "no choices in response", retryable=False)
        choice = choices[0]
        if choice.get("finish_reason") == "error" or choice.get("error"):
            raise JudgeError("server_error", "finish_reason=error", retryable=True)
        text = (choice.get("message") or {}).get("content")
        if not isinstance(text, str):
            raise JudgeError("bad_response", "message content is not text", retryable=False)

        usage = data.get("usage") or {}
        return RawCompletion(
            text=text,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            inference_ms=None,  # not reported by Chat Completions; never guessed
            provider_meta={
                "response_id": data.get("id"),
                "served_model": data.get("model"),  # may differ from the requested ID
                "finish_reason": choice.get("finish_reason"),
                "upstream_provider": data.get("provider"),
                "total_tokens": usage.get("total_tokens"),  # can include thinking tokens
            },
        )
