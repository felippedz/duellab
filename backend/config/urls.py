from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path

from apps.decks.services.llm import provider_configured


def api_info(_request):
    return JsonResponse({
        "service": "DuelLab API",
        "status": "ok",
        "frontend": settings.FRONTEND_URL,
        "health": "/api/health/",
    })


def health(_request):
    return JsonResponse({"status": "ok", "strategic_ai_configured": provider_configured(),
        "tactical_research_configured": bool(settings.TACTICAL_BRAVE_SEARCH_API_KEY or settings.TACTICAL_YOUTUBE_API_KEY)})


urlpatterns = [
    path("", api_info),
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/", include("apps.cards.urls")),
    path("api/", include("apps.decks.urls")),
]
