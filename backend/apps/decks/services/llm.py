import json

import requests
from django.conf import settings


class StrategicProviderError(Exception):
    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.status_code = status_code


def provider_configured() -> bool:
    return bool(
        settings.STRATEGY_AI_API_KEY
        and settings.STRATEGY_AI_MODEL
        and settings.STRATEGY_AI_BASE_URL
    )


def complete_json(messages: list[dict]) -> dict | None:
    api_key = settings.STRATEGY_AI_API_KEY
    model = settings.STRATEGY_AI_MODEL
    if not api_key and not model:
        return None
    if not api_key or not model:
        raise StrategicProviderError(
            "Configura STRATEGY_AI_API_KEY y STRATEGY_AI_MODEL para activar el análisis con IA.",
            status_code=503,
        )

    base_url = settings.STRATEGY_AI_BASE_URL.rstrip("/")
    if not base_url:
        raise StrategicProviderError("STRATEGY_AI_BASE_URL no puede estar vacío.", status_code=503)
    try:
        response = requests.post(
            f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": model, "messages": messages, "temperature": 0.2, "max_tokens": 2500},
            timeout=settings.STRATEGY_AI_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        raise StrategicProviderError("No se pudo contactar al proveedor de análisis estratégico.") from exc
    if response.status_code >= 400:
        raise StrategicProviderError(f"El proveedor de análisis estratégico respondió HTTP {response.status_code}.")
    try:
        content = response.json()["choices"][0]["message"]["content"]
        result = json.loads(content)
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise StrategicProviderError("El proveedor devolvió una respuesta que no es JSON válido.") from exc
    if not isinstance(result, dict):
        raise StrategicProviderError("El proveedor debe devolver un objeto JSON.")
    return result
