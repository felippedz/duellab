from django.contrib import admin
from .models import Deck, DeckAnalysis, DeckCard, DeckVersion

for m in (Deck, DeckVersion, DeckCard, DeckAnalysis):
    admin.site.register(m)
