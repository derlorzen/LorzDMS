"""Kleiner Chat-Client für Anreicherung und Suchanfragen (OpenAI-kompatibel, Standard: NVIDIA build.nvidia.com).

Getrennt vom Analyse-Provider, damit der Decider für Typ/Ordner bleiben kann. Der API-Key liegt
verschlüsselt als Secret ``search_ai_key``; ohne eigenen Key wird der NVIDIA-OCR-Key genutzt
(build.nvidia.com-Keys gelten für alle dort gehosteten Modelle).
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

from .. import appsettings
from ..ai import providers
from ..crypto import get_secret

DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"


class NotConfigured(providers.ProviderError):
    pass


@dataclass
class SearchAiConfig:
    base_url: str
    model: str
    api_key: str | None
    timeout: float = 60.0


def config() -> SearchAiConfig:
    """Aktive Konfiguration oder ``NotConfigured`` (aus, kein Key, externe KI nicht freigegeben)."""
    s = appsettings.get("search_ai") or {}
    if not s.get("enabled"):
        raise NotConfigured("KI-Suche ist ausgeschaltet")
    key = get_secret("search_ai_key")
    if not key and (appsettings.get("ocr_provider") or {}).get("kind") == "nvidia_nemotron_ocr_v2":
        key = get_secret("ocr_api_key")
    if not key:
        raise NotConfigured("KI-Suche: API-Key fehlt")
    cfg = SearchAiConfig(base_url=(s.get("base_url") or DEFAULT_BASE_URL).rstrip("/"), model=s.get("model") or DEFAULT_MODEL, api_key=key)
    if not providers.check_url(cfg.base_url) and not appsettings.get("allow_external_ai"):
        raise providers.ExternalNotAllowed("Externe KI ist nicht freigegeben (allow_external_ai)")
    return cfg


def available() -> bool:
    try:
        config()
    except providers.ProviderError:
        return False
    return True


def chat_json(system: str, user: str, *, max_tokens: int = 800, cfg: SearchAiConfig | None = None) -> tuple[dict, dict]:
    """Ein Aufruf ohne „Thinking“; Rückgabe ``(json, info)``. Wirft ``ProviderError``."""
    cfg = cfg or config()
    body = {
        "model": cfg.model, "temperature": 0, "max_tokens": max_tokens, "stream": False,
        "chat_template_kwargs": {"enable_thinking": False},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    started = time.monotonic()
    last: Exception | None = None
    for attempt in range(2):
        try:
            with httpx.Client(transport=providers.ghttp._transport, timeout=cfg.timeout, follow_redirects=False) as c:
                resp = c.post(f"{cfg.base_url}/chat/completions", json=body,
                              headers={"Authorization": f"Bearer {cfg.api_key}", "Accept": "application/json"})
        except httpx.RequestError as exc:
            raise providers.ProviderError(f"KI-Suche: Verbindungsfehler ({type(exc).__name__})") from exc
        if resp.status_code == 429 and attempt == 0:
            time.sleep(3)
            continue
        if resp.status_code >= 400:
            raise providers.ProviderError(f"KI-Suche: HTTP {resp.status_code}")
        try:
            data = resp.json()
            content = data["choices"][0]["message"].get("content") or ""
            parsed = providers._extract_json(content)
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            last = exc
            body["messages"].append({"role": "user", "content": "Antworte ausschließlich mit dem JSON-Objekt."})
            continue
        usage = data.get("usage") or {}
        return parsed, {"model": cfg.model, "seconds": round(time.monotonic() - started, 2),
                        "tokens_in": usage.get("prompt_tokens"), "tokens_out": usage.get("completion_tokens")}
    raise providers.ProviderError(f"KI-Suche: ungültige Antwort ({type(last).__name__ if last else 'Rate-Limit'})")
