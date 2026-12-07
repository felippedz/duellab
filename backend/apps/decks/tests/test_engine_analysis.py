from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.decks.services.intelligence import analyze_deck_engines, discover_combo_lines


class DeckEngineAnalysisTests(SimpleTestCase):
    def make_card(self, card_id, name, archetype="", description=""):
        return SimpleNamespace(
            ygopro_id=card_id,
            pk=card_id,
            name=name,
            description=description,
            card_type="Effect Monster",
            category="monster",
            attribute="EARTH",
            race="Machine",
            level=4,
            atk=1000,
            def_value=1000,
            archetype=archetype,
            image_url="",
            image_small_url="",
            is_extra_deck=False,
        )

    def line(self, card, section="main", quantity=1):
        return SimpleNamespace(card=card, section=section, quantity=quantity)

    def test_hybrid_deck_is_identified_without_purity_penalty_or_fake_score(self):
        lines = [
            self.line(self.make_card(1, "VS Razen", "Vanquish Soul"), quantity=3),
            self.line(self.make_card(2, "U.A. Midfielder", "U.A."), quantity=2),
            self.line(self.make_card(3, "Book of Moon"), quantity=1),
        ]

        result = analyze_deck_engines(lines)

        self.assertEqual(result["architecture"], "hybrid")
        self.assertEqual(result["engine_count"], 2)
        self.assertIsNone(result["synergy_index"])
        self.assertEqual(result["synergy_status"], "pending_relationship_validation")
        self.assertEqual(result["generic_support"]["copy_count"], 1)
        self.assertEqual(result["engines"][0]["name"], "Vanquish Soul")
        self.assertEqual(result["engines"][0]["position"], "primary")
        self.assertEqual(result["engines"][1]["position"], "secondary")

    def test_pure_engine_is_not_mistaken_for_a_hybrid(self):
        lines = [
            self.line(self.make_card(10, "Gear Golem", "Ancient Gear"), quantity=3),
            self.line(self.make_card(11, "Gear Wyvern", "Ancient Gear"), quantity=2),
        ]

        result = analyze_deck_engines(lines)

        self.assertEqual(result["architecture"], "single_engine")
        self.assertEqual(result["engine_count"], 1)
        self.assertEqual(result["engines"][0]["copy_count"], 5)

    def test_extra_and_side_cards_do_not_change_main_engine_composition(self):
        lines = [
            self.line(self.make_card(20, "Main VS", "Vanquish Soul")),
            self.line(self.make_card(21, "Extra U.A.", "U.A."), section="extra"),
            self.line(self.make_card(22, "Side Gear", "Ancient Gear"), section="side"),
        ]

        result = analyze_deck_engines(lines)

        self.assertEqual(result["architecture"], "single_engine")
        self.assertEqual([item["name"] for item in result["engines"]], ["Vanquish Soul"])

    def test_cross_engine_combo_path_is_labeled_only_for_explicit_card_reference(self):
        source = self.make_card(
            30, "VS Searcher", "Vanquish Soul",
            "Add 1 U.A. Midfielder from your Deck to your hand.",
        )
        target = self.make_card(
            31, "U.A. Midfielder", "U.A.",
            "Special Summon this card from your hand.",
        )
        lines = [self.line(source), self.line(target)]

        result = discover_combo_lines(lines)

        # One explicit edge is not enough for a multi-step line; it must not be
        # promoted to a combo merely because the two engines coexist.
        self.assertEqual(result["candidate_line_count"], 0)
        self.assertEqual(result["engine_analysis"]["architecture"], "hybrid")
