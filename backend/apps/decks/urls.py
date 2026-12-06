from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import DeckViewSet, NeuronImportView, ScreenshotImportView, TextImportView

router = DefaultRouter()
router.register("decks", DeckViewSet, basename="deck")

urlpatterns = [
    path("imports/text/", TextImportView.as_view()),
    path("imports/screenshot/", ScreenshotImportView.as_view()),
    path("imports/neuron/", NeuronImportView.as_view()),
] + router.urls
