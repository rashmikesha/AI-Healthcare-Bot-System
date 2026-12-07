from django.core.management.base import BaseCommand

from triage.models import KeywordMapping, KnowledgeEntry, LabelledTestCase, RedFlagRule
import json

from triage.langpack import import_language_pack
from triage.models import Language
from triage.nlp.loader import DATA, load


class Command(BaseCommand):
    help = "Load the starter knowledge base, Singlish mappings, red-flag rules and labelled test cases."

    def handle(self, *args, **opts):
        for e in load("knowledge_base.json"):
            KnowledgeEntry.objects.update_or_create(title=e["title"], defaults={k: v for k, v in e.items() if k != "title"})
        for m in load("keyword_mappings.json"):
            KeywordMapping.objects.update_or_create(term=m["term"], defaults={"english": m["english"], "kind": m["kind"]})
        for r in load("red_flags.json"):
            RedFlagRule.objects.update_or_create(name=r["name"], defaults={
                "patterns": r["patterns"], "message": r["message"],
                "topic": KnowledgeEntry.objects.filter(title=r.get("topic", "")).first()})
        if not LabelledTestCase.objects.exists():
            LabelledTestCase.objects.bulk_create([LabelledTestCase(**c) for c in load("test_cases.json")])
        Language.objects.update_or_create(code="en", defaults={"name": "English", "native_name": "English", "sort_order": 10})
        for f in sorted(DATA.glob("lang_*.json")):
            lang, counts = import_language_pack(json.loads(f.read_text(encoding="utf-8")))
            self.stdout.write(f"Language {lang.code}: {counts}")
        self.stdout.write(self.style.SUCCESS(
            f"Seeded {KnowledgeEntry.objects.count()} entries, {KeywordMapping.objects.count()} mappings, "
            f"{RedFlagRule.objects.count()} red-flag rules, {LabelledTestCase.objects.count()} test cases."))
