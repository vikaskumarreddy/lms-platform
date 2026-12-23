import json
import logging
import re
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.budget import check_budget_allowed, estimate_cost_usd, record_usage
from app.services.credentials import get_credential

logger = logging.getLogger(__name__)


class AIProviderResult:
    def __init__(
        self,
        text: str,
        provider: str,
        model: str,
        tokens_in: int = 0,
        tokens_out: int = 0,
        is_fallback: bool = False,
        error: str = "",
    ):
        self.text = text
        self.provider = provider
        self.model = model
        self.tokens_in = tokens_in
        self.tokens_out = tokens_out
        self.is_fallback = is_fallback
        self.error = error


# Live Gemini models ordered by speed/reliability; auto-skips retired 2.0/2.5 names
RETIRED_GEMINI_MODELS = {"gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-2.5-flash", "gemini-1.5-flash", "gemini-1.5-pro"}
GEMINI_FALLBACK_CASCADE = [
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
    "gemini-flash-latest",
    "gemini-3.8-flash",
]


def get_available_providers(db: Optional[Session] = None) -> list[dict[str, Any]]:
    return [
        {
            "id": "gemini",
            "name": "Google Gemini",
            "configured": bool(get_credential(db, "GEMINI_API_KEY")),
            "model": get_credential(db, "GEMINI_MODEL", settings.GEMINI_MODEL),
            "tier_note": "Free tier quota available (verify Google AI pricing before billing)",
        },
        {
            "id": "groq",
            "name": "Groq",
            "configured": bool(get_credential(db, "GROQ_API_KEY")),
            "model": get_credential(db, "GROQ_MODEL", settings.GROQ_MODEL),
            "tier_note": "Free tier rate-limited quota available (verify Groq pricing)",
        },
        {
            "id": "ollama",
            "name": "Ollama (Local Self-Hosted)",
            "configured": bool(get_credential(db, "OLLAMA_BASE_URL")),
            "model": get_credential(db, "OLLAMA_MODEL", settings.OLLAMA_MODEL),
            "tier_note": "₹0 API cost — runs locally on your machine/GPU",
        },
        {
            "id": "openai",
            "name": "OpenAI / Compatible",
            "configured": bool(get_credential(db, "OPENAI_API_KEY")),
            "model": get_credential(db, "OPENAI_MODEL", settings.OPENAI_MODEL),
            "tier_note": "Paid per token — guarded by ₹1,000/month hard cap",
        },
        {
            "id": "template",
            "name": "Offline Structured Composer",
            "configured": True,
            "model": "axisora-template-v1",
            "tier_note": "₹0 local fallback when no LLM API key is configured",
        },
    ]


def _extract_json(raw: str) -> Optional[dict[str, Any]]:
    raw = raw.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw)
    if fence:
        raw = fence.group(1).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            return None
    return None


def _call_gemini(prompt: str, system_prompt: str, api_key: str, model: str) -> AIProviderResult:
    candidates: list[str] = []
    if model and model not in RETIRED_GEMINI_MODELS:
        candidates.append(model)
    for m in GEMINI_FALLBACK_CASCADE:
        if m not in candidates:
            candidates.append(m)

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.85, "responseMimeType": "application/json"},
    }
    last_exc: Optional[Exception] = None
    with httpx.Client(timeout=35.0) as client:
        for cand in candidates:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{cand}:generateContent"
            # Retry primary model once on transient 503 before dropping to lighter model
            tries = 2 if cand == candidates[0] else 1
            for attempt in range(tries):
                try:
                    resp = client.post(url, params={"key": api_key}, json=payload)
                    if resp.status_code == 503 and attempt + 1 < tries:
                        import time as _t
                        logger.warning("Gemini model %s returned HTTP 503; retrying once in 2s...", cand)
                        _t.sleep(2.0)
                        continue
                    if resp.status_code in (404, 429, 500, 503):
                        logger.warning("Gemini model %s returned HTTP %s; trying next fallback model", cand, resp.status_code)
                        last_exc = RuntimeError(f"HTTP {resp.status_code} on {cand}: {resp.text[:220]}")
                        break
                    resp.raise_for_status()
                    data = resp.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    usage = data.get("usageMetadata", {})
                    return AIProviderResult(
                        text=text,
                        provider="gemini",
                        model=cand,
                        tokens_in=int(usage.get("promptTokenCount", len(prompt) // 4)),
                        tokens_out=int(usage.get("candidatesTokenCount", len(text) // 4)),
                    )
                except Exception as exc:
                    last_exc = exc
                    logger.warning("Gemini model %s failed: %s", cand, exc)
                    break
    raise last_exc or RuntimeError("All Gemini fallback models failed")


def _call_openai_compat(base_url: str, api_key: str, model: str, provider_name: str, prompt: str, system_prompt: str) -> AIProviderResult:
    url = f"{base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.75,
        "response_format": {"type": "json_object"},
    }
    with httpx.Client(timeout=45.0) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
    text = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    return AIProviderResult(
        text=text,
        provider=provider_name,
        model=model,
        tokens_in=int(usage.get("prompt_tokens", len(prompt) // 4)),
        tokens_out=int(usage.get("completion_tokens", len(text) // 4)),
    )


def _call_ollama(prompt: str, system_prompt: str, base_url: str, model: str) -> AIProviderResult:
    url = f"{base_url.rstrip('/')}/api/chat"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        "format": "json",
        "stream": False,
    }
    with httpx.Client(timeout=90.0) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
    text = data["message"]["content"]
    return AIProviderResult(
        text=text,
        provider="ollama",
        model=model,
        tokens_in=int(data.get("prompt_eval_count", len(prompt) // 4)),
        tokens_out=int(data.get("eval_count", len(text) // 4)),
    )


def generate_structured_json(
    db: Session,
    prompt: str,
    system_prompt: str,
    preferred_provider: str = "auto",
    operation: str = "script_generation",
    script_id: Optional[int] = None,
    user_id: Optional[int] = None,
) -> tuple[Optional[dict[str, Any]], AIProviderResult]:
    """Call configured AI providers in priority order respecting INR budget caps.
    Returns (parsed_json_or_none, result_meta). If no external LLM succeeds, returns (None, template_result).
    """
    choice = (preferred_provider or get_credential(db, "DEFAULT_AI_PROVIDER", "auto", user_id=user_id) or "auto").lower()
    order: list[str]
    if choice != "auto":
        order = [choice]
    else:
        order = ["gemini", "groq", "ollama", "openai"]

    gem_key = get_credential(db, "GEMINI_API_KEY", user_id=user_id)
    gem_model = get_credential(db, "GEMINI_MODEL", settings.GEMINI_MODEL, user_id=user_id)
    groq_key = get_credential(db, "GROQ_API_KEY", user_id=user_id)
    groq_model = get_credential(db, "GROQ_MODEL", settings.GROQ_MODEL, user_id=user_id)
    ollama_url = get_credential(db, "OLLAMA_BASE_URL", user_id=user_id)
    ollama_model = get_credential(db, "OLLAMA_MODEL", settings.OLLAMA_MODEL, user_id=user_id)
    oai_key = get_credential(db, "OPENAI_API_KEY", user_id=user_id)
    oai_url = get_credential(db, "OPENAI_BASE_URL", settings.OPENAI_BASE_URL, user_id=user_id)
    oai_model = get_credential(db, "OPENAI_MODEL", settings.OPENAI_MODEL, user_id=user_id)

    last_error = ""
    for name in order:
        try:
            if name == "gemini" and gem_key:
                est_inr = estimate_cost_usd("gemini", 1200, 1800) * settings.USD_TO_INR_RATE
                check_budget_allowed(db, "gemini", est_inr)
                res = _call_gemini(prompt, system_prompt, api_key=gem_key, model=gem_model)
            elif name == "groq" and groq_key:
                est_inr = estimate_cost_usd("groq", 1200, 1800) * settings.USD_TO_INR_RATE
                check_budget_allowed(db, "groq", est_inr)
                res = _call_openai_compat(
                    "https://api.groq.com/openai/v1",
                    groq_key,
                    groq_model,
                    "groq",
                    prompt,
                    system_prompt,
                )
            elif name == "ollama" and ollama_url:
                res = _call_ollama(prompt, system_prompt, base_url=ollama_url, model=ollama_model)
            elif name == "openai" and oai_key:
                est_inr = estimate_cost_usd("openai", 1200, 1800) * settings.USD_TO_INR_RATE
                check_budget_allowed(db, "openai", est_inr)
                res = _call_openai_compat(
                    oai_url,
                    oai_key,
                    oai_model,
                    "openai",
                    prompt,
                    system_prompt,
                )
            else:
                continue

            record_usage(
                db,
                provider=res.provider,
                service_type="llm",
                operation=operation,
                model=res.model,
                tokens_in=res.tokens_in,
                tokens_out=res.tokens_out,
                script_id=script_id,
            )
            parsed = _extract_json(res.text)
            if parsed:
                return parsed, res
            last_error = f"Provider {name} returned non-JSON output"
            logger.warning("Provider %s returned non-JSON output; falling through", name)
        except Exception as exc:
            last_error = f"{name}: {str(exc)[:300]}"
            logger.warning("AI provider '%s' failed: %s", name, exc)
            continue

    fallback = AIProviderResult(
        text="",
        provider="template",
        model="axisora-template-v1",
        is_fallback=True,
        error=last_error or "No external LLM API key configured",
    )
    record_usage(
        db,
        provider="template",
        service_type="llm",
        operation=f"{operation}_offline_fallback",
        model="axisora-template-v1",
        script_id=script_id,
        meta={"note": fallback.error},
    )
    return None, fallback
