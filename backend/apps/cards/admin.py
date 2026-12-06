from django.contrib import admin
from .models import Card, CardPoints, FormatPointListVersion, FormatRules

admin.site.register(FormatPointListVersion)
admin.site.register(FormatRules)


@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    search_fields = ["name", "ygopro_id"]
    list_display = ["name", "card_type", "archetype", "last_updated"]


admin.site.register(CardPoints)
