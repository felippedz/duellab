from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Card, FormatPointListVersion
from .serializers import CardSerializer, PointListSerializer
from .services.normalize import normalize_name


class CardViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CardSerializer

    def get_queryset(self):
        qs = Card.objects.all()
        q = self.request.query_params.get("q")
        if q:
            qs = qs.filter(name_normalized__contains=normalize_name(q))
        for param, lookup in (("type", "card_type__icontains"), ("archetype", "archetype__iexact")):
            if self.request.query_params.get(param):
                qs = qs.filter(**{lookup: self.request.query_params[param]})
        return qs


class PointListViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PointListSerializer
    queryset = FormatPointListVersion.objects.all()

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        obj = self.get_object()
        obj.activate()
        return Response(self.get_serializer(obj).data)
