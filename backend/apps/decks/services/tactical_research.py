"""External tactical research query planning and source adapters.

Search results are leads, not verified game rules or confirmed combos. Every
record keeps its source URL and query so later phases can extract and validate it.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from django.conf import settings

from .intelligence import analyze_strategic_routes


SOURCE_LABELS = {
    "reddit": "Reddit y comunidades",
    "forums": "Foros especializados",
    "facebook": "Facebook público indexado",
    "youtube": "YouTube",
    "web": "Búsqueda web general",
}
SUPPORTED_SOURCES = tuple(SOURCE_LABELS)


def _clean_terms(values, limit=4):
    result = []
    seen = set()
    for value in values:
        term = " ".join(str(value or "").split()).strip()
        key = term.casefold()
        if term and key not in seen:
            seen.add(key)
            result.append(term)
        if len(result) >= limit:
            break
    return result


def build_tactical_query_plan(lines, format_name="genesys"):
    """Build targeted searches from actual Main/Extra cards and detected engines."""
    main = [line for line in lines if line.section in {"main", "extra"} and line.card]
    quantities = Counter()
    archetypes = Counter()
    for line in main:
        quantities[line.card.name] += line.quantity
        if line.section == "main" and line.card.archetype:
            archetypes[line.card.archetype] += line.quantity

    top_cards = _clean_terms(
        [name for name, _ in quantities.most_common(5)], limit=4
    )
    engines = _clean_terms(
        [name for name, _ in archetypes.most_common(4)], limit=3
    )
    route_analysis = analyze_strategic_routes(lines)
    routes = route_analysis.get("routes", [])
    route_titles = _clean_terms([route.get("title", "") for route in routes], limit=3)
    route_cards = []
    for route in routes:
        for card in route.get("cards", []) + route.get("supporting_cards", []):
            if isinstance(card, dict):
                route_cards.append(card.get("name", ""))
    for synergy in route_analysis.get("type_conversion_synergies", []):
        card = synergy.get("card")
        if isinstance(card, dict):
            route_cards.append(card.get("name", ""))
    focus_terms = _clean_terms(engines + route_cards + top_cards, limit=6)
    if not focus_terms:
        return {
            "format": format_name,
            "engines": [],
            "focus_cards": [],
            "strategic_routes": [],
            "queries": [],
            "limitations": ["No hay cartas reconocidas para generar búsquedas tácticas."],
        }

    quoted = " ".join(f'"{term}"' for term in focus_terms[:3])
    engine_phrase = " ".join(f'"{term}"' for term in engines[:2])
    route_phrase = " ".join(f'"{term}"' for term in _clean_terms(route_cards, limit=3))
    base = route_phrase or engine_phrase or quoted
    queries = [
        {"source": "reddit", "query": f'{base} (combo OR tech OR strategy OR ruling OR sinergia OR estrategia) site:reddit.com'},
        {"source": "forums", "query": f'{base} (combo OR engine OR deck profile OR estrategia) Yu-Gi-Oh forum'},
        {"source": "facebook", "query": f'{base} Yu-Gi-Oh tactics OR estrategia OR combo site:facebook.com'},
        {"source": "youtube", "query": f'{base} combo deck profile gameplay estrategia tutorial Yu-Gi-Oh'},
        {"source": "web", "query": f'{quoted} Yu-Gi-Oh {format_name} deck strategy combo estrategia sinergia'},
    ]
    if len(focus_terms) > 3:
        queries.append({
            "source": "web",
            "query": f'"{focus_terms[-1]}" interaction synergy {format_name} Yu-Gi-Oh',
        })
    return {
        "format": format_name,
        "engines": engines,
        "focus_cards": top_cards,
        "strategic_routes": route_titles,
        "queries": queries,
        "limitations": [
            "Las búsquedas son descubrimiento de fuentes, no validación de jugadas.",
            "El formato de una publicación externa puede ser distinto al formato del deck.",
        ],
    }


def provider_status():
    brave = bool(getattr(settings, "TACTICAL_BRAVE_SEARCH_API_KEY", ""))
    youtube = bool(getattr(settings, "TACTICAL_YOUTUBE_API_KEY", ""))
    return {
        "brave_search": {"configured": brave, "supports": ["reddit", "forums", "facebook", "web"]},
        "youtube_data_api": {"configured": youtube, "supports": ["youtube"]},
        "facebook": {
            "configured": brave,
            "mode": "public_indexed_search_only",
            "note": "No permite leer grupos privados ni sustituye permisos de Meta.",
        },
        "reddit": {
            "configured": brave,
            "mode": "public_indexed_search",
            "note": "En esta fase se consultan páginas públicas indexadas; no se usa la API autenticada de Reddit.",
        },
    }


def _normalise_brave(item, source, query):
    profile = item.get("profile") or {}
    return {
        "title": item.get("title") or "Resultado sin título",
        "url": item.get("url", ""),
        "description": item.get("description", ""),
        "source": source,
        "source_label": SOURCE_LABELS[source],
        "author": profile.get("long_name") or profile.get("name") or "",
        "published_at": item.get("page_age") or item.get("age") or None,
        "query": query,
        "format": "unknown",
        "validation_status": "pending",
    }


def _search_brave(source, query, count):
    key = getattr(settings, "TACTICAL_BRAVE_SEARCH_API_KEY", "")
    if not key:
        return [], "not_configured"
    response = requests.get(
        "https://api.search.brave.com/res/v1/web/search",
        params={"q": query, "count": count, "safesearch": "moderate"},
        headers={"Accept": "application/json", "X-Subscription-Token": key},
        timeout=getattr(settings, "TACTICAL_SEARCH_TIMEOUT_SECONDS", 15),
    )
    response.raise_for_status()
    payload = response.json()
    items = (payload.get("web") or {}).get("results") or []
    return [_normalise_brave(item, source, query) for item in items], "ok"


def _search_youtube(query, count):
    key = getattr(settings, "TACTICAL_YOUTUBE_API_KEY", "")
    if not key:
        return [], "not_configured"
    response = requests.get(
        "https://www.googleapis.com/youtube/v3/search",
        params={
            "part": "snippet",
            "type": "video",
            "q": query,
            "maxResults": min(count, 25),
            "order": "relevance",
            "key": key,
        },
        timeout=getattr(settings, "TACTICAL_SEARCH_TIMEOUT_SECONDS", 15),
    )
    response.raise_for_status()
    payload = response.json()
    results = []
    for item in payload.get("items", []):
        snippet = item.get("snippet") or {}
        video_id = (item.get("id") or {}).get("videoId")
        if not video_id:
            continue
        results.append({
            "title": snippet.get("title") or "Video sin título",
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "description": snippet.get("description", ""),
            "source": "youtube",
            "source_label": SOURCE_LABELS["youtube"],
            "author": snippet.get("channelTitle", ""),
            "published_at": snippet.get("publishedAt"),
            "query": query,
            "format": "unknown",
            "validation_status": "pending",
        })
    return results, "ok"


def run_tactical_research(lines, format_name="genesys", sources=None, max_results=6):
    plan = build_tactical_query_plan(lines, format_name)
    requested = [source for source in (SUPPORTED_SOURCES if sources is None else sources) if source in SUPPORTED_SOURCES]
    statuses = provider_status()
    results = []
    provider_errors = []
    source_states = {}

    jobs = []
    if "youtube" in requested:
        query = next((item["query"] for item in plan["queries"] if item["source"] == "youtube"), "")
        if query:
            jobs.append(("youtube", lambda query=query: _search_youtube(query, max_results)))

    for source in requested:
        if source not in {"reddit", "forums", "facebook", "web"}:
            continue
        query_item = next((item for item in plan["queries"] if item["source"] == source), None)
        if query_item:
            jobs.append((source, lambda source=source, query=query_item["query"]: _search_brave(source, query, max_results)))

    if jobs:
        with ThreadPoolExecutor(max_workers=min(5, len(jobs))) as executor:
            future_sources = {
                executor.submit(search): source
                for source, search in jobs
            }
            for future in as_completed(future_sources):
                source = future_sources[future]
                try:
                    found, state = future.result()
                    results.extend(found)
                    source_states[source] = state
                except requests.RequestException:
                    source_states[source] = "error"
                    provider_errors.append(
                        f"La búsqueda de {SOURCE_LABELS[source]} falló; revisa la clave, cuota y conectividad."
                    )
                except (ValueError, KeyError, TypeError, AttributeError):
                    source_states[source] = "invalid_response"
                    provider_errors.append(
                        f"La búsqueda de {SOURCE_LABELS[source]} devolvió una respuesta no reconocida."
                    )

    deduplicated = []
    seen_urls = set()
    for item in results:
        url = item.get("url", "").strip()
        if url and url not in seen_urls:
            seen_urls.add(url)
            deduplicated.append(item)

    for source in requested:
        if source not in source_states:
            if source == "youtube":
                source_states[source] = "not_configured" if not statuses["youtube_data_api"]["configured"] else "no_query"
            else:
                source_states[source] = "not_configured" if not statuses["brave_search"]["configured"] else "no_query"

    return {
        "status": "results_found" if deduplicated else "query_plan_ready",
        "format": format_name,
        "query_plan": plan,
        "providers": statuses,
        "source_status": source_states,
        "results": deduplicated[:max_results * max(1, len(requested))],
        "result_count": len(deduplicated),
        "errors": provider_errors,
        "limitations": [
            "Los resultados externos son afirmaciones o demostraciones de terceros; no se consideran combos confirmados.",
            "YouTube Data API entrega metadatos y enlaces, no transcripciones de videos ajenos.",
            "Facebook se limita a contenido público indexado; no se accede a grupos privados.",
            "Reddit se consulta mediante resultados públicos indexados en esta fase, no mediante scraping ni acceso no autorizado.",
            "El formato y la legalidad de cada resultado quedan pendientes de clasificación y validación local.",
        ],
    }
