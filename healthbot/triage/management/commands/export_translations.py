import json

from django.core.management.base import BaseCommand

from triage.langpack import export_language_template


class Command(BaseCommand):
    help = "Write a translation template for a language code (e.g. hi). A translator fills it in, then use import_translations."

    def add_arguments(self, parser):
        parser.add_argument("code")
        parser.add_argument("--out", help="output file (default: <code>.json)")

    def handle(self, *args, **opts):
        out = opts["out"] or f"{opts['code']}.json"
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(export_language_template(opts["code"]), fh, indent=2, ensure_ascii=False)
        self.stdout.write(self.style.SUCCESS(f"Wrote {out}. Fill in name, native_name and the empty values, then run: "
                                             f"python manage.py import_translations {out}"))
