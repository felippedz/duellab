from fractions import Fraction
from itertools import combinations
from math import comb

from django.test import SimpleTestCase

from apps.decks.services import probability as P
from apps.decks.services.parser import parse_decklist


class ParserTests(SimpleTestCase):
    def test_sections_and_quantities(self):
        text = """Main Deck (40)
3x Ash Blossom & Joyous Spring
Maxx "C" x2
1 Pot of Greed
Monsters:
2 Effect Veiler
Extra Deck:
1x Accesscode Talker
Side Deck
3 Nibiru, the Primal Being
"""
        r = parse_decklist(text)
        got = [(e.raw_name, e.quantity, e.section) for e in r.entries]
        self.assertIn(("Ash Blossom & Joyous Spring", 3, "main"), got)
        self.assertIn(('Maxx "C"', 2, "main"), got)
        self.assertIn(("Effect Veiler", 2, "main"), got)
        self.assertIn(("Accesscode Talker", 1, "extra"), got)
        self.assertIn(("Nibiru, the Primal Being", 3, "side"), got)
        self.assertTrue(r.explicit_sections)

    def test_ydk(self):
        r = parse_decklist("#created by x\n#main\n111111111\n111111111\n222222222\n#extra\n333333333\n!side\n444444444\n")
        got = {(e.card_id, e.section): e.quantity for e in r.entries}
        self.assertEqual(got, {(111111111, "main"): 2, (222222222, "main"): 1, (333333333, "extra"): 1, (444444444, "side"): 1})

    def test_name_starting_with_digit_keeps_fallback(self):
        e = parse_decklist("7 Completed").entries[0]
        self.assertEqual((e.raw_name, e.quantity, e.fallback_name), ("Completed", 7, "7 Completed"))

    def test_suffix_plain_quantities(self):
        r = parse_decklist(
            "Ancient Gear Box 1\n"
            "Ancient Gear Dark Golem 3\n"
            "Ancient Gear Hunting Hound 2"
        )
        self.assertEqual(
            [(e.raw_name, e.quantity, e.fallback_name) for e in r.entries],
            [
                ("Ancient Gear Box", 1, "Ancient Gear Box 1"),
                ("Ancient Gear Dark Golem", 3, "Ancient Gear Dark Golem 3"),
                ("Ancient Gear Hunting Hound", 2, "Ancient Gear Hunting Hound 2"),
            ],
        )

    def test_x_saber_not_eaten(self):
        e = parse_decklist("3 X-Saber Airbellum").entries[0]
        self.assertEqual((e.raw_name, e.quantity), ("X-Saber Airbellum", 3))

    def test_duplicates_merge_and_setcode_stripped(self):
        r = parse_decklist("2 Ash Blossom (LEDE-EN001)\n1 Ash Blossom")
        self.assertEqual([(e.raw_name, e.quantity) for e in r.entries], [("Ash Blossom", 3)])


class ProbabilityTests(SimpleTestCase):
    def test_at_least_one_known_value(self):
        exact = 1 - Fraction(comb(37, 5), comb(40, 5))
        self.assertEqual(P.p_at_least(40, 3, 5, 1), exact)
        self.assertAlmostEqual(float(exact), 0.33755, places=4)

    def test_distribution_sums_to_one(self):
        self.assertEqual(sum(P.distribution(60, 9, 5)), 1)

    def test_requirements_match_brute_force_with_overlap(self):
        # 12-card deck; A has 2 copies [starter], B 1 copy [starter, extender], C 2 copies [extender]
        cards = [(2, frozenset({"starter"})), (1, frozenset({"starter", "extender"})), (2, frozenset({"extender"}))]
        total, hand = 12, 4
        deck = ["A"] * 2 + ["B"] + ["C"] * 2 + ["x"] * 7
        tags = {"A": {"starter"}, "B": {"starter", "extender"}, "C": {"extender"}, "x": set()}
        good = tot = 0
        for idxs in combinations(range(total), hand):
            tot += 1
            s = sum("starter" in tags[deck[i]] for i in idxs)
            e = sum("extender" in tags[deck[i]] for i in idxs)
            good += s >= 1 and e >= 1
        self.assertEqual(P.prob_requirements(total, cards, hand, {"starter": 1, "extender": 1}), Fraction(good, tot))

    def test_single_tag_matches_hypergeometric(self):
        self.assertEqual(P.prob_requirements(40, [(3, frozenset({"s"})), (2, frozenset({"s"}))], 5, {"s": 2}),
                         P.p_at_least(40, 5, 5, 2))

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            P.prob_requirements(40, [(3, frozenset({"s"}))], 50, {"s": 1})


class StrategicSignalTests(SimpleTestCase):
    def test_effect_text_produces_explainable_role_signals(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import analyze_deck_roles

        card = SimpleNamespace(
            ygopro_id=123,
            name="Example Searcher",
            description="If this card is Normal Summoned: You can add 1 Spell from your Deck to your hand.",
            pk=123, card_type="Effect Monster", category="monster", attribute="", race="", level=None, atk=None,
            def_value=None, archetype="", image_small_url="", is_extra_deck=False,
        )
        line = SimpleNamespace(card=card, section="main", quantity=3)
        result = analyze_deck_roles([line])

        self.assertEqual(result["role_counts"], {"starter": 3})
        self.assertEqual(result["classified_cards"], 1)
        self.assertIn("starter", result["role_assessments"][0]["roles"])

    def test_extra_deck_cards_are_not_counted_as_main_engine_roles(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import analyze_deck_roles

        card = SimpleNamespace(
            ygopro_id=456,
            name="Example Negator",
            description="You can negate the activation of a Spell Card.",
            pk=456, card_type="Effect Monster", category="monster", attribute="", race="", level=None, atk=None,
            def_value=None, archetype="", image_small_url="", is_extra_deck=True,
        )
        line = SimpleNamespace(card=card, section="extra", quantity=1)
        result = analyze_deck_roles([line])

        self.assertEqual(result["role_counts"], {})
        self.assertEqual(result["role_assessments"], [])



class CardRelationshipTests(SimpleTestCase):
    def test_explicit_card_reference_creates_explainable_relationship(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import analyze_card_relationships

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        source = make_card(
            1001, "Example Searcher",
            "You can add 1 Example Target from your Deck to your hand.",
        )
        target = make_card(1002, "Example Target")
        result = analyze_card_relationships([
            SimpleNamespace(card=source, section="main", quantity=2),
            SimpleNamespace(card=target, section="main", quantity=1),
        ])

        self.assertEqual(result["relationship_count"], 1)
        relation = result["relationships"][0]
        self.assertEqual(relation["source"]["name"], "Example Searcher")
        self.assertEqual(relation["target"]["name"], "Example Target")
        self.assertIn("searches", relation["relation_types"])
        self.assertEqual(relation["confidence"], "explicit_name_within_action_span")

    def test_relationship_engine_does_not_invent_links_without_name_reference(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import analyze_card_relationships

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        a = make_card(2001, "Alpha", "You can Special Summon a monster from your Deck.")
        b = make_card(2002, "Beta")
        result = analyze_card_relationships([
            SimpleNamespace(card=a, section="main", quantity=1),
            SimpleNamespace(card=b, section="main", quantity=1),
        ])

        self.assertEqual(result["relationships"], [])
        self.assertEqual(result["relationship_count"], 0)


    def test_relationship_labels_distinguish_search_and_recovery(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import analyze_card_relationships

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        searcher = make_card(
            3001, "Deck Searcher",
            'Add 1 Recovery Target from your Deck to your hand.',
        )
        up_to_searcher = make_card(
            3004, "Ancient Gear Dark Golem",
            'You can add up to 2 cards ("Ancient Gear" cards and/or "Geartown") from your Deck to your hand, then discard 1 card.',
        )
        recoverer = make_card(
            3002, "Graveyard Recoverer",
            "Add 1 Recovery Target from your GY to your hand.",
        )
        target = make_card(3003, "Recovery Target")
        geartown = make_card(3005, "Geartown")
        result = analyze_card_relationships([
            SimpleNamespace(card=searcher, section="main", quantity=1),
            SimpleNamespace(card=up_to_searcher, section="main", quantity=1),
            SimpleNamespace(card=recoverer, section="main", quantity=1),
            SimpleNamespace(card=target, section="main", quantity=1),
            SimpleNamespace(card=geartown, section="main", quantity=1),
        ])

        by_source = {item["source"]["name"]: item["relation_types"] for item in result["relationships"]}
        self.assertIn("searches", by_source["Deck Searcher"])
        self.assertNotIn("recovers", by_source["Deck Searcher"])
        self.assertIn("searches", by_source["Ancient Gear Dark Golem"])
        self.assertNotIn("recovers", by_source["Ancient Gear Dark Golem"])
        self.assertIn("recovers", by_source["Graveyard Recoverer"])
        self.assertNotIn("searches", by_source["Graveyard Recoverer"])

    def test_relationship_actions_are_detected_in_long_effect_clauses(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import analyze_card_relationships

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        source = make_card(
            5001, "Ancient Gear Dark Golem",
            'If this card is Normal or Special Summoned: You can add up to 2 cards '
            '("Ancient Gear" cards and/or "Geartown") from your Deck to your hand, '
            'then discard 1 card.',
        )
        target = make_card(5002, "Geartown")
        result = analyze_card_relationships([
            SimpleNamespace(card=source, section="main", quantity=1),
            SimpleNamespace(card=target, section="main", quantity=1),
        ])

        relation = result["relationships"][0]
        self.assertEqual(relation["source"]["name"], "Ancient Gear Dark Golem")
        self.assertEqual(relation["target"]["name"], "Geartown")
        self.assertIn("searches", relation["relation_types"])
        self.assertEqual(relation["confidence"], "explicit_name_within_action_span")

    def test_relationship_engine_recognizes_distinct_action_types(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import analyze_card_relationships

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        cases = [
            ("Summoner", "You can Special Summon Target from your hand.", "summons"),
            ("Destroyer", "You can destroy Target.", "destroys"),
            ("Banisher", "Banish Target.", "banishes"),
            ("Negator", "Negate Target's effects.", "negates"),
            ("Sender", "Send Target to the GY.", "sends_to_gy"),
            ("Recycler", "Add Target from your GY to your hand.", "recovers"),
        ]
        for index, (source_name, effect, expected) in enumerate(cases, start=5100):
            source = make_card(index, source_name, effect)
            target = make_card(index + 100, "Target")
            result = analyze_card_relationships([
                SimpleNamespace(card=source, section="main", quantity=1),
                SimpleNamespace(card=target, section="main", quantity=1),
            ])
            self.assertEqual(result["relationship_count"], 1, source_name)
            self.assertIn(expected, result["relationships"][0]["relation_types"], source_name)

    def test_action_in_separate_sentence_is_not_attached_to_card_reference(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import analyze_card_relationships

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        source = make_card(
            5201, "Example Card",
            "This card mentions Target. You can Special Summon a monster from your Deck.",
        )
        target = make_card(5202, "Target")
        result = analyze_card_relationships([
            SimpleNamespace(card=source, section="main", quantity=1),
            SimpleNamespace(card=target, section="main", quantity=1),
        ])
        self.assertEqual(result["relationships"][0]["relation_types"], [])
        self.assertEqual(result["relationships"][0]["confidence"], "explicit_name_reference")

    def test_ua_hyper_stadium_recovers_ua_stadium_from_gy(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import analyze_card_relationships

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Spell Card", category="spell", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        source = make_card(
            6101, "U.A. Hyper Stadium",
            'You can activate 1 of these effects; ● Add 1 "U.A." or "F.A." monster '
            'from your Deck to your hand. ● Add 1 "U.A. Stadium" from your GY to your hand.',
        )
        stadium = make_card(6102, "U.A. Stadium")
        result = analyze_card_relationships([
            SimpleNamespace(card=source, section="main", quantity=1),
            SimpleNamespace(card=stadium, section="main", quantity=1),
        ])

        self.assertEqual(result["relationship_count"], 1)
        relation = result["relationships"][0]
        self.assertEqual(relation["target"]["name"], "U.A. Stadium")
        self.assertEqual(relation["relation_types"], ["recovers"])
        self.assertEqual(relation["zone_transfers"], ["gy_to_hand"])
        self.assertEqual(relation["confidence"], "explicit_name_within_action_span")
        self.assertIn("U.A. Stadium", relation["evidence"])
        self.assertIn("from your GY", relation["evidence"])

    def test_archetype_reference_links_only_matching_card_category(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import analyze_card_relationships

        def make_card(card_id, name, description="", archetype="", category="monster", card_type="Effect Monster"):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type=card_type, category=category, attribute="", race="", level=None,
                atk=None, def_value=None, archetype=archetype, image_small_url="", is_extra_deck=False,
            )

        source = make_card(
            6151, "U.A. Search Spell",
            'Add 1 "U.A." monster from your Deck to your hand.',
            category="spell", card_type="Spell Card",
        )
        ua_monster = make_card(6152, "U.A. Midfielder", archetype="U.A.")
        ua_spell = make_card(6153, "U.A. Stadium", archetype="U.A.", category="spell", card_type="Spell Card")
        result = analyze_card_relationships([
            SimpleNamespace(card=source, section="main", quantity=1),
            SimpleNamespace(card=ua_monster, section="main", quantity=1),
            SimpleNamespace(card=ua_spell, section="main", quantity=1),
        ])

        self.assertEqual(result["relationship_count"], 1)
        relation = result["relationships"][0]
        self.assertEqual(relation["target"]["name"], "U.A. Midfielder")
        self.assertEqual(relation["reference_kind"], "archetype")
        self.assertEqual(relation["confidence"], "archetype_action_reference")
        self.assertEqual(relation["relation_types"], ["searches"])
        self.assertEqual(relation["zone_transfers"], ["deck_to_hand"])

    def test_action_in_another_bullet_is_not_attached_to_reference(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import analyze_card_relationships

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Spell Card", category="spell", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        source = make_card(
            6201, "Alternative Effects",
            '● Add 1 card from your Deck to your hand. '
            '● You can Special Summon Target from your hand.',
        )
        target = make_card(6202, "Target")
        result = analyze_card_relationships([
            SimpleNamespace(card=source, section="main", quantity=1),
            SimpleNamespace(card=target, section="main", quantity=1),
        ])

        self.assertEqual(result["relationships"][0]["relation_types"], ["summons"])

    def test_side_deck_cards_are_not_used_as_relationship_targets(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import analyze_card_relationships

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        source = make_card(4001, "Main Card", "Add 1 Side Target from your Deck to your hand.")
        side_target = make_card(4002, "Side Target")
        result = analyze_card_relationships([
            SimpleNamespace(card=source, section="main", quantity=1),
            SimpleNamespace(card=side_target, section="side", quantity=1),
        ])

        self.assertEqual(result["relationship_count"], 0)

    def test_combo_discovery_excludes_archetype_inferred_edges(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import discover_combo_lines

        def make_card(card_id, name, description="", archetype=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype=archetype, image_small_url="", is_extra_deck=False,
            )

        starter = make_card(
            7051, "U.A. Self Summoner",
            'You can add 1 "U.A." monster from your Deck to your hand. '
            'You can Special Summon this card from your hand by returning 1 "U.A." monster you control to the hand.',
            archetype="U.A.",
        )
        other_ua = make_card(7052, "U.A. Midfielder", archetype="U.A.")
        result = discover_combo_lines([
            SimpleNamespace(card=starter, section="main", quantity=3),
            SimpleNamespace(card=other_ua, section="main", quantity=2),
        ])

        self.assertEqual(result["candidate_line_count"], 0)
        self.assertEqual(result["lines"], [])

    def test_combo_discovery_builds_two_step_candidate_from_starter(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import discover_combo_lines

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        starter = make_card(
            7001, "Starter",
            "You can add 1 Extender from your Deck to your hand.",
        )
        extender = make_card(
            7002, "Extender",
            "You can Special Summon Boss from your hand by discarding 1 card once per turn.",
        )
        boss = make_card(7003, "Boss")
        result = discover_combo_lines([
            SimpleNamespace(card=starter, section="main", quantity=3),
            SimpleNamespace(card=extender, section="main", quantity=2),
            SimpleNamespace(card=boss, section="main", quantity=1),
        ])

        self.assertEqual(result["candidate_line_count"], 1)
        line = result["lines"][0]
        self.assertEqual([card["name"] for card in line["cards"]], ["Starter", "Extender", "Boss"])
        self.assertEqual(line["step_count"], 2)
        self.assertEqual(line["confidence"], "textual_candidate")
        second_step = line["steps"][1]
        self.assertIn(
            {"kind": "possible_cost", "value": "discard", "evidence": second_step["evidence"][:300]},
            second_step["requirements"],
        )
        self.assertIn(
            {"kind": "restriction", "value": "once_per_turn", "evidence": second_step["evidence"][:300]},
            second_step["requirements"],
        )
        self.assertEqual(second_step["potential_interruption_windows"][0]["kind"], "summon")

    def test_combo_discovery_does_not_call_single_relation_a_combo(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import discover_combo_lines

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        starter = make_card(7101, "Starter", "You can add 1 Target from your Deck to your hand.")
        target = make_card(7102, "Target")
        result = discover_combo_lines([
            SimpleNamespace(card=starter, section="main", quantity=1),
            SimpleNamespace(card=target, section="main", quantity=1),
        ])
        self.assertEqual(result["candidate_line_count"], 0)
        self.assertEqual(result["lines"], [])



    def test_combo_simulation_moves_cards_between_hand_deck_and_field(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import simulate_combo_line

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        starter = make_card(8001, "Starter", "You can add 1 Extender from your Deck to your hand.")
        extender = make_card(8002, "Extender", "You can Special Summon Boss from your hand.")
        boss = make_card(8003, "Boss")
        lines = [
            SimpleNamespace(card=starter, section="main", quantity=3),
            SimpleNamespace(card=extender, section="main", quantity=2),
            SimpleNamespace(card=boss, section="main", quantity=1),
        ]

        result = simulate_combo_line(lines, 0, [8001, 8003])

        self.assertEqual(result["status"], "completed")
        self.assertEqual([step["status"] for step in result["steps"]], ["simulated", "simulated"])
        self.assertEqual(result["final_state"]["field"][0]["card"]["name"], "Boss")
        self.assertEqual(result["final_state"]["hand"][0]["card"]["name"], "Starter")
        self.assertEqual(result["final_state"]["hand"][1]["card"]["name"], "Extender")

    def test_combo_simulation_can_stop_at_a_hypothetical_interruption(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import simulate_combo_line

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        starter = make_card(8101, "Starter", "You can add 1 Extender from your Deck to your hand.")
        extender = make_card(8102, "Extender", "You can Special Summon Boss from your hand.")
        boss = make_card(8103, "Boss")
        lines = [
            SimpleNamespace(card=starter, section="main", quantity=3),
            SimpleNamespace(card=extender, section="main", quantity=2),
            SimpleNamespace(card=boss, section="main", quantity=1),
        ]

        result = simulate_combo_line(lines, 0, [8101], interrupt_at_step=2)

        self.assertEqual(result["status"], "interrupted")
        self.assertEqual(result["steps"][-1]["status"], "interrupted")
        self.assertEqual(result["final_state"]["hand"][1]["card"]["name"], "Extender")
        self.assertEqual(result["final_state"]["field"], [])


    def test_combo_simulation_rejects_hand_with_more_copies_than_deck(self):
        from types import SimpleNamespace
        from apps.decks.services.intelligence import simulate_combo_line

        def make_card(card_id, name, description=""):
            return SimpleNamespace(
                ygopro_id=card_id, pk=card_id, name=name, description=description,
                card_type="Effect Monster", category="monster", attribute="", race="", level=None,
                atk=None, def_value=None, archetype="", image_small_url="", is_extra_deck=False,
            )

        starter = make_card(8201, "Starter", "You can add 1 Extender from your Deck to your hand.")
        extender = make_card(8202, "Extender", "You can Special Summon Boss from your hand.")
        boss = make_card(8203, "Boss")
        lines = [
            SimpleNamespace(card=starter, section="main", quantity=1),
            SimpleNamespace(card=extender, section="main", quantity=1),
            SimpleNamespace(card=boss, section="main", quantity=1),
        ]

        result = simulate_combo_line(lines, 0, [8201, 8201])

        self.assertEqual(result["status"], "invalid_hand")
        self.assertIn("más copias", result["detail"])
