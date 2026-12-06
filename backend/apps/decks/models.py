from django.db import models

from apps.cards.models import Card, FormatPointListVersion

SECTIONS = [("main", "Main Deck"), ("extra", "Extra Deck"), ("side", "Side Deck")]


class Deck(models.Model):
    name = models.CharField(max_length=200)
    format = models.CharField(max_length=32, default="genesys")
    description = models.TextField(blank=True)
    point_budget = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return self.name

    @property
    def latest_version(self):
        return self.versions.order_by("-number").first()


class DeckVersion(models.Model):
    """Immutable snapshot. Editing a deck always creates a new version; the original is never modified."""

    deck = models.ForeignKey(Deck, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    label = models.CharField(max_length=200, blank=True)
    note = models.TextField(blank=True)
    origin = models.CharField(max_length=32, default="manual")  # manual|text|ocr|neuron|restore|duplicate|optimizer
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("deck", "number")]
        ordering = ["-number"]


class DeckCard(models.Model):
    version = models.ForeignKey(DeckVersion, on_delete=models.CASCADE, related_name="cards")
    card = models.ForeignKey(Card, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    raw_name = models.CharField(max_length=255, blank=True, help_text="Name as imported; kept for unknown cards")
    section = models.CharField(max_length=8, choices=SECTIONS)
    quantity = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["section", "id"]


class DeckAnalysis(models.Model):
    """Stored analysis snapshot, tied to the exact point-list version used (reproducible)."""

    version = models.ForeignKey(DeckVersion, on_delete=models.CASCADE, related_name="analyses")
    point_list = models.ForeignKey(FormatPointListVersion, null=True, blank=True, on_delete=models.SET_NULL)
    kind = models.CharField(max_length=32, default="structure")
    result = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
