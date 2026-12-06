from django.core.management.base import BaseCommand, CommandError

from apps.cards.services.ygoprodeck import YGOProError, sync_cards


class Command(BaseCommand):
    help = "Download card data from YGOPRODeck (cached locally) and upsert into the DB."

    def add_arguments(self, parser):
        parser.add_argument("--genesys-version", help="Also store Genesys points from the API under this version label (e.g. 2026-08)")
        parser.add_argument("--activate", action="store_true", help="Make the stored point list the active one")
        parser.add_argument("--force", action="store_true", help="Ignore the local cache")

    def handle(self, *args, **o):
        try:
            result = sync_cards(genesys_version=o["genesys_version"], force=o["force"], activate=o["activate"])
        except YGOProError as exc:
            raise CommandError(str(exc))
        self.stdout.write(self.style.SUCCESS(str(result)))
        if o["genesys_version"]:
            point_list = result["point_list"]
            if point_list.get("status") == "skipped":
                self.stdout.write(self.style.WARNING(point_list["warning"]))
            else:
                self.stdout.write("Reminder: verify this list against the official Konami list before relying on it.")
