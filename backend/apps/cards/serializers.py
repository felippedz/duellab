from rest_framework import serializers

from .models import Card, FormatPointListVersion


class CardSerializer(serializers.ModelSerializer):
    category = serializers.CharField(read_only=True)
    is_extra_deck = serializers.BooleanField(read_only=True)

    class Meta:
        model = Card
        fields = ["id", "ygopro_id", "name", "card_type", "frame_type", "race", "attribute", "level",
                  "link_rating", "atk", "def_value", "description", "archetype", "image_url",
                  "image_small_url", "category", "is_extra_deck", "source", "last_updated"]


def card_summary(card, points=None, point_status=None):
    if card is None:
        return None
    d = {"id": card.pk, "ygopro_id": card.ygopro_id, "name": card.name, "type": card.card_type,
         "category": card.category, "attribute": card.attribute, "race": card.race, "level": card.level,
         "atk": card.atk, "def": card.def_value, "archetype": card.archetype,
         "image_url": getattr(card, "image_url", ""), "image_small_url": getattr(card, "image_small_url", ""), "is_extra_deck": card.is_extra_deck}
    if point_status is not None:
        d["points"], d["point_status"] = points, point_status
    return d


class PointListSerializer(serializers.ModelSerializer):
    card_count = serializers.IntegerField(source="points.count", read_only=True)

    class Meta:
        model = FormatPointListVersion
        fields = ["id", "format", "version", "source_kind", "source", "effective_date", "imported_at",
                  "is_active", "unlisted_cards_cost_zero", "notes", "card_count"]
