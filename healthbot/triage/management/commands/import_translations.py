import json

from django.core.management.base import BaseCommand

from triage.langpack import import_language_pack


class Command(BaseCommand):
    help = "Import a language pack JSON file. Creates the language if it does not exist; empty values are skipped."

    def add_arguments(self, parser):
        parser.add_argument("path")

    def handle(self, *args, **opts):
        with open(opts["path"], encoding="utf-8") as fh:
            lang, counts = import_language_pack(json.load(fh))
        self.stdout.write(self.style.SUCCESS(f"Imported {lang.native_name} ({lang.code}): {counts}"))
