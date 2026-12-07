from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.decks.services.intelligence import analyze_card_relationships, analyze_deck_engines, analyze_functional_synergy, analyze_resource_profiles, analyze_structural_compatibility, annotate_combo_functional_evidence, analyze_strategic_routes, discover_combo_lines, _assess_resource_availability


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
            self.line(self.make_card(4, "VS Mad Love", "Vanquish Soul"), quantity=1),
            self.line(self.make_card(2, "U.A. Midfielder", "U.A."), quantity=2),
            self.line(self.make_card(5, "U.A. Perfect Ace", "U.A."), quantity=1),
            self.line(self.make_card(3, "Book of Moon"), quantity=1),
        ]

        result = analyze_deck_engines(lines)

        self.assertEqual(result["architecture"], "hybrid")
        self.assertEqual(result["engine_count"], 2)
        self.assertEqual(result["package_candidate_count"], 2)
        self.assertIsNone(result["synergy_index"])
        self.assertEqual(result["synergy_status"], "pending_relationship_validation")
        self.assertEqual(result["generic_support"]["copy_count"], 1)
        self.assertEqual(result["engines"][0]["name"], "Vanquish Soul")
        self.assertEqual(result["engines"][0]["position"], "primary")
        self.assertEqual(result["engines"][1]["position"], "secondary")

    def test_equal_size_engines_are_both_co_primary(self):
        lines = [
            self.line(self.make_card(5, "VS Card", "Vanquish Soul"), quantity=2),
            self.line(self.make_card(7, "VS Second", "Vanquish Soul")),
            self.line(self.make_card(6, "UA Card", "U.A."), quantity=2),
            self.line(self.make_card(8, "UA Second", "U.A.")),
        ]

        result = analyze_deck_engines(lines)

        self.assertEqual(
            [engine["position"] for engine in result["engines"]],
            ["co_primary", "co_primary"],
        )

    def test_pure_engine_is_not_mistaken_for_a_hybrid(self):
        lines = [
            self.line(self.make_card(10, "Gear Golem", "Ancient Gear"), quantity=3),
            self.line(self.make_card(11, "Gear Wyvern", "Ancient Gear"), quantity=2),
        ]

        result = analyze_deck_engines(lines)

        self.assertEqual(result["architecture"], "single_package_candidate")
        self.assertEqual(result["engine_count"], 1)
        self.assertEqual(result["engines"][0]["copy_count"], 5)

    def test_extra_and_side_cards_do_not_change_main_engine_composition(self):
        lines = [
            self.line(self.make_card(20, "Main VS", "Vanquish Soul")),
            self.line(self.make_card(21, "Extra U.A.", "U.A."), section="extra"),
            self.line(self.make_card(22, "Side Gear", "Ancient Gear"), section="side"),
        ]

        result = analyze_deck_engines(lines)

        self.assertEqual(result["architecture"], "unclassified_with_isolated_archetype_cards")
        self.assertEqual(result["engines"], [])
        self.assertEqual([item["name"] for item in result["isolated_archetype_cards"]], ["Vanquish Soul"])

    def test_cross_engine_combo_path_is_labeled_only_when_explicit_edges_form_a_path(self):
        source = self.make_card(
            30, "VS Searcher", "Vanquish Soul",
            "Add 1 U.A. Midfielder from your Deck to your hand.",
        )
        bridge = self.make_card(
            31, "U.A. Midfielder", "U.A.",
            "Add 1 Generic Support from your Deck to your hand.",
        )
        target = self.make_card(32, "Generic Support", "", "A support card.")
        vs_member = self.make_card(33, "VS Member", "Vanquish Soul")
        ua_member = self.make_card(34, "U.A. Member", "U.A.")
        lines = [self.line(source), self.line(bridge), self.line(target), self.line(vs_member), self.line(ua_member)]

        result = discover_combo_lines(lines)

        self.assertEqual(result["engine_analysis"]["architecture"], "hybrid")
        self.assertGreaterEqual(result["candidate_line_count"], 1)
        cross_engine_line = next(
            line for line in result["lines"]
            if line["cards"][0]["ygopro_id"] == 30
            and line["cards"][-1]["ygopro_id"] == 32
        )
        self.assertTrue(cross_engine_line["cross_engine"])
        self.assertEqual(
            cross_engine_line["engine_path"],
            ["Vanquish Soul", "U.A.", "Soporte genérico"],
        )

    def test_coexisting_engines_without_a_link_do_not_create_a_combo(self):
        source = self.make_card(40, "VS Searcher", "Vanquish Soul", "Add 1 card from your Deck to your hand.")
        unrelated = self.make_card(41, "U.A. Midfielder", "U.A.", "Special Summon this card from your hand.")
        result = discover_combo_lines([self.line(source), self.line(unrelated)])

        self.assertEqual(result["candidate_line_count"], 0)


    def test_singleton_archetypes_are_not_reported_as_engines(self):
        lines = [
            self.line(self.make_card(60, "Ancient Gear", "Ancient Gear"), quantity=3),
            self.line(self.make_card(61, "Harpie's Feather Duster", "Harpie")),
            self.line(self.make_card(62, "Book of Moon")),
        ]
        result = analyze_deck_engines(lines)
        self.assertEqual(result["engine_count"], 0)
        self.assertEqual(result["engines"], [])
        self.assertEqual(
            [item["name"] for item in result["isolated_archetype_cards"]],
            ["Ancient Gear", "Harpie"],
        )
        self.assertEqual(result["generic_support"]["copy_count"], 1)


    def test_explicit_different_attribute_reveal_can_be_satisfied_by_other_package(self):
        vs_source = self.make_card(
            80, "VS Effect", "Vanquish Soul",
            "You can reveal 1 other monster in your hand with a different Attribute as this card; Special Summon this card.",
        )
        ua_support = self.make_card(81, "U.A. Support", "U.A.")
        ua_support.attribute = "EARTH"
        ua_second = self.make_card(83, "U.A. Second Support", "U.A.")
        # Keep the second distinct U.A. card for package classification, but make
        # it ineligible for this different-Attribute reveal requirement.
        ua_second.attribute = "FIRE"
        vs_source.attribute = "FIRE"
        lines = [
            self.line(vs_source),
            self.line(self.make_card(82, "VS Second", "Vanquish Soul")),
            self.line(ua_support, quantity=2),
            self.line(ua_second),
        ]
        engines = analyze_deck_engines(lines)

        result = analyze_structural_compatibility(lines, engines)

        self.assertEqual(result["match_count"], 1)
        match = result["matches"][0]
        self.assertEqual(match["source_package"], "Vanquish Soul")
        self.assertEqual(match["supporting_package"], "U.A.")
        self.assertEqual(match["requirement"], "reveal_different_attribute")
        self.assertEqual(match["matching_attribute"], "EARTH")
        self.assertEqual(match["assessment"], "explicit_requirement_candidate_satisfied_by_other_package")

    def test_shared_machine_type_without_effect_requirement_is_not_synergy(self):
        source = self.make_card(90, "Machine A", "Package A", "This card gains 300 ATK.")
        support = self.make_card(91, "Machine B", "Package B", "This card gains 200 ATK.")
        source.race = support.race = "Machine"
        result = analyze_structural_compatibility(
            [self.line(source), self.line(self.make_card(92, "Package A second", "Package A")), self.line(support), self.line(self.make_card(93, "Package B second", "Package B"))],
            analyze_deck_engines([
                self.line(source), self.line(self.make_card(92, "Package A second", "Package A")),
                self.line(support), self.line(self.make_card(93, "Package B second", "Package B"))
            ])
        )
        self.assertEqual(result["match_count"], 0)
        self.assertEqual(result["status"], "no_supported_requirement_matches")


    def test_archetype_relationship_rejects_target_that_fails_explicit_level_filter(self):
        source = self.make_card(
            101, "Angelechy Search", "Angelechy",
            "Add 1 Level 4 or lower Angelechy monster from your Deck to your hand.",
        )
        valid = self.make_card(102, "Angelechy Level 4", "Angelechy")
        valid.level = 4
        invalid = self.make_card(103, "Angelechy Level 5", "Angelechy")
        invalid.level = 5

        result = analyze_card_relationships([
            self.line(source), self.line(valid), self.line(invalid)
        ])
        targets = {
            relation["target"]["ygopro_id"]
            for relation in result["relationships"]
            if relation["source"]["ygopro_id"] == 101
            and relation["reference_kind"] == "archetype"
        }

        self.assertIn(102, targets)
        self.assertNotIn(103, targets)

    def test_archetype_relationship_validates_explicit_attribute_and_race_filters(self):
        source = self.make_card(
            104, "Angelechy Search", "Angelechy",
            "Add 1 FIRE Angelechy Warrior monster from your Deck to your hand.",
        )
        valid = self.make_card(105, "Angelechy Fire Warrior", "Angelechy")
        valid.attribute = "FIRE"
        valid.race = "Warrior"
        wrong_attribute = self.make_card(106, "Angelechy Earth Warrior", "Angelechy")
        wrong_attribute.attribute = "EARTH"
        wrong_attribute.race = "Warrior"

        result = analyze_card_relationships([
            self.line(source), self.line(valid), self.line(wrong_attribute)
        ])
        targets = {
            relation["target"]["ygopro_id"]: relation
            for relation in result["relationships"]
            if relation["source"]["ygopro_id"] == 104
            and relation["reference_kind"] == "archetype"
        }

        self.assertIn(105, targets)
        self.assertNotIn(106, targets)
        self.assertIn("attribute", targets[105]["selector_validation"]["validated_filters"])
        self.assertIn("race", targets[105]["selector_validation"]["validated_filters"])

    def test_package_relationships_are_reported_as_observations_not_synergy(self):
        from apps.decks.services.intelligence import analyze_package_relationships
        ua = self.make_card(70, "U.A. Midfielder", "U.A.")
        ua2 = self.make_card(71, "U.A. Perfect Ace", "U.A.")
        vs = self.make_card(72, "Vanquish Soul Razen", "Vanquish Soul")
        vs2 = self.make_card(73, "Vanquish Soul Mad Love", "Vanquish Soul")
        lines = [self.line(ua), self.line(ua2), self.line(vs), self.line(vs2)]
        engines = analyze_deck_engines(lines)
        relationships = {
            "relationships": [{
                "source": {"ygopro_id": 70, "name": ua.name},
                "target": {"ygopro_id": 72, "name": vs.name},
                "relation_types": ["searches"],
                "reference_kind": "card_name",
                "evidence": "Add 1 Vanquish Soul Razen from your Deck to your hand.",
            }]
        }
        result = analyze_package_relationships(engines, relationships)
        self.assertEqual(result["connection_count"], 1)
        self.assertEqual(result["status"], "textual_observations_only")
        self.assertEqual(
            result["observed_connections"][0]["assessment"],
            "observed_textual_connection_not_validated_synergy",
        )


class ResourceProfileTests(SimpleTestCase):
    def make_card(self, card_id, name, archetype="", description=""):
        return SimpleNamespace(
            ygopro_id=card_id, pk=card_id, name=name, description=description,
            card_type="Effect Monster", category="monster", attribute="EARTH",
            race="Machine", level=4, atk=1000, def_value=1000,
            archetype=archetype, image_url="", image_small_url="", is_extra_deck=False,
        )

    def line(self, card, section="main", quantity=1):
        return SimpleNamespace(card=card, section=section, quantity=quantity)

    def test_explicit_resource_providers_and_consumers_are_classified(self):
        miller = self.make_card(
            201, "Deck Miller", "Engine A",
            "Send 1 card from your Deck to the GY.",
        )
        reborn = self.make_card(
            202, "Graveyard Reborn", "Engine B",
            "Special Summon 1 monster from your GY.",
        )
        discard = self.make_card(
            203, "Hand Cost", "Engine B",
            "Discard 1 card; draw 2 cards.",
        )
        reveal = self.make_card(
            204, "Attribute Revealer", "Engine A",
            "Reveal 1 other monster in your hand with a different Attribute as this card.",
        )

        result = analyze_resource_profiles([
            self.line(miller), self.line(reborn), self.line(discard), self.line(reveal, quantity=2)
        ])
        profiles = {item["card"]["ygopro_id"]: item for item in result["profiles"]}

        self.assertEqual(result["classified_cards"], 4)
        self.assertIn("provides_gy_card", [s["kind"] for s in profiles[201]["signals"]])
        self.assertIn("provides_field_body", [s["kind"] for s in profiles[202]["signals"]])
        self.assertIn("consumes_hand_card", [s["kind"] for s in profiles[203]["signals"]])
        self.assertIn("consumes_hand_monster", [s["kind"] for s in profiles[204]["signals"]])
        self.assertEqual(profiles[204]["quantity"], 2)

    def test_shared_resource_words_without_supported_operation_do_not_create_profile(self):
        card = self.make_card(
            205, "Generic Draw", "Engine A",
            "Draw 2 cards. This card gains 300 ATK.",
        )
        result = analyze_resource_profiles([self.line(card)])
        self.assertEqual(result["profile_count"], 0)
        self.assertEqual(result["status"], "no_supported_resource_signals")

    def test_side_deck_cards_are_excluded_from_resource_profiles(self):
        card = self.make_card(206, "Side Reborn", "Engine A", "Special Summon 1 monster from your GY.")
        result = analyze_resource_profiles([self.line(card, section="side")])
        self.assertEqual(result["profiles"], [])


    def test_broad_graveyard_zone_match_is_retained_but_not_promoted_to_support(self):
        provider = self.make_card(211, "GY Setup", "Engine A", "Send 1 card from your Deck to the GY.")
        consumer = self.make_card(212, "GY Cost", "Engine B", "Banish 1 card from your GY.")
        filler_a = self.make_card(213, "Engine A Body", "Engine A", "This card gains 100 ATK.")
        filler_b = self.make_card(214, "Engine B Body", "Engine B", "This card gains 100 ATK.")
        lines = [self.line(card) for card in (provider, consumer, filler_a, filler_b)]
        engines = analyze_deck_engines(lines)
        resources = analyze_resource_profiles(lines)

        result = analyze_functional_synergy(lines, engines, resources)
        self.assertEqual(result["relation_count"], 0)
        self.assertEqual(result["generic_resource_match_count"], 1)
        match = result["generic_resource_matches"][0]
        self.assertEqual(match["classification"], "generic_resource_match")
        self.assertEqual(match["provider_card"]["ygopro_id"], 211)
        self.assertEqual(match["consumer_card"]["ygopro_id"], 212)

    def test_generic_hand_search_is_not_promoted_as_support_for_unrestricted_discard_cost(self):
        provider = self.make_card(
            251, "Machine Searcher", "Engine A",
            "Add 1 EARTH Machine monster from your Deck to your hand."
        )
        consumer = self.make_card(252, "Discard Searcher", "Engine B", "Discard 1 card; add 1 card from your Deck to your hand.")
        filler_a = self.make_card(253, "Engine A Body", "Engine A")
        filler_b = self.make_card(254, "Engine B Body", "Engine B")
        lines = [self.line(card) for card in (provider, consumer, filler_a, filler_b)]
        result = analyze_functional_synergy(
            lines, analyze_deck_engines(lines), analyze_resource_profiles(lines)
        )
        self.assertEqual(result["relation_count"], 0)
        self.assertEqual(result["generic_resource_match_count"], 1)
        self.assertEqual(result["generic_resource_matches"][0]["consumer_operation"], "discard_from_hand")

    def test_reciprocal_support_in_one_resource_class_is_not_complementarity(self):
        a_provider = self.make_card(261, "A Mill", "Engine A", 'Send 1 "B Resource" from your Deck to the GY.')
        b_consumer = self.make_card(262, "B Banish", "Engine B", 'Banish 1 "B Resource" from your GY.')
        b_provider = self.make_card(263, "B Mill", "Engine B", 'Send 1 "A Resource" from your Deck to the GY.')
        a_consumer = self.make_card(264, "A Banish", "Engine A", 'Banish 1 "A Resource" from your GY.')
        a_resource = self.make_card(265, "A Resource", "Engine A")
        b_resource = self.make_card(266, "B Resource", "Engine B")
        lines = [self.line(card) for card in (a_provider, b_consumer, b_provider, a_consumer, a_resource, b_resource)]

        result = analyze_functional_synergy(
            lines, analyze_deck_engines(lines), analyze_resource_profiles(lines)
        )

        self.assertEqual(result["relation_count"], 2)
        self.assertEqual(
            {item["classification"] for item in result["relations"]},
            {"support"},
        )
        self.assertFalse(any(
            item["classification"] == "complementarity_candidate"
            for item in result["relations"]
        ))

    def test_explicit_summon_lock_can_flag_other_package_as_interference_candidate(self):
        lock = self.make_card(215, "Locking Effect", "Engine A", "You cannot Special Summon monsters for the rest of this turn.")
        summon = self.make_card(216, "Engine B Extender", "Engine B", "You can Special Summon this card from your hand.")
        filler_a = self.make_card(217, "Engine A Body", "Engine A", "This card gains 100 ATK.")
        filler_b = self.make_card(218, "Engine B Body", "Engine B", "This card gains 100 ATK.")
        lines = [self.line(card) for card in (lock, summon, filler_a, filler_b)]
        engines = analyze_deck_engines(lines)
        result = analyze_functional_synergy(lines, engines, analyze_resource_profiles(lines))

        self.assertEqual(result["interference_candidate_count"], 1)
        self.assertEqual(result["interference_candidates"][0]["classification"], "interference_candidate")
        self.assertEqual(result["interference_candidates"][0]["potentially_affected_card"]["ygopro_id"], 216)

    def test_summon_lock_with_explicit_exception_is_not_assumed_to_conflict(self):
        lock = self.make_card(219, "Restricted Effect", "Engine A", "You cannot Special Summon monsters, except Engine A monsters.")
        summon = self.make_card(220, "Engine B Extender", "Engine B", "You can Special Summon this card from your hand.")
        filler_a = self.make_card(221, "Engine A Body", "Engine A", "This card gains 100 ATK.")
        filler_b = self.make_card(222, "Engine B Body", "Engine B", "This card gains 100 ATK.")
        lines = [self.line(card) for card in (lock, summon, filler_a, filler_b)]
        engines = analyze_deck_engines(lines)
        result = analyze_functional_synergy(lines, engines, analyze_resource_profiles(lines))

        self.assertEqual(result["interference_candidate_count"], 0)


    def test_structural_requirement_is_reported_as_dependency_not_generic_support(self):
        provider = self.make_card(223, "Different Attribute Body", "Engine B", "This card gains 100 ATK.")
        consumer = self.make_card(224, "Reveal Requirement", "Engine A", "Reveal 1 other monster in your hand with a different Attribute as this card.")
        filler_a = self.make_card(225, "Engine A Body", "Engine A", "This card gains 100 ATK.")
        filler_b = self.make_card(226, "Engine B Body", "Engine B", "This card gains 100 ATK.")
        lines = [self.line(card) for card in (provider, consumer, filler_a, filler_b)]
        engines = analyze_deck_engines(lines)
        structural = {
            "matches": [{
                "source_package": "Engine A",
                "supporting_package": "Engine B",
                "source_card": {"ygopro_id": 224, "name": "Reveal Requirement"},
                "supporting_card": {"ygopro_id": 223, "name": "Different Attribute Body"},
                "requirement": "reveal_different_attribute",
                "matching_attribute": "LIGHT",
                "evidence": "reveal a monster with a different Attribute",
                "confidence": "textual_structural_match",
                "copy_count": 1,
            }]
        }

        result = analyze_functional_synergy(lines, engines, analyze_resource_profiles(lines), structural)
        dependency = next(item for item in result["relations"] if item["classification"] == "dependency")
        self.assertEqual(dependency["resource"], "hand_monster_attribute")
        self.assertEqual(dependency["provider_card"]["ygopro_id"], 223)

    def test_archetype_specific_gy_consumer_rejects_nonmatching_milled_card(self):
        miller = self.make_card(
            230, "Theorealize", "Medius",
            'Send 1 "Medius the Pure" from your Deck to the GY.',
        )
        medius = self.make_card(231, "Medius the Pure", "Medius")
        consumer = self.make_card(
            232, "Rhapsodia", "Elfnote",
            'Target 1 "Elfnote" monster in your GY.',
        )
        filler_a = self.make_card(233, "Medius second", "Medius")
        filler_b = self.make_card(234, "Elfnote second", "Elfnote")
        lines = [self.line(card) for card in (miller, medius, consumer, filler_a, filler_b)]
        engines = analyze_deck_engines(lines)
        resources = analyze_resource_profiles(lines)
        result = analyze_functional_synergy(lines, engines, resources)

        self.assertEqual(result["relation_count"], 0)
        rejected = next(
            item for item in result["eligibility_reviews"]
            if item["provider_card"]["ygopro_id"] == 230
            and item["consumer_card"]["ygopro_id"] == 232
        )
        self.assertEqual(rejected["eligibility"], "ineligible")
        self.assertIn("archetype_mismatch", rejected["evidence"])

    def test_resource_subject_validates_category_attribute_race_and_level(self):
        provider = self.make_card(
            243, "Resource Monster", "",
            'Send 1 "Resource Monster" from your Deck to the GY.',
        )
        provider.attribute = "FIRE"
        provider.race = "Warrior"
        provider.level = 4
        consumer = self.make_card(
            244, "Filtered GY Target", "Engine B",
            "Target 1 FIRE Warrior Level 4 or lower monster in your GY.",
        )
        filler_a = self.make_card(245, "Engine A second", "Engine A")
        filler_b = self.make_card(246, "Engine B second", "Engine B")
        lines = [self.line(provider), self.line(consumer), self.line(filler_a), self.line(filler_b)]
        result = analyze_functional_synergy(
            lines, analyze_deck_engines(lines), analyze_resource_profiles(lines)
        )

        self.assertEqual(result["relation_count"], 1)
        self.assertEqual(
            result["relations"][0]["eligibility_status"],
            "eligible_for_detected_filters",
        )

    def test_resource_subject_rejects_attribute_mismatch(self):
        provider = self.make_card(
            247, "Wrong Attribute Resource", "",
            'Send 1 "Wrong Attribute Resource" from your Deck to the GY.',
        )
        provider.attribute = "EARTH"
        provider.race = "Warrior"
        provider.level = 4
        consumer = self.make_card(
            248, "Filtered GY Target", "Engine B",
            "Target 1 FIRE Warrior Level 4 or lower monster in your GY.",
        )
        filler_a = self.make_card(249, "Engine A second", "Engine A")
        filler_b = self.make_card(250, "Engine B second", "Engine B")
        lines = [self.line(provider), self.line(consumer), self.line(filler_a), self.line(filler_b)]
        result = analyze_functional_synergy(
            lines, analyze_deck_engines(lines), analyze_resource_profiles(lines)
        )

        self.assertEqual(result["relation_count"], 0)
        self.assertTrue(any(
            item["eligibility"] == "ineligible"
            and "attribute_mismatch" in item["evidence"]
            for item in result["eligibility_reviews"]
        ))

    def test_self_banish_is_not_treated_as_external_gy_resource_consumer(self):
        self_banish = self.make_card(
            235, "Self Banish", "Engine B",
            "Banish this card from your GY.",
        )
        miller = self.make_card(
            236, "Generic Miller", "Engine A",
            "Send 1 card from your Deck to the GY.",
        )
        filler_a = self.make_card(237, "Engine A second", "Engine A")
        filler_b = self.make_card(238, "Engine B second", "Engine B")
        lines = [self.line(card) for card in (self_banish, miller, filler_a, filler_b)]
        result = analyze_functional_synergy(
            lines, analyze_deck_engines(lines), analyze_resource_profiles(lines)
        )

        self.assertEqual(result["relation_count"], 0)
        self.assertTrue(any(
            item["consumer_card"]["ygopro_id"] == 235
            and item["eligibility"] == "ineligible"
            for item in result["eligibility_reviews"]
        ))

    def test_unresolved_provider_subject_is_not_promoted_to_support(self):
        miller = self.make_card(
            239, "Unknown Miller", "Engine A",
            "Send 1 card from your Deck to the GY.",
        )
        consumer = self.make_card(
            240, "Elfnote GY Target", "Engine B",
            'Target 1 "Elfnote" monster in your GY.',
        )
        filler_a = self.make_card(241, "Engine A second", "Engine A")
        filler_b = self.make_card(242, "Engine B second", "Engine B")
        lines = [self.line(card) for card in (miller, consumer, filler_a, filler_b)]
        result = analyze_functional_synergy(
            lines, analyze_deck_engines(lines), analyze_resource_profiles(lines)
        )

        self.assertEqual(result["relation_count"], 0)
        self.assertEqual(result["unverified_resource_match_count"], 1)

    def test_combo_report_keeps_resource_links_separate_from_executable_paths(self):
        provider = self.make_card(227, "GY Setup", "Engine A", "Send 1 card from your Deck to the GY.")
        consumer = self.make_card(228, "GY Cost", "Engine B", "Banish 1 card from your GY.")
        lines = [self.line(provider), self.line(consumer)]
        engines = analyze_deck_engines(lines)
        functional = analyze_functional_synergy(lines, engines, analyze_resource_profiles(lines))
        combo = {"lines": [], "limitations": []}

        result = annotate_combo_functional_evidence(combo, functional)
        self.assertEqual(len(result["functional_link_candidates"]), 0)
        self.assertEqual(len(result["generic_resource_candidates"]), 1)
        self.assertEqual(result["lines"], [])
        self.assertIn("no son combos ejecutables confirmados", result["limitations"][-1])

    def test_functional_link_reports_named_deck_target_availability(self):
        provider = self.make_card(901, "Deck Setup", "Engine A", "Send 1 \"Named Monster\" from your Deck to the GY.")
        target = self.make_card(902, "Named Monster", "Engine B")
        consumer = self.make_card(903, "GY Consumer", "Engine B", "Banish 1 monster from your GY.")
        lines = [self.line(provider), self.line(target, quantity=2), self.line(consumer)]
        profiles = analyze_resource_profiles(lines)
        provider_signal = next(signal for profile in profiles["profiles"] if profile["card"]["ygopro_id"] == 901 for signal in profile["signals"] if signal["kind"] == "provides_gy_card")
        consumer_signal = next(signal for profile in profiles["profiles"] if profile["card"]["ygopro_id"] == 903 for signal in profile["signals"] if signal["kind"] == "consumes_gy_card")

        result = _assess_resource_availability(lines, provider_signal, consumer_signal)

        self.assertEqual(result["status"], "target_present_in_deck")
        self.assertEqual(result["eligible_card_count"], 2)
        self.assertEqual(result["eligible_cards"][0]["card"]["ygopro_id"], 902)

    def test_functional_link_marks_hand_resource_as_starting_hand_dependent(self):
        provider = self.make_card(911, "Discard Outlet", "Engine A", "Send this card from your hand to the GY.")
        consumer = self.make_card(912, "GY Consumer", "Engine B", "Banish 1 monster from your GY.")
        lines = [self.line(provider), self.line(consumer)]
        profiles = analyze_resource_profiles(lines)
        provider_signal = next(signal for profile in profiles["profiles"] if profile["card"]["ygopro_id"] == 911 for signal in profile["signals"] if signal["kind"] == "provides_gy_card")
        consumer_signal = next(signal for profile in profiles["profiles"] if profile["card"]["ygopro_id"] == 912 for signal in profile["signals"] if signal["kind"] == "consumes_gy_card")

        result = _assess_resource_availability(lines, provider_signal, consumer_signal)

        self.assertEqual(result["status"], "requires_starting_hand")
        self.assertEqual(result["eligible_card_count"], 1)

    def test_functional_link_does_not_claim_unchecked_def_filter_is_available(self):
        provider = self.make_card(
            921, "DARK Searcher", "Engine A",
            "Add 1 DARK monster with 1500 or less DEF from your Deck to your hand."
        )
        target = self.make_card(922, "DARK Target", "Engine B")
        target.attribute = "DARK"
        target.def_value = 1000
        consumer = self.make_card(923, "Hand Consumer", "Engine B", "Discard 1 card.")
        lines = [self.line(provider), self.line(target), self.line(consumer)]
        profiles = analyze_resource_profiles(lines)
        provider_signal = next(
            signal for profile in profiles["profiles"] if profile["card"]["ygopro_id"] == 921
            for signal in profile["signals"] if signal["kind"] == "provides_hand_card"
        )
        consumer_signal = next(
            signal for profile in profiles["profiles"] if profile["card"]["ygopro_id"] == 923
            for signal in profile["signals"] if signal["kind"] == "consumes_hand_card"
        )

        result = _assess_resource_availability(lines, provider_signal, consumer_signal)

        self.assertEqual(result["status"], "unverified_selector")
        self.assertIsNone(result["eligible_card_count"])




class LocalStrategicDiagnosisTests(SimpleTestCase):
    def test_consistency_priority_uses_starter_and_draw_evidence(self):
        from apps.decks.services.strategic import _local_strategic_observations

        starter_card = {"ygopro_id": 101, "name": "Starter"}
        draw_card = {"ygopro_id": 102, "name": "Draw"}
        role_analysis = {
            "role_counts": {"starter": 3, "draw": 2, "interaction": 5},
            "role_assessments": [
                {"title": "Starter", "roles": ["starter", "draw"], "evidence": [starter_card]},
                {"title": "Draw", "roles": ["draw"], "evidence": [draw_card]},
            ],
            "activation_profile_counts": {"conditional": 4},
        }
        functional = {"relations": [], "relation_count": 0}
        combos = {"candidate_line_count": 0, "starter_count": 1}

        strengths, risks = _local_strategic_observations(
            [], role_analysis, functional, combos, "consistency", 0
        )

        self.assertEqual(strengths[0]["title"], "Funciones alineadas con la prioridad")
        self.assertIn("3 copias con señales de inicio", strengths[0]["detail"])
        self.assertEqual([card["ygopro_id"] for card in strengths[0]["evidence"]], [101, 102])
        self.assertEqual(len({card["ygopro_id"] for card in strengths[0]["evidence"]}), len(strengths[0]["evidence"]))
        self.assertTrue(any(item["title"] == "Descubrimiento de secuencias incompleto" for item in risks))
        self.assertTrue(any(item["title"] == "Requisitos y costes por revisar" for item in risks))

    def test_structural_dependency_is_not_described_as_functional_support(self):
        from apps.decks.services.strategic import _local_strategic_observations

        provider = {"ygopro_id": 301, "name": "Reveal"}
        consumer = {"ygopro_id": 302, "name": "Effect"}
        role_analysis = {"role_counts": {}, "role_assessments": [], "activation_profile_counts": {}}
        functional = {
            "relations": [{"provider_card": provider, "consumer_card": consumer, "classification": "dependency"}],
            "relation_count": 1,
        }

        strengths, _ = _local_strategic_observations(
            [], role_analysis, functional, {"candidate_line_count": 0, "starter_count": 0}, "balanced", 0
        )

        titles = [item["title"] for item in strengths]
        self.assertNotIn("Apoyo funcional entre cartas", titles)
        dependency = next(item for item in strengths if item["title"] == "Requisitos estructurales aprovechables")
        self.assertEqual([card["ygopro_id"] for card in dependency["evidence"]], [301, 302])

    def test_functional_support_is_reported_with_both_cards_as_evidence(self):
        from apps.decks.services.strategic import _local_strategic_observations

        provider = {"ygopro_id": 201, "name": "Provider"}
        consumer = {"ygopro_id": 202, "name": "Consumer"}
        role_analysis = {
            "role_counts": {"starter": 1},
            "role_assessments": [],
            "activation_profile_counts": {},
        }
        functional = {
            "relations": [{"provider_card": provider, "consumer_card": consumer, "classification": "support"}],
            "relation_count": 1,
        }

        strengths, _ = _local_strategic_observations(
            [], role_analysis, functional, {"candidate_line_count": 0, "starter_count": 0}, "balanced", 0
        )

        support = next(item for item in strengths if item["title"] == "Apoyo funcional entre cartas")
        self.assertEqual([card["ygopro_id"] for card in support["evidence"]], [201, 202])
        self.assertIn("Se observó 1 relación de apoyo", support["detail"])


class StrategicRouteAnalysisTests(SimpleTestCase):
    def make_card(self, card_id, name, race="Machine", level=4, card_type="Effect Monster", description="", category="monster"):
        return SimpleNamespace(
            ygopro_id=card_id, pk=card_id, name=name, description=description,
            card_type=card_type, category=category, attribute="EARTH", race=race,
            level=level, atk=1000, def_value=1000, archetype="",
            image_url="", image_small_url="", is_extra_deck=category == "extra",
        )

    def line(self, card, section="main", quantity=1):
        return SimpleNamespace(card=card, section=section, quantity=quantity)

    def test_urgent_schedule_number_27_route_requires_bodies_and_rank_10_target(self):
        urgent = self.make_card(
            9001, "Urgent Schedule", description=(
                "Special Summon 2 Machine monsters with different Levels "
                "(1 Level 4 or lower and 1 Level 5 or higher) from your Deck "
                "in Defense Position, but negate their effects."
            )
        )
        level4a = self.make_card(9002, "Ancient Gear Wyvern")
        level4b = self.make_card(9003, "Additional Level 4 Body", race="Warrior", level=4)
        level10 = self.make_card(9004, "Super Express Big Train", level=10)
        number27 = self.make_card(
            9005, "Number 27: Dreadnought Dreadnoid", level=4,
            card_type="XYZ Monster",
            description=(
                "If this card destroys an opponent's monster by battle and sends it to the GY: "
                "You can detach 1 material from this card; Special Summon 1 Machine Xyz Monster "
                "from your Extra Deck whose Rank is 10 or higher, using this card you control as material."
            ),
            category="monster",
        )
        rank10 = self.make_card(
            9006, "Superdreadnought Rail Cannon Gustav Max", level=10,
            card_type="XYZ Monster", category="monster"
        )
        lines = [
            self.line(urgent), self.line(level4a), self.line(level4b), self.line(level10),
            self.line(number27, "extra"), self.line(rank10, "extra"),
        ]
        result = analyze_strategic_routes(lines)
        self.assertEqual(result["route_count"], 1)
        self.assertEqual(result["routes"][0]["id"], "urgent_schedule_number27_rank10")
        self.assertIn("Number 27", result["routes"][0]["title"])

    def test_clockwork_night_is_reported_as_type_and_attack_modifier(self):
        clockwork = self.make_card(
            9010, "Clockwork Night",
            card_type="Spell Card", category="spell",
            description=(
                "All monsters on the field become Machine monsters. "
                "All Machine monsters you control gain 500 ATK/DEF, "
                "also all monsters your opponent controls lose 500 ATK/DEF."
            ),
        )
        gear = self.make_card(9011, "Ancient Gear Golem")
        result = analyze_strategic_routes([self.line(clockwork), self.line(gear)])
        self.assertEqual(result["type_conversion_count"], 1)
        effects = result["type_conversion_synergies"][0]["effects_detected"]
        self.assertTrue(effects["converts_field_monsters_to_machine"])
        self.assertTrue(effects["your_machine_monsters_gain_500_atk"])
        self.assertTrue(effects["opponent_monsters_lose_500_atk"])

    def test_urgent_schedule_route_is_not_claimed_without_second_level4_body(self):
        urgent = self.make_card(
            9020, "Urgent Schedule", description=(
                "Special Summon 2 Machine monsters with different Levels "
                "(1 Level 4 or lower and 1 Level 5 or higher) from your Deck."
            )
        )
        level4 = self.make_card(9021, "Level Four Machine")
        high = self.make_card(9022, "Level Ten Machine", level=10)
        number27 = self.make_card(
            9023, "Number 27: Dreadnought Dreadnoid", card_type="XYZ Monster",
            description=(
                "If this card destroys an opponent's monster by battle and sends it to the GY: "
                "You can detach 1 material from this card; Special Summon 1 Machine Xyz Monster "
                "from your Extra Deck whose Rank is 10 or higher, using this card you control as material."
            )
        )
        rank10 = self.make_card(9024, "Rank Ten Machine", level=10, card_type="XYZ Monster")
        result = analyze_strategic_routes([
            self.line(urgent), self.line(level4), self.line(high),
            self.line(number27, "extra"), self.line(rank10, "extra"),
        ])
        self.assertEqual(result["route_count"], 0)

