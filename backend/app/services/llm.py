"""One JSON call to a language model, with fallback between providers."""
import logging
import time
from typing import TypeVar

import requests
from pydantic import BaseModel

from app.config import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

CALL_TIMEOUT = 20  # seconds for one request, so a stuck provider leaves time for the next


class LLMUnavailable(Exception):
    """No provider gave a usable answer in time."""


def _providers() -> list[tuple[str, str, str, dict]]:
    """(URL, API key, model, extra request fields), in the order to try them."""
    s = get_settings()
    providers = []
    if s.deepseek_api_key:
        providers.append((
            "https://api.deepseek.com/chat/completions", s.deepseek_api_key,
            s.deepseek_model, {"thinking": {"type": "disabled"}},
        ))
    if s.groq_api_key:
        # Groq limits each model separately, so a second one adds capacity
        for model in dict.fromkeys([s.groq_model, s.groq_fallback_model]):
            effort = {}
            if "gpt-oss" in model:
                effort = {"reasoning_effort": "low"}
            elif "qwen3" in model:
                effort = {"reasoning_effort": "none"}
            providers.append((
                "https://api.groq.com/openai/v1/chat/completions", s.groq_api_key,
                model, effort,
            ))
    return providers


def _retry_after(response: requests.Response) -> float:
    try:
        return float(response.headers["retry-after"])
    except (KeyError, ValueError):
        return 5.0


def ask(system: str, user: str, schema: type[T], budget: float) -> T:
    """
    Return the model's JSON answer as a `schema` object, within `budget` seconds.
    `system` must describe the JSON format. A rate-limited or failing provider
    is skipped; if all are rate-limited, wait for the first one if time allows.
    """
    deadline = time.monotonic() + budget
    providers = _providers()
    while providers:
        waits, limited = [], []
        for provider in providers:
            url, key, model, extra = provider
            left = deadline - time.monotonic()
            if left < 1:
                raise LLMUnavailable("Out of time")
            started = time.monotonic()
            try:
                response = requests.post(
                    url,
                    headers={"Authorization": f"Bearer {key}"},
                    json={
                        "model": model,
                        "temperature": 0,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                        **extra,
                    },
                    timeout=min(left, CALL_TIMEOUT),
                )
                if response.status_code == 429:
                    waits.append(_retry_after(response))
                    limited.append(provider)
                    logger.warning("%s is rate-limited for %ss", model, waits[-1])
                    continue
                response.raise_for_status()
                body = response.json()
                answer = schema.model_validate_json(
                    body["choices"][0]["message"]["content"]
                )
            except (requests.RequestException, ValueError, KeyError, TypeError) as e:
                # Not the exception text: it can contain the user's query
                code = getattr(getattr(e, "response", None), "status_code", None)
                logger.warning("%s failed: %s (HTTP %s)", model, type(e).__name__, code)
                continue
            logger.info(
                "%s answered %s: %s tokens, %.1fs", model, schema.__name__,
                (body.get("usage") or {}).get("total_tokens"), time.monotonic() - started,
            )
            return answer
        if not limited or time.monotonic() + min(waits) + 1 > deadline:
            break
        time.sleep(min(waits))
        providers = limited
    raise LLMUnavailable("No provider answered")
