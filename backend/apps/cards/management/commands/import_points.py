from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.cards.services.points import import_points, parse_points_text


class Command(BaseCommand):
    help = "Import a Genesys point list from a CSV/TSV/JSON/markdown-table file (e.g. copied from the official Konami page)."

    def add_arguments(self, parser):
        parser.add_argument("file")
        parser.add_argument("--list-version", required=True, help="Version label, e.g. 2026-08")
        parser.add_argument("--source", default="official Konami Genesys list")
        parser.add_argument("--effective-date", help="YYYY-MM-DD")
        parser.add_argument("--unlisted-zero", action="store_true",
                            help="Declare the list complete: unlisted cards cost 0. Only use for a full official list.")
        parser.add_argument("--activate", action="store_true")
        parser.add_argument("--strict", action="store_true", help="Abort if any row cannot be matched to a card")

    def handle(self, *args, **o):
        try:
            text = Path(o["file"]).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise CommandError(f"Could not read point-list file: {exc}") from exc
        try:
            rows = parse_points_text(text)
        except (ValueError, TypeError) as exc:
            raise CommandError(f"Invalid point-list file: {exc}") from exc
        if not rows:
            raise CommandError("No (name, points) rows found in file.")
        if o["strict"]:
            from apps.cards.services.matcher import CardIndex
            idx = CardIndex()
            bad = [n for n, _ in rows if idx.match(n).status != "exact"]
            if bad:
                raise CommandError(f"{len(bad)} unmatched names, e.g. {bad[:5]}")
        try:
            effective_date = date.fromisoformat(o["effective_date"]) if o["effective_date"] else None
        except ValueError as exc:
            raise CommandError("--effective-date must use YYYY-MM-DD.") from exc
        report = import_points(
            rows, version=o["list_version"], source=o["source"],
            effective_date=effective_date,
            unlisted_cards_cost_zero=o["unlisted_zero"], activate=o["activate"],
        )
        self.stdout.write(self.style.SUCCESS(f"point list #{report.point_list_id}: {report.matched} matched, {len(report.unmatched)} unmatched"))
        for u in report.unmatched[:50]:
            self.stdout.write(f"  UNMATCHED {u['name']!r} ({u['points']}) suggestions={u['suggestions']}")
