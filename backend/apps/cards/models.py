from django.db import models, transaction

EXTRA_DECK_KEYWORDS = ("fusion", "synchro", "xyz", "link")


class Card(models.Model):
    ygopro_id = models.IntegerField(unique=True, help_text="Passcode / YGOPRODeck card id")
    name = models.CharField(max_length=255, db_index=True)
    name_normalized = models.CharField(max_length=255, db_index=True)
    card_type = models.CharField(max_length=64, blank=True)       # e.g. "Effect Monster"
    frame_type = models.CharField(max_length=32, blank=True)      # e.g. "effect", "synchro", "spell"
    race = models.CharField(max_length=64, blank=True)            # monster type or spell/trap subtype
    attribute = models.CharField(max_length=16, blank=True)
    level = models.PositiveSmallIntegerField(null=True, blank=True)  # Level or Rank
    link_rating = models.PositiveSmallIntegerField(null=True, blank=True)
    atk = models.IntegerField(null=True, blank=True)
    def_value = models.IntegerField(null=True, blank=True)
    description = models.TextField(blank=True)
    archetype = models.CharField(max_length=128, blank=True)
    image_url = models.URLField(max_length=300, blank=True)
    image_small_url = models.URLField(max_length=300, blank=True)
    alt_ids = models.JSONField(default=list, blank=True, help_text="Alternate artwork ids")
    source = models.CharField(max_length=64, default="ygoprodeck")
    last_updated = models.DateTimeField()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def category(self):
        t = (self.card_type or "").lower()
        if "spell" in t:
            return "spell"
        if "trap" in t:
            return "trap"
        if "monster" in t:
            return "monster"
        return "other"

    @property
    def is_extra_deck(self):
        if self.category != "monster":
            return False
        ft = (self.frame_type or "").lower()
        t = (self.card_type or "").lower()
        return any(k in ft or k in t for k in EXTRA_DECK_KEYWORDS)


class FormatPointListVersion(models.Model):
    """A versioned point list (e.g. Genesys). Old versions are kept so analyses are reproducible."""

    SOURCE_KINDS = [
        ("official_konami", "Official Konami list"),
        ("ygoprodeck_api", "YGOPRODeck API"),
        ("manual_file", "Manual file import"),
    ]

    format = models.CharField(max_length=32, default="genesys")
    version = models.CharField(max_length=64, help_text="e.g. 2026-08")
    source_kind = models.CharField(max_length=32, choices=SOURCE_KINDS)
    source = models.CharField(max_length=300, blank=True, help_text="URL or description")
    effective_date = models.DateField(null=True, blank=True)
    imported_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=False)
    unlisted_cards_cost_zero = models.BooleanField(
        default=False,
        help_text="True only if this list is known to be complete and unlisted cards really cost 0. "
        "If False, cards missing from the list are reported as UNVERIFIED, never as 0.",
    )
    notes = models.TextField(blank=True)

    class Meta:
        unique_together = [("format", "version")]
        ordering = ["-imported_at"]

    def __str__(self):
        return f"{self.format} {self.version}"

    @transaction.atomic
    def activate(self):
        FormatPointListVersion.objects.filter(format=self.format).update(is_active=False)
        self.is_active = True
        self.save(update_fields=["is_active"])


class CardPoints(models.Model):
    point_list = models.ForeignKey(FormatPointListVersion, on_delete=models.CASCADE, related_name="points")
    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="point_entries")
    points = models.PositiveIntegerField()

    class Meta:
        unique_together = [("point_list", "card")]


class FormatRules(models.Model):
    """Structural format rules, kept independent from card data."""

    format = models.CharField(max_length=32, unique=True)
    main_min = models.PositiveSmallIntegerField(default=40)
    main_max = models.PositiveSmallIntegerField(default=60)
    extra_max = models.PositiveSmallIntegerField(default=15)
    side_max = models.PositiveSmallIntegerField(default=10)
    max_copies = models.PositiveSmallIntegerField(default=3)
    default_point_budget = models.PositiveIntegerField(null=True, blank=True)
    source = models.CharField(max_length=300, default="")
    verified = models.BooleanField(default=False)

    def __str__(self):
        return f"Rules[{self.format}]"

    @classmethod
    def for_format(cls, fmt):
        obj, _ = cls.objects.get_or_create(
            format=fmt,
            defaults={
                "source": "Standard Yu-Gi-Oh! deck-construction defaults. NOT yet checked against the "
                "official Konami Genesys rules: edit this row in the admin once verified.",
                "verified": False,
            },
        )
        return obj
