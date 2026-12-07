from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.decks.services.intelligence import analyze_card_relationships


class ArchetypeSelectorSemanticsTests(SimpleTestCase):
    def make_card(self, card_id, name, description="", archetype="", category="monster", card_type="Effect Monster"):
        return SimpleNamespace(
            ygopro_id=card_id,
            pk=card_id,
            name=name,
            description=description,
            card_type=card_type,
            category=category,
            attribute="",
            race="",
            level=None,
            atk=None,
            def_value=None,
            archetype=archetype,
            image_url="",
            image_small_url="",
            is_extra_deck=False,
        )

    def analyze(self, *cards):
        return analyze_card_relationships([
            SimpleNamespace(card=card, section="main", quantity=1)
            for card in cards
        ])

    def test_archetype_search_links_only_explicit_monster_selector(self):
        source = self.make_card(
            9901,
            "Archetype Searcher",
            'Add 1 "Ancient Gear" monster from your Deck to your hand.',
            category="spell",
            card_type="Spell Card",
        )
        monster = self.make_card(9902, "Ancient Gear Golem", archetype="Ancient Gear")
        spell = self.make_card(
            9903, "Ancient Gear Fortress", archetype="Ancient Gear",
            category="spell", card_type="Spell Card",
        )

        result = self.analyze(source, monster, spell)

        self.assertEqual(result["relationship_count"], 1)
        relation = result["relationships"][0]
        self.assertEqual(relation["target"]["name"], "Ancient Gear Golem")
        self.assertEqual(relation["reference_kind"], "archetype")
        self.assertEqual(relation["relation_types"], ["searches"])

    def test_archetype_used_as_fusion_material_is_not_treated_as_summon_target(self):
        source = self.make_card(
            9911,
            "Ancient Gear Fusion Boss",
            'You can Special Summon this card from your Extra Deck by using 3 "Ancient Gear" monsters you control as material.',
            archetype="Ancient Gear",
            category="monster",
            card_type="Fusion Monster",
        )
        material_a = self.make_card(9912, "Ancient Gear Golem", archetype="Ancient Gear")
        material_b = self.make_card(9913, "Ancient Gear Wyvern", archetype="Ancient Gear")

        result = self.analyze(source, material_a, material_b)

        self.assertEqual(result["relationship_count"], 0)
        self.assertEqual(result["relationships"], [])

    def test_archetype_mention_without_card_category_is_not_expanded(self):
        source = self.make_card(
            9921,
            "Vague Searcher",
            'Add 1 "Ancient Gear" card from your Deck to your hand.',
            category="spell",
            card_type="Spell Card",
        )
        target = self.make_card(9922, "Ancient Gear Golem", archetype="Ancient Gear")

        result = self.analyze(source, target)

        self.assertEqual(result["relationship_count"], 0)
