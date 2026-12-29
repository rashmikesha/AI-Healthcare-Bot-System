import json
from django.core.management.base import BaseCommand
from django.db import transaction

from triage.langpack import ENTRY_FIELDS, OPTIONAL_FIELDS
from triage.models import (
    KeywordMapping,
    KnowledgeEntry,
    KnowledgeEntryTranslation,
    LabelledTestCase,
    Language,
    RedFlagRule,
    RedFlagRuleTranslation,
    UiText,
)
from triage.nlp.loader import DATA, load


def bulk_import_language_pack(data):
    code = data["code"]
    lang, _ = Language.objects.update_or_create(
        code=code,
        defaults={
            "name": data.get("name", code),
            "native_name": data.get("native_name", code),
            "is_rtl": data.get("is_rtl", False),
            "is_active": data.get("is_active", True),
            "sort_order": data.get("sort_order", 50),
        },
    )
    counts = {"ui": 0, "entries": 0, "red_flags": 0, "mappings": 0}

    # 1. UiText
    ui_items = {
        k: v for k, v in (data.get("ui") or {}).items() if v and v.strip()
    }
    if ui_items:
        existing_ui = {
            obj.key: obj for obj in UiText.objects.filter(language=lang)
        }
        to_create, to_update = [], []
        for key, text in ui_items.items():
            if key in existing_ui:
                obj = existing_ui[key]
                if obj.text != text:
                    obj.text = text
                    to_update.append(obj)
            else:
                to_create.append(UiText(language=lang, key=key, text=text))
            counts["ui"] += 1
        if to_create:
            UiText.objects.bulk_create(to_create, batch_size=500, ignore_conflicts=True)
        if to_update:
            UiText.objects.bulk_update(to_update, ["text"], batch_size=500)

    # 2. KnowledgeEntryTranslation
    entries_data = data.get("entries") or {}
    if entries_data:
        entries_by_title = {
            e.title: e for e in KnowledgeEntry.objects.filter(title__in=entries_data.keys())
        }
        existing_tr = {
            tr.entry_id: tr
            for tr in KnowledgeEntryTranslation.objects.filter(
                language=lang, entry_id__in=[e.id for e in entries_by_title.values()]
            )
        }
        tr_fields = list(ENTRY_FIELDS) + list(OPTIONAL_FIELDS)
        to_create, to_update = [], []
        for title, f in entries_data.items():
            entry = entries_by_title.get(title)
            if entry and all((f.get(k) or "").strip() for k in ENTRY_FIELDS):
                values = {k: f[k] for k in ENTRY_FIELDS}
                values.update({k: f.get(k) or "" for k in OPTIONAL_FIELDS})
                if entry.id in existing_tr:
                    obj = existing_tr[entry.id]
                    for k, v in values.items():
                        setattr(obj, k, v)
                    to_update.append(obj)
                else:
                    to_create.append(
                        KnowledgeEntryTranslation(entry=entry, language=lang, **values)
                    )
                counts["entries"] += 1
        if to_create:
            KnowledgeEntryTranslation.objects.bulk_create(to_create, batch_size=200)
        if to_update:
            KnowledgeEntryTranslation.objects.bulk_update(to_update, tr_fields, batch_size=200)

    # 3. RedFlagRuleTranslation
    flags_data = data.get("red_flags") or {}
    if flags_data:
        rules_by_name = {
            r.name: r for r in RedFlagRule.objects.filter(name__in=flags_data.keys())
        }
        existing_rf = {
            tr.rule_id: tr
            for tr in RedFlagRuleTranslation.objects.filter(
                language=lang, rule_id__in=[r.id for r in rules_by_name.values()]
            )
        }
        to_create, to_update = [], []
        for name, message in flags_data.items():
            rule = rules_by_name.get(name)
            if rule and (message or "").strip():
                if rule.id in existing_rf:
                    obj = existing_rf[rule.id]
                    if obj.message != message:
                        obj.message = message
                        to_update.append(obj)
                else:
                    to_create.append(
                        RedFlagRuleTranslation(rule=rule, language=lang, message=message)
                    )
                counts["red_flags"] += 1
        if to_create:
            RedFlagRuleTranslation.objects.bulk_create(to_create, batch_size=200)
        if to_update:
            RedFlagRuleTranslation.objects.bulk_update(to_update, ["message"], batch_size=200)

    # 4. KeywordMapping (native)
    mappings_data = [
        m for m in (data.get("mappings") or []) if m.get("term") and m.get("english")
    ]
    if mappings_data:
        terms = [m["term"] for m in mappings_data]
        existing_km = {
            obj.term: obj for obj in KeywordMapping.objects.filter(term__in=terms)
        }
        to_create, to_update = [], []
        for m in mappings_data:
            term = m["term"]
            if term in existing_km:
                obj = existing_km[term]
                obj.english = m["english"]
                obj.kind = "native"
                obj.language = code
                to_update.append(obj)
            else:
                to_create.append(
                    KeywordMapping(
                        term=term, english=m["english"], kind="native", language=code
                    )
                )
            counts["mappings"] += 1
        if to_create:
            KeywordMapping.objects.bulk_create(to_create, batch_size=500, ignore_conflicts=True)
        if to_update:
            KeywordMapping.objects.bulk_update(
                to_update, ["english", "kind", "language"], batch_size=500
            )

    return lang, counts


class Command(BaseCommand):
    help = "Load the starter knowledge base, Singlish mappings, red-flag rules and labelled test cases."

    def handle(self, *args, **opts):
        with transaction.atomic():
            # 1. KnowledgeEntry
            entries = load("knowledge_base.json")
            existing_entries = {e.title: e for e in KnowledgeEntry.objects.all()}
            to_create_entries, to_update_entries = [], []
            entry_fields = set()
            for e in entries:
                title = e["title"]
                defaults = {k: v for k, v in e.items() if k != "title"}
                entry_fields.update(defaults.keys())
                if title in existing_entries:
                    obj = existing_entries[title]
                    for k, v in defaults.items():
                        setattr(obj, k, v)
                    to_update_entries.append(obj)
                else:
                    to_create_entries.append(KnowledgeEntry(title=title, **defaults))
            if to_create_entries:
                KnowledgeEntry.objects.bulk_create(to_create_entries, batch_size=200)
            if to_update_entries and entry_fields:
                KnowledgeEntry.objects.bulk_update(
                    to_update_entries, sorted(entry_fields), batch_size=200
                )

            # 2. KeywordMapping
            mappings = load("keyword_mappings.json")
            existing_mappings = {m.term: m for m in KeywordMapping.objects.all()}
            to_create_mappings, to_update_mappings = [], []
            for m in mappings:
                term = m["term"]
                if term in existing_mappings:
                    obj = existing_mappings[term]
                    obj.english = m["english"]
                    obj.kind = m["kind"]
                    to_update_mappings.append(obj)
                else:
                    to_create_mappings.append(
                        KeywordMapping(term=term, english=m["english"], kind=m["kind"])
                    )
            if to_create_mappings:
                KeywordMapping.objects.bulk_create(
                    to_create_mappings, batch_size=500, ignore_conflicts=True
                )
            if to_update_mappings:
                KeywordMapping.objects.bulk_update(
                    to_update_mappings, ["english", "kind"], batch_size=500
                )

            # 3. RedFlagRule
            entry_by_title = {e.title: e for e in KnowledgeEntry.objects.all()}
            rules = load("red_flags.json")
            existing_rules = {r.name: r for r in RedFlagRule.objects.all()}
            to_create_rules, to_update_rules = [], []
            for r in rules:
                topic = entry_by_title.get(r.get("topic", ""))
                if r["name"] in existing_rules:
                    obj = existing_rules[r["name"]]
                    obj.patterns = r["patterns"]
                    obj.message = r["message"]
                    obj.topic = topic
                    to_update_rules.append(obj)
                else:
                    to_create_rules.append(
                        RedFlagRule(
                            name=r["name"],
                            patterns=r["patterns"],
                            message=r["message"],
                            topic=topic,
                        )
                    )
            if to_create_rules:
                RedFlagRule.objects.bulk_create(to_create_rules, batch_size=200)
            if to_update_rules:
                RedFlagRule.objects.bulk_update(
                    to_update_rules, ["patterns", "message", "topic"], batch_size=200
                )

            # 4. LabelledTestCase
            if not LabelledTestCase.objects.exists():
                LabelledTestCase.objects.bulk_create(
                    [LabelledTestCase(**c) for c in load("test_cases.json")],
                    batch_size=500,
                )

            # 5. Language + packs
            Language.objects.update_or_create(
                code="en",
                defaults={"name": "English", "native_name": "English", "sort_order": 10},
            )
            for f in sorted(DATA.glob("lang_*.json")):
                lang, counts = bulk_import_language_pack(json.loads(f.read_text(encoding="utf-8")))
                self.stdout.write(f"Language {lang.code}: {counts}")

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {KnowledgeEntry.objects.count()} entries, {KeywordMapping.objects.count()} mappings, "
                f"{RedFlagRule.objects.count()} red-flag rules, {LabelledTestCase.objects.count()} test cases."
            )
        )