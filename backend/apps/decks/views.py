from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cards.models import FormatPointListVersion, FormatRules
from apps.cards.serializers import card_summary
from apps.cards.services.points import active_point_list, points_map, resolve_points

from .models import Deck
from .serializers import (DeckWriteSerializer, ProbabilitySerializer, StrategicAnalysisSerializer,
                          TextImportSerializer, UrlImportSerializer, ComboSimulationSerializer)
from .services import ocr as ocr_service
from .services import neuron as neuron_service
from .services import probability as prob
from .services.parser import ParsedEntry, parse_decklist, parse_line
from .services.review import build_review
from .services.llm import StrategicProviderError
from .services.strategic import generate_strategy_report
from .services.intelligence import simulate_combo_line
from .services.tactical_research import run_tactical_research
from .services.versioning import (create_version, diff_versions, export_text, latest_analysis, lines_for,
                                  restore_version, run_analysis)


# ---------------------------------------------------------------- imports
class TextImportView(APIView):
    def post(self, request):
        s = TextImportSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        parsed = parse_decklist(s.validated_data["text"])
        if not parsed.entries:
            return Response({"detail": "No cards found in the text."}, status=400)
        review = build_review(parsed.entries, parsed.warnings, explicit_sections=parsed.explicit_sections)
        return Response({"source": "text", **review})


class ScreenshotImportView(APIView):
    def post(self, request):
        f = request.FILES.get("image")
        if not f:
            return Response({"detail": "Upload an image in the 'image' field."}, status=400)
        if f.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
            return Response({"detail": f"Image larger than {settings.MAX_UPLOAD_MB} MB."}, status=413)
        if not f.name.lower().endswith((".png", ".jpg", ".jpeg")):
            return Response({"detail": "Only PNG, JPG and JPEG are accepted."}, status=400)
        try:
            lines = ocr_service.ocr_lines(f.read())
        except ocr_service.OCRUnavailable as exc:
            return Response({"detail": str(exc), "fallback": "Paste the decklist as text instead."}, status=503)
        except ocr_service.OCRError as exc:
            return Response({"detail": str(exc)}, status=400)

        entries, warnings = [], []
        for i, line in enumerate(lines, 1):
            name, qty, fb = parse_line(line.text)
            if sum(c.isalpha() for c in name) < 4:
                warnings.append(f"Ignored low-information OCR line: {line.text!r}")
                continue
            entries.append(ParsedEntry(name, qty, "main", i, fallback_name=fb, ocr_confidence=line.confidence))
        if not entries:
            return Response({"detail": "No text could be read from the image.", "fallback": "Paste the decklist as text."}, status=422)
        warnings.append("Sections could not be detected from the image: every entry is reviewed manually.")
        review = build_review(entries, warnings, explicit_sections=False, force_review=True)
        if review["summary"]["exact"] == 0 and review["summary"]["fuzzy"] == 0:
            return Response({
                "status": "extraction_failed",
                "code": "unrecognised_cards",
                "detail": (
                    "The image did not produce any card names matching the local catalog. "
                    "Upload a close, high-resolution crop of the deck list or paste the card names as text."
                ),
                "fallback": "Paste the decklist as text; sync the local card catalog if it is empty.",
            }, status=422)
        return Response({"source": "ocr", **review})


class NeuronImportView(APIView):
    def post(self, request):
        s = UrlImportSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            text = neuron_service.fetch_public_deck_text(s.validated_data["url"])
        except neuron_service.NeuronImportError as exc:
            return Response({"status": "extraction_failed", "code": exc.code, "detail": str(exc),
                             "fallback": "Upload a screenshot or paste the decklist instead."}, status=422)
        parsed = parse_decklist(text)
        review = build_review(parsed.entries, parsed.warnings, explicit_sections=parsed.explicit_sections, force_review=True)
        if review["summary"]["exact"] < 10:
            return Response({"status": "extraction_failed", "code": "unrecognised_content",
                             "detail": "The page did not contain a recognisable decklist.",
                             "fallback": "Upload a screenshot or paste the decklist instead."}, status=422)
        return Response({"source": "neuron", **review})


# ---------------------------------------------------------------- decks
def _plist_from_request(data):
    pid = data.get("point_list")
    return get_object_or_404(FormatPointListVersion, pk=pid) if pid else None


def deck_payload(deck, version, *, with_analysis=True):
    plist = active_point_list(deck.format)
    pmap = points_map(plist)
    cards = []
    for l in lines_for(version):
        pts, st = resolve_points(l.card, pmap, plist)
        cards.append({"section": l.section, "quantity": l.quantity, "raw_name": l.raw_name,
                      "known": l.card is not None, "card": card_summary(l.card, pts, st) if l.card else None})
    out = {
        "id": deck.id, "name": deck.name, "format": deck.format, "description": deck.description,
        "point_budget": deck.point_budget, "created_at": deck.created_at, "updated_at": deck.updated_at,
        "version": {"number": version.number, "label": version.label, "note": version.note,
                    "origin": version.origin, "created_at": version.created_at},
        "latest_version": deck.latest_version.number,
        "cards": cards,
    }
    if with_analysis:
        out["analysis"] = current_analysis(version)
    return out


def current_analysis(version):
    analysis = latest_analysis(version)
    if analysis is None:
        return run_analysis(version)

    deck = version.deck
    rules = FormatRules.for_format(deck.format)
    current_rules = {
        "format": rules.format, "main_min": rules.main_min, "main_max": rules.main_max,
        "extra_max": rules.extra_max, "side_max": rules.side_max, "max_copies": rules.max_copies,
        "verified": rules.verified, "source": rules.source,
    }
    active_list = active_point_list(deck.format)
    points = analysis.get("validation", {}).get("points", {})
    analyzed_list = points.get("point_list") or {}
    expected_budget = deck.point_budget if deck.point_budget is not None else rules.default_point_budget
    if (
        analyzed_list.get("id") != (active_list.id if active_list else None)
        or points.get("budget") != expected_budget
        or points.get("include_side_in_budget") is not False
        or analysis.get("rules") != current_rules
    ):
        return run_analysis(version)
    return analysis


class DeckViewSet(viewsets.ViewSet):
    def _deck(self, pk):
        return get_object_or_404(Deck, pk=pk)

    def _version(self, deck, request):
        n = request.query_params.get("version")
        if n:
            try:
                number = int(n)
            except ValueError as exc:
                raise ValidationError({"version": "Must be an integer."}) from exc
            return get_object_or_404(deck.versions, number=number)
        version = deck.latest_version
        if version is None:
            raise NotFound("Deck has no versions.")
        return version

    @transaction.atomic

    def list(self, request):
        out = []
        for d in Deck.objects.all():
            v = d.latest_version
            a = current_analysis(v) if v else None
            out.append({"id": d.id, "name": d.name, "format": d.format, "updated_at": d.updated_at,
                        "version": v.number if v else None,
                        "sizes": a["validation"]["sizes"] if a else None,
                        "status": a["validation"]["status"] if a else None,
                        "points": a["validation"]["points"]["main_extra"] if a else None,
                        "points_complete": a["validation"]["points"]["complete"] if a else None})
        return Response(out)

    def create(self, request):
        s = DeckWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        if not d.get("name"):
            return Response({"name": ["This field is required."]}, status=400)
        deck = Deck.objects.create(name=d["name"], format=d.get("format", "genesys"),
                                   description=d.get("description", ""), point_budget=d.get("point_budget"))
        try:
            v = create_version(deck, d["entries"], label=d["label"] or "Initial import", note=d["note"], origin=d["origin"])
        except ValueError as exc:
            deck.delete()
            return Response({"detail": str(exc)}, status=400)
        run_analysis(v)
        return Response(deck_payload(deck, v), status=status.HTTP_201_CREATED)

    def retrieve(self, request, pk=None):
        deck = self._deck(pk)
        return Response(deck_payload(deck, self._version(deck, request)))

    @transaction.atomic
    def update(self, request, pk=None):
        """Never edits in place: saves a NEW version and keeps the old one intact."""
        deck = self._deck(pk)
        s = DeckWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        update_fields = []
        for field in ("name", "description", "point_budget"):
            if field in d:
                setattr(deck, field, d[field])
                update_fields.append(field)
        try:
            v = create_version(deck, d["entries"], label=d["label"], note=d["note"], origin=d["origin"])
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)
        if update_fields:
            deck.save(update_fields=update_fields)
        run_analysis(v)
        return Response(deck_payload(deck, v))

    def destroy(self, request, pk=None):
        self._deck(pk).delete()
        return Response(status=204)

    @action(detail=True, methods=["get"])
    def versions(self, request, pk=None):
        return Response([{"number": v.number, "label": v.label, "note": v.note, "origin": v.origin,
                          "created_at": v.created_at} for v in self._deck(pk).versions.all()])

    @action(detail=True, methods=["post"], url_path=r"versions/(?P<number>\d+)/restore")
    def restore(self, request, pk=None, number=None):
        deck = self._deck(pk)
        get_object_or_404(deck.versions, number=int(number))
        v = restore_version(deck, int(number))
        run_analysis(v)
        return Response(deck_payload(deck, v), status=201)

    @action(detail=True, methods=["get"])
    def diff(self, request, pk=None):
        deck = self._deck(pk)
        try:
            a = get_object_or_404(deck.versions, number=int(request.query_params["from"]))
            b = get_object_or_404(deck.versions, number=int(request.query_params["to"]))
        except (KeyError, ValueError):
            return Response({"detail": "Provide ?from=<n>&to=<n>"}, status=400)
        return Response(diff_versions(a, b))

    @action(detail=True, methods=["post"])
    def duplicate(self, request, pk=None):
        src = self._deck(pk)
        v = self._version(src, request)
        new = Deck.objects.create(name=f"{src.name} (copy)", format=src.format,
                                  description=src.description, point_budget=src.point_budget)
        entries = [{"card_id": l.card.ygopro_id if l.card else None, "raw_name": l.raw_name,
                    "section": l.section, "quantity": l.quantity} for l in lines_for(v)]
        nv = create_version(new, entries, label=f"Duplicated from '{src.name}' v{v.number}", origin="duplicate")
        run_analysis(nv)
        return Response(deck_payload(new, nv), status=201)

    @action(detail=True, methods=["get"])
    def export(self, request, pk=None):
        deck = self._deck(pk)
        fmt = request.query_params.get("format", "txt")
        if fmt not in ("txt", "ydk"):
            return Response({"detail": "format must be txt or ydk"}, status=400)
        try:
            body = export_text(self._version(deck, request), fmt)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=409)
        resp = HttpResponse(body, content_type="text/plain; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="{deck.name}.{fmt}"'
        return resp

    @action(detail=True, methods=["get", "post"])
    def analysis(self, request, pk=None):
        deck = self._deck(pk)
        v = self._version(deck, request)
        if request.method == "GET":
            return Response(latest_analysis(v) or run_analysis(v))
        d = request.data
        return Response(run_analysis(v, point_list=_plist_from_request(d), budget=d.get("budget"),
                                     include_side=bool(d.get("include_side", False))), status=201)

    @action(detail=True, methods=["get", "post"])
    def strategy(self, request, pk=None):
        deck = self._deck(pk)
        version = self._version(deck, request)
        if request.method == "GET":
            report = version.analyses.filter(kind="strategy").first()
            return Response(report.result if report else None)

        serializer = StrategicAnalysisSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            report = generate_strategy_report(version, **serializer.validated_data)
        except StrategicProviderError as exc:
            return Response({"detail": str(exc)}, status=exc.status_code)
        return Response(report, status=201)

    @action(detail=True, methods=["post"], url_path="tactical-research")
    def tactical_research(self, request, pk=None):
        """Search external public sources using the selected immutable deck version."""
        deck = self._deck(pk)
        version = self._version(deck, request)
        sources = request.data.get("sources")
        if sources is not None and (
            not isinstance(sources, list)
            or any(not isinstance(source, str) for source in sources)
        ):
            return Response({"detail": "sources debe ser una lista de fuentes."}, status=400)
        allowed_sources = {"reddit", "forums", "facebook", "youtube", "web"}
        if sources is not None and any(source not in allowed_sources for source in sources):
            return Response({"detail": "Una o más fuentes no están soportadas."}, status=400)
        max_results = request.data.get("max_results", 6)
        if type(max_results) is not int or not 1 <= max_results <= 10:
            return Response({"detail": "max_results debe ser un entero entre 1 y 10."}, status=400)
        result = run_tactical_research(
            lines_for(version),
            format_name=deck.format,
            sources=sources,
            max_results=max_results,
        )
        result["deck"] = {
            "id": deck.id,
            "name": deck.name,
            "version": version.number,
        }
        return Response(result)

    @action(detail=True, methods=["post"], url_path="combo-simulation")
    def combo_simulation(self, request, pk=None):
        deck = self._deck(pk)
        version = self._version(deck, request)
        serializer = ComboSimulationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        lines = lines_for(version)
        if any(not line.card for line in lines if line.section == "main"):
            return Response(
                {"detail": "El Main Deck tiene cartas sin reconocer; corrige la lista antes de simular."},
                status=409,
            )
        data = serializer.validated_data
        result = simulate_combo_line(
            lines,
            line_index=data["line_index"],
            starting_hand_ids=data["starting_hand_ids"],
            interrupt_at_step=data.get("interrupt_at_step"),
        )
        if result["status"] in {"invalid_line", "invalid_hand"}:
            return Response({"detail": result["detail"]}, status=400)
        return Response(result)

    @action(detail=True, methods=["post"])
    def probabilities(self, request, pk=None):
        deck = self._deck(pk)
        s = ProbabilitySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        v = get_object_or_404(deck.versions, number=d["version"]) if "version" in d else deck.latest_version
        main = [l for l in lines_for(v) if l.section == "main"]
        if any(not l.card for l in main):
            return Response({"detail": "Main Deck contains unresolved cards; fix them first so probabilities are exact."}, status=409)
        known = {l.card.ygopro_id for l in main}
        for tag, ids in d["tags"].items():
            bad = [i for i in ids if i not in known]
            if bad:
                return Response({"detail": f"Tag '{tag}' references cards not in the Main Deck: {bad}"}, status=400)
        total = sum(l.quantity for l in main)
        cards = [(l.quantity, frozenset(t for t, ids in d["tags"].items() if l.card.ygopro_id in ids)) for l in main]
        hand = d["hand_size"]
        try:
            def run(n_total, minimums):
                return prob.prob_requirements(n_total, cards, hand, minimums)
            results = [{"name": r.get("name") or " + ".join(f"≥{n} {t}" for t, n in r["min"].items()),
                        "min": r["min"], **prob.as_result(run(total, r["min"]))} for r in d["requirements"]]
            per_tag = {}
            for tag, ids in d["tags"].items():
                k = sum(l.quantity for l in main if l.card.ygopro_id in ids)
                per_tag[tag] = {"copies": k, "distribution": [prob.as_result(p) | {"cards_in_hand": i}
                                                              for i, p in enumerate(prob.distribution(total, k, hand))]}
            compare = {}
            for size in d.get("compare_deck_sizes", []):
                compare[str(size)] = [{"name": r["name"], **prob.as_result(run(size, r["min"]))}
                                      for r in d["requirements"]] if size >= sum(c for c, t in cards if t) else \
                    {"error": f"Deck size {size} is smaller than the number of tagged cards"}
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response({
            "method": "exact hypergeometric (no simulation)",
            "assumptions": ["Hand is drawn uniformly at random from the Main Deck",
                            "Tags are defined by the user; the app does not judge which cards are starters",
                            "compare_deck_sizes keeps the tagged copies fixed and pads with untagged cards"],
            "deck_size": total, "hand_size": hand, "version": v.number,
            "requirements": results, "per_tag": per_tag, "compare_deck_sizes": compare,
        })
