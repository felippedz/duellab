from rest_framework import serializers

SECTION_CHOICES = ["main", "extra", "side"]


class EntrySerializer(serializers.Serializer):
    card_id = serializers.IntegerField(required=False, allow_null=True)
    raw_name = serializers.CharField(required=False, allow_blank=True, default="")
    section = serializers.ChoiceField(SECTION_CHOICES)
    quantity = serializers.IntegerField(min_value=1, max_value=99)

    def validate(self, data):
        if data.get("card_id") is None and not data.get("raw_name", "").strip():
            raise serializers.ValidationError("Each entry needs card_id or raw_name")
        return data


class DeckWriteSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200, required=False)
    format = serializers.CharField(max_length=32, default="genesys", required=False)
    description = serializers.CharField(required=False, allow_blank=True)
    point_budget = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    entries = EntrySerializer(many=True)
    label = serializers.CharField(required=False, allow_blank=True, default="")
    note = serializers.CharField(required=False, allow_blank=True, default="")
    origin = serializers.ChoiceField(["manual", "text", "ocr", "neuron", "optimizer"], default="manual")


class TextImportSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=50_000)


class UrlImportSerializer(serializers.Serializer):
    url = serializers.URLField()


class ProbabilitySerializer(serializers.Serializer):
    hand_size = serializers.IntegerField(min_value=1, max_value=12, default=5)
    tags = serializers.DictField(child=serializers.ListField(child=serializers.IntegerField()))
    requirements = serializers.ListField(child=serializers.DictField(), min_length=1)
    compare_deck_sizes = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False)
    version = serializers.IntegerField(required=False)

    def validate_requirements(self, reqs):
        for r in reqs:
            m = r.get("min")
            if not isinstance(m, dict) or not m or not all(isinstance(v, int) and v >= 1 for v in m.values()):
                raise serializers.ValidationError("each requirement needs 'min': {tag: positive int}")
        return reqs


class StrategicAnalysisSerializer(serializers.Serializer):
    use_ai = serializers.BooleanField(default=False)
    playstyle = serializers.ChoiceField(
        choices=["aggressive", "balanced", "control", "combo", "defensive"],
        default="balanced",
    )
    priority = serializers.ChoiceField(
        choices=["consistency", "power", "balanced"],
        default="balanced",
    )


class ComboSimulationSerializer(serializers.Serializer):
    line_index = serializers.IntegerField(min_value=0, max_value=19)
    starting_hand_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), min_length=1, max_length=12
    )
    interrupt_at_step = serializers.IntegerField(min_value=1, max_value=4, required=False, allow_null=True)
