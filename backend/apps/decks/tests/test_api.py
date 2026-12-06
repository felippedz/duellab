import io
import tempfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.cards.models import CardPoints, FormatPointListVersion, FormatRules
from apps.cards.services import points as pts
from apps.cards.services.matcher import CardIndex
from apps.cards.tests.helpers import make_card
from apps.decks.services import ocr


class BaseCase(TestCase):
    def setUp(self):
        self.c = APIClient()
        self.ash = make_card(14558127, "Ash Blossom & Joyous Spring", level=3, archetype="")
        self.maxx = make_card(23434538, 'Maxx "C"', level=2)
        self.pot = make_card(55144522, "Pot of Greed", type_="Normal Spell Card", frame="spell", level=None)
        self.fill = [make_card(900000 + i, f"Filler Monster {i}") for i in range(40)]
        self.acc = make_card(86066372, "Accesscode Talker", type_="Link Monster", frame="link", level=None)
        self.plist = FormatPointListVersion.objects.create(format="genesys", version="t1", source_kind="manual_file", is_active=True)
        CardPoints.objects.create(point_list=self.plist, card=self.ash, points=10)
        CardPoints.objects.create(point_list=self.plist, card=self.acc, points=0)
        CardPoints.objects.create(point_list=self.plist, card=self.pot, points=100)

    def entries(self, n_fill=37):
        e = [{"card_id": self.ash.ygopro_id, "section": "main", "quantity": 3}]
        e += [{"card_id": f.ygopro_id, "section": "main", "quantity": 1} for f in self.fill[:n_fill]]
        e += [{"card_id": self.acc.ygopro_id, "section": "extra", "quantity": 1}]
        return e


class MatcherTests(BaseCase):
    def test_exact_fuzzy_unknown(self):
        idx = CardIndex()
        self.assertEqual(idx.match("ash blossom and joyous spring").status, "exact")
        self.assertEqual(idx.match(card_id=14558127).status, "exact")
        r = idx.match("Ash Blosom & Joyus Spring")
        self.assertEqual((r.status, r.card_pk), ("fuzzy", self.ash.pk))
        self.assertEqual(idx.match("Totally Made Up Card Zzz").status, "unknown")


class ImportAndDeckApiTests(BaseCase):
    def test_tesseract_auto_detection_finds_standard_windows_install(self):
        with tempfile.TemporaryDirectory() as install_root:
            executable = Path(install_root) / "Tesseract-OCR" / "tesseract.exe"
            executable.parent.mkdir()
            executable.touch()
            runner = SimpleNamespace(pytesseract=SimpleNamespace(tesseract_cmd=""))
            with (
                mock.patch.object(ocr.settings, "TESSERACT_CMD", ""),
                mock.patch.object(ocr.shutil, "which", return_value=None),
                mock.patch.dict(ocr.os.environ, {"ProgramFiles": install_root}, clear=True),
            ):
                ocr._configure_tesseract(runner)
            self.assertEqual(runner.pytesseract.tesseract_cmd, str(executable))

    @override_settings(STRATEGY_AI_API_KEY="", STRATEGY_AI_MODEL="")
    def test_strategy_local_report_is_saved_without_replacing_structure_analysis(self):
        created = self.c.post("/api/decks/", {"name": "Strategy", "entries": self.entries()}, format="json").json()
        response = self.c.post(
            f"/api/decks/{created['id']}/strategy/",
            {"playstyle": "balanced", "priority": "consistency"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        report = response.json()
        self.assertEqual(report["mode"], "local")
        self.assertEqual(report["baseline"]["known_copies"], 41)
        self.assertEqual(report["recommendations"], [])
        self.assertTrue(report["findings"])

        saved = self.c.get(f"/api/decks/{created['id']}/strategy/").json()
        self.assertEqual(saved, report)
        detail = self.c.get(f"/api/decks/{created['id']}/").json()
        self.assertIn("validation", detail["analysis"])

    def test_strategy_ai_suggestions_are_limited_to_catalog_candidates(self):
        self.ash.archetype = "Example"
        self.ash.save(update_fields=["archetype"])
        candidate = make_card(
            987654321,
            "Example Searcher",
            archetype="Example",
            description="Add one Example card from your Deck to your hand.",
        )
        created = self.c.post("/api/decks/", {"name": "AI strategy", "entries": self.entries()}, format="json").json()
        generated = {
            "overview": "La lista tiene una base reconocible.",
            "strengths": [{"title": "Presencia del arquetipo", "detail": "Hay cartas del arquetipo.", "evidence_card_ids": [self.ash.ygopro_id]}],
            "risks": [],
            "role_assessments": [],
            "recommendations": [{
                "category": "consistency",
                "card_id": candidate.ygopro_id,
                "role": "Búsqueda",
                "reason": "Busca cartas del arquetipo.",
                "synergy": "Comparte arquetipo con cartas del deck.",
                "disadvantages": "Puede ser situacional.",
                "expected_benefit": "Acceso potencial a recursos.",
                "quantity": 1,
                "remove_card_id": self.fill[0].ygopro_id,
                "remove_quantity": 1,
                "evidence_card_ids": [self.ash.ygopro_id],
            }],
        }
        with override_settings(
            STRATEGY_AI_API_KEY="test-key",
            STRATEGY_AI_MODEL="test-model",
            STRATEGY_AI_BASE_URL="https://provider.example/v1",
            STRATEGY_AI_TIMEOUT_SECONDS=5,
        ), mock.patch("apps.decks.services.strategic.complete_json", return_value=generated):
            response = self.c.post(
                f"/api/decks/{created['id']}/strategy/",
                {"use_ai": True, "playstyle": "combo", "priority": "consistency"},
                format="json",
            )
        self.assertEqual(response.status_code, 201, response.content)
        recommendation = response.json()["recommendations"][0]
        self.assertEqual(response.json()["mode"], "ai")
        self.assertEqual(recommendation["card"]["ygopro_id"], candidate.ygopro_id)
        self.assertEqual(recommendation["replace_card"]["ygopro_id"], self.fill[0].ygopro_id)
        self.assertIn("Hipótesis", recommendation["validation"])

    @override_settings(STRATEGY_AI_API_KEY="", STRATEGY_AI_MODEL="")
    def test_strategy_ai_request_fails_explicitly_when_provider_is_not_configured(self):
        created = self.c.post("/api/decks/", {"name": "No provider", "entries": self.entries()}, format="json").json()
        response = self.c.post(
            f"/api/decks/{created['id']}/strategy/",
            {"use_ai": True},
            format="json",
        )
        self.assertEqual(response.status_code, 503)
        self.assertIn("proveedor", response.json()["detail"])

    def test_text_import_review_never_silent(self):
        r = self.c.post("/api/imports/text/", {"text": "3 Ash Blosom & Joyous Spring\n2 Not A Real Card\n1 Accesscode Talker"}, format="json").json()
        st = {e["raw_name"]: e for e in r["entries"]}
        self.assertEqual(st["Ash Blosom & Joyous Spring"]["status"], "fuzzy")
        self.assertTrue(st["Ash Blosom & Joyous Spring"]["needs_review"])
        self.assertEqual(st["Not A Real Card"]["status"], "unknown")
        self.assertEqual(st["Accesscode Talker"]["suggested_section"], "extra")
        self.assertEqual(r["summary"]["unknown"], 1)

    def test_text_import_reads_trailing_quantities(self):
        response = self.c.post(
            "/api/imports/text/",
            {"text": "Ash Blossom & Joyous Spring 2\nPot of Greed 1"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        entries = {entry["card"]["name"]: entry for entry in response.json()["entries"]}
        self.assertEqual(entries["Ash Blossom & Joyous Spring"]["quantity"], 2)
        self.assertEqual(entries["Pot of Greed"]["quantity"], 1)

    def test_create_deck_analysis_and_versions(self):
        r = self.c.post("/api/decks/", {"name": "T", "point_budget": 100, "entries": self.entries()}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        d = r.json()
        v = d["analysis"]["validation"]
        self.assertEqual(v["sizes"], {"main": 40, "extra": 1, "side": 0})
        self.assertEqual(v["points"]["main_extra"], 30)       # 3 x Ash(10) + link 0; fillers unverified
        self.assertFalse(v["points"]["complete"])             # fillers have no row -> NOT assumed zero
        self.assertEqual(v["status"], "indeterminate")
        self.assertIn("POINTS_UNVERIFIED", [i["code"] for i in v["issues"]])
        self.assertAlmostEqual(d["analysis"]["stats"]["category_ratios"]["monster"], 1.0)

        # edit -> new version, original intact
        e2 = self.entries() + [{"card_id": self.pot.ygopro_id, "section": "main", "quantity": 1}]
        r2 = self.c.put(f"/api/decks/{d['id']}/", {"entries": e2, "label": "add pot"}, format="json").json()
        self.assertEqual(r2["version"]["number"], 2)
        v1 = self.c.get(f"/api/decks/{d['id']}/?version=1").json()
        self.assertEqual(v1["analysis"]["validation"]["sizes"]["main"], 40)
        diff = self.c.get(f"/api/decks/{d['id']}/diff/?from=1&to=2").json()
        self.assertEqual(diff["added"][0]["name"], "Pot of Greed")
        restored = self.c.post(f"/api/decks/{d['id']}/versions/1/restore/").json()
        self.assertEqual(restored["version"]["number"], 3)
        self.assertEqual(restored["analysis"]["validation"]["sizes"]["main"], 40)

    def test_delete_deck(self):
        created = self.c.post("/api/decks/", {"name": "Delete me", "entries": self.entries()}, format="json").json()
        response = self.c.delete(f"/api/decks/{created['id']}/")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.c.get(f"/api/decks/{created['id']}/").status_code, 404)

    def test_failed_update_does_not_change_deck_metadata(self):
        created = self.c.post("/api/decks/", {
            "name": "Original", "point_budget": 40, "entries": self.entries(),
        }, format="json").json()
        response = self.c.put(f"/api/decks/{created['id']}/", {
            "name": "Changed", "point_budget": 10,
            "entries": [{"card_id": 999999, "section": "main", "quantity": 1}],
        }, format="json")
        self.assertEqual(response.status_code, 400)
        from apps.decks.models import Deck
        deck = Deck.objects.get(pk=created["id"])
        self.assertEqual((deck.name, deck.point_budget), ("Original", 40))
        self.assertEqual(deck.versions.count(), 1)

    def test_invalid_version_query_returns_400(self):
        created = self.c.post("/api/decks/", {"name": "Version test", "entries": self.entries()}, format="json").json()
        response = self.c.get(f"/api/decks/{created['id']}/?version=not-a-number")
        self.assertEqual(response.status_code, 400)

    def test_deck_analysis_refreshes_after_active_point_list_changes(self):
        created = self.c.post("/api/decks/", {"name": "Point list test", "entries": self.entries()}, format="json").json()
        new_list = FormatPointListVersion.objects.create(
            format="genesys", version="new-points", source_kind="manual_file",
        )
        CardPoints.objects.create(point_list=new_list, card=self.ash, points=2)
        new_list.activate()
        response = self.c.get(f"/api/decks/{created['id']}/")
        point_list = response.json()["analysis"]["validation"]["points"]["point_list"]
        self.assertEqual(point_list["version"], "new-points")

    def test_api_root_explains_frontend_location(self):
        response = self.c.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("127.0.0.1:5173", response.json()["frontend"])

    def test_health_reports_ai_provider_setup_without_exposing_key(self):
        with override_settings(STRATEGY_AI_API_KEY="", STRATEGY_AI_MODEL=""):
            unconfigured = self.c.get("/api/health/").json()
        self.assertFalse(unconfigured["strategic_ai_configured"])
        with override_settings(STRATEGY_AI_API_KEY="private-test-key", STRATEGY_AI_MODEL="test-model"):
            configured = self.c.get("/api/health/").json()
        self.assertTrue(configured["strategic_ai_configured"])
        self.assertNotIn("private-test-key", str(configured))

    def test_validation_errors_and_unknown_cards(self):
        e = [{"card_id": self.ash.ygopro_id, "section": "main", "quantity": 3},
             {"card_id": self.ash.ygopro_id, "section": "side", "quantity": 1},
             {"card_id": self.acc.ygopro_id, "section": "main", "quantity": 1},
             {"raw_name": "Mystery Card", "section": "main", "quantity": 1}]
        d = self.c.post("/api/decks/", {"name": "Bad", "entries": e}, format="json").json()
        codes = [i["code"] for i in d["analysis"]["validation"]["issues"]]
        for c in ("MAIN_TOO_SMALL", "TOO_MANY_COPIES", "EXTRA_CARD_IN_MAIN", "UNKNOWN_CARD"):
            self.assertIn(c, codes)
        self.assertEqual(d["analysis"]["validation"]["status"], "illegal")

    def test_side_deck_limit_is_10(self):
        entries = [
            {"raw_name": f"Unknown Side Card {i}", "section": "side", "quantity": 1}
            for i in range(11)
        ]
        response = self.c.post("/api/decks/", {"name": "Side limit", "entries": entries}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        issues = response.json()["analysis"]["validation"]["issues"]
        side_issue = next(issue for issue in issues if issue["code"] == "SIDE_TOO_LARGE")
        self.assertIn("maximum 10", side_issue["message"])

    def test_over_budget_and_no_point_list(self):
        d = self.c.post("/api/decks/", {"name": "B", "point_budget": 20, "entries": self.entries()}, format="json").json()
        self.assertIn("OVER_BUDGET", [i["code"] for i in d["analysis"]["validation"]["issues"]])
        FormatPointListVersion.objects.update(is_active=False)
        a = self.c.post(f"/api/decks/{d['id']}/analysis/", {}, format="json").json()
        self.assertIn("NO_POINT_LIST", [i["code"] for i in a["validation"]["issues"]])

    def test_probabilities_endpoint(self):
        d = self.c.post("/api/decks/", {"name": "P", "entries": self.entries()}, format="json").json()
        body = {"hand_size": 5, "tags": {"starter": [self.ash.ygopro_id]},
                "requirements": [{"name": "≥1 starter", "min": {"starter": 1}}], "compare_deck_sizes": [40, 60]}
        r = self.c.post(f"/api/decks/{d['id']}/probabilities/", body, format="json").json()
        self.assertAlmostEqual(r["requirements"][0]["probability"], 0.33755, places=4)
        self.assertLess(r["compare_deck_sizes"]["60"][0]["probability"], r["requirements"][0]["probability"])
        bad = self.c.post(f"/api/decks/{d['id']}/probabilities/", {**body, "tags": {"s": [self.acc.ygopro_id]}}, format="json")
        self.assertEqual(bad.status_code, 400)

    def test_export_duplicate_and_ydk(self):
        d = self.c.post("/api/decks/", {"name": "E", "entries": self.entries()}, format="json").json()
        txt = self.c.get(f"/api/decks/{d['id']}/export/").content.decode()
        self.assertIn("3x Ash Blossom & Joyous Spring", txt)
        ydk = self.c.get(f"/api/decks/{d['id']}/export/?format=ydk").content.decode()
        self.assertEqual(ydk.count("14558127"), 3)
        dup = self.c.post(f"/api/decks/{d['id']}/duplicate/").json()
        self.assertEqual(dup["name"], "E (copy)")

    def test_screenshot_without_tesseract_is_graceful(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        with mock.patch.object(ocr, "ocr_lines", side_effect=ocr.OCRUnavailable("no tesseract")):
            r = self.c.post("/api/imports/screenshot/", {"image": SimpleUploadedFile("a.png", b"x")}, format="multipart")
        self.assertEqual(r.status_code, 503)

    def test_screenshot_ocr_always_needs_review(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        fake = [ocr.OCRLine("Ash Blossom & Joyous Spring", 96.0), ocr.OCRLine("Maxx C", 71.0)]
        with mock.patch.object(ocr, "ocr_lines", return_value=fake):
            r = self.c.post("/api/imports/screenshot/", {"image": SimpleUploadedFile("a.png", b"x")}, format="multipart").json()
        self.assertTrue(all(e["needs_review"] for e in r["entries"]))
        self.assertEqual(r["entries"][0]["ocr_confidence"], 96.0)

    def test_screenshot_with_no_catalog_matches_returns_extraction_failure(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        fake = [ocr.OCRLine("Deck Principal: 43 cartas", 95.0), ocr.OCRLine("BBA:", 40.0)]
        with mock.patch.object(ocr, "ocr_lines", return_value=fake):
            response = self.c.post(
                "/api/imports/screenshot/",
                {"image": SimpleUploadedFile("deck.png", b"x")},
                format="multipart",
            )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["code"], "unrecognised_cards")

    def test_neuron_disabled_without_allowlist(self):
        r = self.c.post("/api/imports/neuron/", {"url": "https://example.com/deck/1"}, format="json")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["code"], "disabled")

    def test_neuron_rejects_urls_with_credentials(self):
        from apps.decks.services.neuron import NeuronImportError, validate_url
        with self.settings(NEURON_ALLOWED_HOSTS=["example.com"]):
            with self.assertRaises(NeuronImportError) as raised:
                validate_url("https://user:secret@example.com/deck/1")
        self.assertEqual(raised.exception.code, "invalid_url")


class PointsImportTests(BaseCase):
    def test_parse_formats(self):
        md = "| Card Name | Points |\n|---|---|\n| \"A Case for K9\" | 20 |\n| Abyss Dweller | 100 |"
        self.assertEqual(pts.parse_points_text(md), [('"A Case for K9"', 20), ("Abyss Dweller", 100)])
        self.assertEqual(pts.parse_points_text("name,points\nPot of Greed,100"), [("Pot of Greed", 100)])
        self.assertEqual(pts.parse_points_text("Zoodiac Ratpier\\t50"), [("Zoodiac Ratpier", 50)])
        self.assertEqual(pts.parse_points_text('{"Pot of Greed": 5}'), [("Pot of Greed", 5)])
        self.assertEqual(pts.parse_points_text('[{"name":"Card with zero points","points":0}]'),
                         [("Card with zero points", 0)])

    def test_json_point_values_must_be_nonnegative_integers(self):
        for raw in ('{"Card": -1}', '{"Card": 1.5}', '{"Card": true}',
                    '[{"name":"Card","points":1.5}]', '["Card"]'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                pts.parse_points_text(raw)

    def test_import_reports_unmatched_never_guesses(self):
        rep = pts.import_points([("Pot of Greed", 7), ("Pot of Gread", 9)], version="v9", source="t", activate=True)
        self.assertEqual(rep.matched, 1)
        self.assertEqual(rep.unmatched[0]["name"], "Pot of Gread")
        self.assertEqual(CardPoints.objects.get(point_list_id=rep.point_list_id).points, 7)
        self.assertEqual(FormatPointListVersion.objects.filter(is_active=True).count(), 1)

    def test_unlisted_zero_only_when_declared(self):
        pl = FormatPointListVersion.objects.create(format="genesys", version="full", source_kind="official_konami",
                                                   unlisted_cards_cost_zero=True)
        self.assertEqual(pts.resolve_points(self.maxx, {}, pl), (0, "unlisted_zero"))
        self.assertEqual(pts.resolve_points(self.maxx, {}, self.plist), (None, "unverified"))

    def test_rules_flagged_unverified(self):
        self.assertFalse(FormatRules.for_format("genesys").verified)


class SyncTests(TestCase):
    RAW = [
        {"id": 1, "name": "Alpha", "type": "Effect Monster", "frameType": "effect", "desc": "x", "atk": 1000, "def": 0,
         "level": 4, "race": "Warrior", "attribute": "DARK", "genesys_points": 5,
         "card_images": [{"id": 1, "image_url": "u", "image_url_small": "s"}, {"id": 2, "image_url": "u2", "image_url_small": "s2"}]},
        {"id": 3, "name": "Beta", "type": "Spell Card", "frameType": "spell", "desc": "y", "race": "Normal",
         "attribute": None, "genesys_points": 0,
         "card_images": [{"id": 3, "image_url": "u", "image_url_small": "s"}]},
    ]

    def test_sync_with_points_and_alt_ids(self):
        with mock.patch("apps.cards.services.ygoprodeck.fetch_cardinfo", return_value=(self.RAW, {"from_cache": False})):
            call_command("sync_cards", genesys_version="2026-08", activate=True)
        from apps.cards.models import Card
        self.assertEqual(Card.objects.get(ygopro_id=1).alt_ids, [2])
        self.assertEqual(Card.objects.get(ygopro_id=3).attribute, "")
        pl = FormatPointListVersion.objects.get(version="2026-08")
        self.assertTrue(pl.is_active)
        self.assertFalse(pl.unlisted_cards_cost_zero)
        self.assertEqual(sorted(pl.points.values_list("points", flat=True)), [0, 5])
        self.assertEqual(CardIndex().match(card_id=2).status, "exact")   # alt-art id resolves

    def test_empty_points_refused(self):
        from apps.cards.services.ygoprodeck import YGOProError, store_points_from_api, upsert_cards
        raw = [{k: v for k, v in self.RAW[0].items() if k != "genesys_points"}]
        upsert_cards(raw)
        with self.assertRaises(YGOProError):
            store_points_from_api(raw, "x")

    def test_misc_info_points_used_when_top_level_value_is_null(self):
        from apps.cards.services.ygoprodeck import store_points_from_api, upsert_cards
        raw = [{**self.RAW[0], "genesys_points": None, "misc_info": [{"genesys_points": 7}]}]
        upsert_cards(raw)
        point_list, count = store_points_from_api(raw, "misc-fallback")
        self.assertEqual(count, 1)
        self.assertEqual(point_list.points.get(card__ygopro_id=1).points, 7)

    def test_sync_without_api_points_still_imports_cards(self):
        from apps.cards.services.ygoprodeck import sync_cards
        raw = [{k: v for k, v in self.RAW[0].items() if k != "genesys_points"}]
        with mock.patch("apps.cards.services.ygoprodeck.fetch_cardinfo", return_value=(raw, {"from_cache": False})):
            result = sync_cards(genesys_version="2026-08", activate=True)
        from apps.cards.models import Card
        self.assertEqual(result["cards"]["total"], 1)
        self.assertEqual(result["point_list"]["status"], "skipped")
        self.assertIn("no genesys_points values", result["point_list"]["warning"])
        self.assertTrue(Card.objects.filter(ygopro_id=1).exists())
        self.assertFalse(FormatPointListVersion.objects.exists())


class OCRGroupTests(TestCase):
    def test_group_words(self):
        data = {"text": ["Ash", "Blossom", "", "Maxx"], "conf": ["90", "80", "-1", "60"],
                "block_num": [1, 1, 1, 1], "par_num": [1, 1, 1, 1], "line_num": [1, 1, 1, 2]}
        lines = ocr.group_words(data)
        self.assertEqual([(l.text, l.confidence) for l in lines], [("Ash Blossom", 85.0), ("Maxx", 60.0)])
