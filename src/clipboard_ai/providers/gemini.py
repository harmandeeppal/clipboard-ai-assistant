"""Google Gemini REST API adapter with header auth and prompt isolation."""

from __future__ import annotations

import json
import logging
import random
import time
from collections.abc import Callable, Iterator
from typing import Any

import requests

from clipboard_ai.domain.errors import ProviderError, ProviderRateLimitError, ProviderTimeoutError
from clipboard_ai.providers.http_safety import compute_backoff_delay_s, require_safe_base_url
from clipboard_ai.providers.prompting import SYSTEM_INSTRUCTION, build_user_prompt_block

logger = logging.getLogger(__name__)


def build_gemini_payload(
    *,
    text: str,
    command: str,
    temperature: float,
    top_k: int,
    top_p: float,
    max_output_tokens: int,
) -> dict[str, Any]:
    """Construct a Gemini ``generateContent`` payload with separated instructions.

    Args:
        text: Untrusted selected text payload.
        command: Untrusted user command payload.
        temperature: Sampling temperature.
        top_k: Top-K token limit.
        top_p: Nucleus sampling probability.
        max_output_tokens: Maximum generated tokens.

    Returns:
        JSON-serializable request dictionary.
    """
    user_block = build_user_prompt_block(text=text, command=command)
    return {
        "systemInstruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
        "contents": [{"role": "user", "parts": [{"text": user_block}]}],
        "generationConfig": {
            "temperature": temperature,
            "topK": top_k,
            "topP": top_p,
            "maxOutputTokens": max_output_tokens,
        },
    }


def _extract_response_text(payload: object, *, strip: bool = True) -> str:
    if not isinstance(payload, dict):
        raise ProviderError("Gemini API returned a non-object JSON payload.")
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise ProviderError("Gemini API response did not contain any candidates.")
    first = candidates[0]
    content = first.get("content") if isinstance(first, dict) else None
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list) or not parts:
        raise ProviderError("Gemini API response candidate did not contain text parts.")
    text = parts[0].get("text") if isinstance(parts[0], dict) else None
    if not isinstance(text, str):
        raise ProviderError("Gemini API returned empty text output.")
    result = text.strip() if strip else text
    if not result:
        raise ProviderError("Gemini API returned empty text output.")
    return result


def _extract_error_message(response: object) -> str:
    status_code = getattr(response, "status_code", "unknown")
    json_fn = getattr(response, "json", None)
    if not callable(json_fn):
        return f"HTTP {status_code}"
    try:
        body = json_fn()
    except (ValueError, AttributeError):
        return f"HTTP {status_code}"
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and isinstance(error.get("message"), str):
            return f"HTTP {status_code} - {error['message']}"
    return f"HTTP {status_code}"


class GeminiLLMProvider:
    """Google Gemini REST provider satisfying ``LLMProvider``.

    Transmits credentials exclusively in the ``x-goog-api-key`` header,
    isolates untrusted text with ``systemInstruction`` and XML delimiters, and
    performs bounded exponential backoff retries on transient failures.

    Args:
        base_url: Safe base URL (HTTPS or loopback HTTP).
        model: Gemini model identifier (e.g. ``gemini-2.5-flash``).
        api_key: Secret API key (never interpolated into URLs or logs).
        temperature: Sampling temperature.
        top_k: Top-K sampling limit.
        top_p: Top-P sampling threshold.
        max_output_tokens: Maximum output token budget.
        timeout_s: Request timeout in seconds.
        max_retries: Number of retry attempts after an initial transient failure.
        retry_base_delay_s: Base delay in seconds for exponential backoff.
        http_post: Injectable HTTP POST callable matching ``requests.post``.
        sleep: Injectable sleep callable for deterministic retry tests.
        uniform_fn: Injectable uniform random function for jitter.
    """

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str,
        temperature: float = 0.4,
        top_k: int = 40,
        top_p: float = 0.95,
        max_output_tokens: int = 1024,
        timeout_s: float = 30.0,
        max_retries: int = 2,
        retry_base_delay_s: float = 0.5,
        http_post: Callable[..., Any] = requests.post,
        sleep: Callable[[float], None] = time.sleep,
        uniform_fn: Callable[[float, float], float] = random.uniform,
    ) -> None:
        self._base_url = require_safe_base_url(base_url)
        if not model.strip():
            raise ValueError("Gemini model name must be non-empty.")
        if not api_key.strip():
            raise ValueError("Gemini API key must be non-empty.")
        if max_retries < 0:
            raise ValueError("max_retries must be >= 0.")
        self._model = model.strip()
        self._api_key = api_key.strip()
        self._temperature = temperature
        self._top_k = top_k
        self._top_p = top_p
        self._max_output_tokens = max_output_tokens
        self._timeout_s = timeout_s
        self._max_retries = max_retries
        self._retry_base_delay_s = retry_base_delay_s
        self._http_post = http_post
        self._sleep = sleep
        self._uniform_fn = uniform_fn

    def _endpoint_url(self) -> str:
        return f"{self._base_url}/v1beta/models/{self._model}:generateContent"

    def _backoff(self, attempt: int) -> None:
        delay = compute_backoff_delay_s(
            attempt,
            self._retry_base_delay_s,
            uniform_fn=self._uniform_fn,
        )
        if delay > 0.0:
            self._sleep(delay)

    def refine_text(self, *, text: str, command: str) -> str:
        """Send a text refinement request to Gemini and return transformed text.

        Args:
            text: Source text to refine.
            command: Editing instruction.

        Returns:
            Refined text returned by Gemini.

        Raises:
            ValueError: If ``text`` or ``command`` is blank.
            ProviderTimeoutError: When all attempts time out.
            ProviderRateLimitError: When all attempts hit HTTP 429.
            ProviderError: On non-retryable HTTP errors, network failures, or bad JSON.
        """
        if not text.strip():
            raise ValueError("text must be non-empty.")
        if not command.strip():
            raise ValueError("command must be non-empty.")

        payload = build_gemini_payload(
            text=text,
            command=command,
            temperature=self._temperature,
            top_k=self._top_k,
            top_p=self._top_p,
            max_output_tokens=self._max_output_tokens,
        )
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }
        url = self._endpoint_url()

        for attempt in range(self._max_retries + 1):
            has_retry = attempt < self._max_retries
            try:
                response = self._http_post(url, headers=headers, json=payload, timeout=self._timeout_s)
            except requests.Timeout as exc:
                logger.warning("Gemini request timed out on attempt %d/%d.", attempt + 1, self._max_retries + 1)
                if has_retry:
                    self._backoff(attempt)
                    continue
                raise ProviderTimeoutError("Gemini API request timed out.") from exc
            except requests.ConnectionError as exc:
                logger.warning("Gemini connection error on attempt %d/%d.", attempt + 1, self._max_retries + 1)
                if has_retry:
                    self._backoff(attempt)
                    continue
                raise ProviderError("Unable to reach Gemini API.") from exc
            except requests.RequestException as exc:
                raise ProviderError("Gemini HTTP request failed.") from exc

            status = response.status_code
            if status == 200:
                try:
                    data = response.json()
                except ValueError as exc:
                    raise ProviderError("Gemini API returned invalid JSON.") from exc
                return _extract_response_text(data)

            detail = _extract_error_message(response)
            if status == 429:
                logger.warning("Gemini rate limited (%s) on attempt %d/%d.", detail, attempt + 1, self._max_retries + 1)
                if has_retry:
                    self._backoff(attempt)
                    continue
                raise ProviderRateLimitError(f"Gemini API rate limit exceeded ({detail}).")
            if 500 <= status <= 599:
                logger.warning("Gemini server error (%s) on attempt %d/%d.", detail, attempt + 1, self._max_retries + 1)
                if has_retry:
                    self._backoff(attempt)
                    continue
                raise ProviderError(f"Gemini API server error ({detail}).")

            raise ProviderError(f"Gemini API request rejected ({detail}).")

        raise ProviderError("Gemini API failed without a terminal response.")

    def stream_refine_text(self, *, text: str, command: str) -> Iterator[str]:
        """Stream transformed text deltas using Gemini SSE (``alt=sse``).

        Args:
            text: Source text to refine.
            command: Editing instruction.

        Yields:
            Non-empty text delta strings as emitted by the SSE stream.

        Raises:
            ValueError: If ``text`` or ``command`` is blank.
            ProviderError: On HTTP, network, or stream parsing failures.
        """
        if not text.strip():
            raise ValueError("text must be non-empty.")
        if not command.strip():
            raise ValueError("command must be non-empty.")

        payload = build_gemini_payload(
            text=text,
            command=command,
            temperature=self._temperature,
            top_k=self._top_k,
            top_p=self._top_p,
            max_output_tokens=self._max_output_tokens,
        )
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }
        url = f"{self._base_url}/v1beta/models/{self._model}:streamGenerateContent?alt=sse"
        try:
            response = self._http_post(url, headers=headers, json=payload, timeout=self._timeout_s, stream=True)
        except requests.Timeout as exc:
            raise ProviderTimeoutError("Gemini streaming request timed out.") from exc
        except requests.RequestException as exc:
            raise ProviderError("Gemini streaming request failed.") from exc

        try:
            if response.status_code != 200:
                detail = _extract_error_message(response)
                if response.status_code == 429:
                    raise ProviderRateLimitError(f"Gemini API rate limit exceeded ({detail}).")
                raise ProviderError(f"Gemini streaming request rejected ({detail}).")

            for raw_line in response.iter_lines(decode_unicode=True):
                if not raw_line:
                    continue
                line = raw_line.decode("utf-8", errors="replace") if isinstance(raw_line, bytes) else str(raw_line)
                if not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if not data_str or data_str == "[DONE]":
                    continue
                try:
                    event = json.loads(data_str)
                except ValueError as exc:
                    raise ProviderError("Gemini stream emitted malformed JSON.") from exc
                try:
                    delta = _extract_response_text(event, strip=False)
                except ProviderError:
                    continue
                if delta:
                    yield delta
        finally:
            close_fn = getattr(response, "close", None)
            if callable(close_fn):
                close_fn()
