from django.utils import timezone

from apps.cards.models import Card
from apps.cards.services.normalize import normalize_name


def make_card(gid, name, type_="Effect Monster", frame="effect", level=4, archetype="", **kw):
    return Card.objects.create(ygopro_id=gid, name=name, name_normalized=normalize_name(name), card_type=type_,
                               frame_type=frame, level=level, archetype=archetype,
                               last_updated=timezone.now(), **kw)
