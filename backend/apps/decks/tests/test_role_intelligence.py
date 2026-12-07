from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.decks.services.intelligence import analyze_deck_roles


class ContextualRoleAnalysisTests(SimpleTestCase):
    def make_card(self, card_id, name, description):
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
            archetype="",
            image_url="",
            image_small_url="",
            is_extra_deck=False,
        )

    def analyze(self, *cards):
        return analyze_deck_roles([
            SimpleNamespace(card=card, section="main", quantity=1)
            for card in cards
        ])

    def test_unconditional_search_is_only_an_autonomous_candidate(self):
        card = self.make_card(
            9931, "Search Adept",
            "Add 1 card from your Deck to your hand.",
        )

        result = self.analyze(card)
        assessment = result["role_assessments"][0]

        self.assertEqual(assessment["roles"], ["starter"])
        self.assertEqual(assessment["activation_profile"], "autonomous_candidate")
        self.assertEqual(result["activation_profile_counts"], {"autonomous_candidate": 1})
        self.assertTrue(assessment["role_evidence"][0]["matches"])

    def test_field_condition_marks_starter_as_conditional_and_dependency(self):
        card = self.make_card(
            9932, "Field Searcher",
            "If you control a monster: Add 1 card from your Deck to your hand.",
        )

        result = self.analyze(card)
        assessment = result["role_assessments"][0]

        self.assertEqual(assessment["roles"], ["starter"])
        self.assertEqual(assessment["activation_profile"], "conditional")
        self.assertIn("requires_control", [item["kind"] for item in assessment["conditions"]])
        self.assertIn("requires_field_presence", [item["kind"] for item in assessment["dependencies"]])

    def test_cost_is_reported_without_being_misrepresented_as_a_condition(self):
        card = self.make_card(
            9933, "Discard Searcher",
            "Discard 1 card; add 1 card from your Deck to your hand.",
        )

        assessment = self.analyze(card)["role_assessments"][0]

        self.assertEqual(assessment["activation_profile"], "conditional")
        self.assertIn("discard", [item["kind"] for item in assessment["possible_costs"]])

    def test_extra_and_side_deck_cards_are_not_counted_as_main_roles(self):
        card = self.make_card(9934, "Searcher", "Add 1 card from your Deck to your hand.")
        lines = [
            SimpleNamespace(card=card, section="extra", quantity=1),
            SimpleNamespace(card=card, section="side", quantity=1),
        ]

        result = analyze_deck_roles(lines)

        self.assertEqual(result["role_assessments"], [])
        self.assertEqual(result["role_counts"], {})
        self.assertEqual(result["classified_cards"], 0)


    def test_summon_trigger_is_not_marked_as_autonomous(self):
        card = self.make_card(
            9935, "Stadium Searcher",
            'If a "U.A." monster is Normal or Special Summoned to your field: Add 1 "U.A." monster from your Deck to your hand.',
        )

        assessment = self.analyze(card)["role_assessments"][0]

        self.assertEqual(assessment["activation_profile"], "conditional")
        self.assertIn("requires_summon_event", [item["kind"] for item in assessment["conditions"]])

    def test_lp_payment_is_detected_as_cost(self):
        card = self.make_card(
            9936, "LP Deal",
            'Pay 1500 LP, then Special Summon 1 "U.A." monster from your Deck.',
        )

        assessment = self.analyze(card)["role_assessments"][0]

        self.assertEqual(assessment["activation_profile"], "conditional")
        self.assertIn("pay_lp", [item["kind"] for item in assessment["possible_costs"]])

    def test_generic_destruction_is_not_automatically_interaction(self):
        card = self.make_card(
            9937, "Own Turn Removal",
            "Destroy 1 card on the field.",
        )

        result = self.analyze(card)

        self.assertNotIn("interaction", result["role_counts"])
