from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from apps.decks.services.tactical_research import (
    build_tactical_query_plan,
    provider_status,
    run_tactical_research,
)


class TacticalResearchTests(SimpleTestCase):
    def line(self, name, archetype="", section="main", quantity=1):
        card = SimpleNamespace(name=name, archetype=archetype)
        return SimpleNamespace(card=card, section=section, quantity=quantity)

    def test_query_plan_uses_deck_engines_and_card_names(self):
        lines = [
            self.line("Ancient Gear Wyvern", "Ancient Gear", quantity=3),
            self.line("Ancient Gear Dark Golem", "Ancient Gear", quantity=2),
            self.line("Super Express Bullet Train", "Train"),
        ]
        plan = build_tactical_query_plan(lines, "genesys")
        self.assertEqual(plan["format"], "genesys")
        self.assertIn("Ancient Gear", plan["engines"])
        self.assertTrue(any(item["source"] == "youtube" for item in plan["queries"]))
        self.assertTrue(any("site:reddit.com" in item["query"] for item in plan["queries"]))
        self.assertTrue(any("site:facebook.com" in item["query"] for item in plan["queries"]))

    def test_unrecognised_deck_returns_empty_query_plan(self):
        plan = build_tactical_query_plan([self.line("Unknown", section="side")])
        self.assertEqual(plan["queries"], [])
        self.assertTrue(plan["limitations"])

    @override_settings(TACTICAL_BRAVE_SEARCH_API_KEY="", TACTICAL_YOUTUBE_API_KEY="")
    def test_no_credentials_returns_query_plan_without_fake_results(self):
        result = run_tactical_research([self.line("Ancient Gear Wyvern", "Ancient Gear")])
        self.assertEqual(result["status"], "query_plan_ready")
        self.assertEqual(result["results"], [])
        self.assertEqual(result["source_status"]["youtube"], "not_configured")
        self.assertEqual(result["source_status"]["reddit"], "not_configured")

    @override_settings(TACTICAL_BRAVE_SEARCH_API_KEY="test-key", TACTICAL_YOUTUBE_API_KEY="")
    @patch("apps.decks.services.tactical_research.requests.get")
    def test_brave_results_keep_url_query_and_platform_provenance(self, mocked_get):
        mocked_get.return_value.raise_for_status.return_value = None
        mocked_get.return_value.json.return_value = {
            "web": {"results": [{
                "title": "Ancient Gear combo guide",
                "url": "https://example.com/guide",
                "description": "A community combo discussion",
                "profile": {"long_name": "Example forum"},
            }]}
        }
        result = run_tactical_research(
            [self.line("Ancient Gear Wyvern", "Ancient Gear")],
            sources=["forums"],
        )
        self.assertEqual(result["result_count"], 1)
        self.assertEqual(result["results"][0]["source"], "forums")
        self.assertIn("Yu-Gi-Oh forum", result["results"][0]["query"])
        self.assertEqual(result["results"][0]["validation_status"], "pending")

    @override_settings(TACTICAL_BRAVE_SEARCH_API_KEY="", TACTICAL_YOUTUBE_API_KEY="youtube-key")
    @patch("apps.decks.services.tactical_research.requests.get")
    def test_youtube_results_are_normalised_without_claiming_validation(self, mocked_get):
        mocked_get.return_value.raise_for_status.return_value = None
        mocked_get.return_value.json.return_value = {"items": [{
            "id": {"videoId": "abc123"},
            "snippet": {
                "title": "Ancient Gear combo",
                "description": "Video description",
                "channelTitle": "Duelist",
                "publishedAt": "2026-01-01T00:00:00Z",
            },
        }]}
        result = run_tactical_research(
            [self.line("Ancient Gear Wyvern", "Ancient Gear")],
            sources=["youtube"],
        )
        self.assertEqual(result["results"][0]["url"], "https://www.youtube.com/watch?v=abc123")
        self.assertEqual(result["results"][0]["author"], "Duelist")
        self.assertEqual(result["results"][0]["validation_status"], "pending")
