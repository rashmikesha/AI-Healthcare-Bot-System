"""Import / export of language packs (one JSON file per language)."""
import json

from .i18n import english
from .models import (KeywordMapping, KnowledgeEntry, KnowledgeEntryTranslation, Language, RedFlagRule,
                     RedFlagRuleTranslation, UiText)

ENTRY_FIELDS = ("title", "summary", "guidance", "seek_care")   # required
OPTIONAL_FIELDS = ("level_explanation",)


def import_language_pack(data):
    code = data["code"]
    lang, _ = Language.objects.update_or_create(code=code, defaults={
        "name": data.get("name", code), "native_name": data.get("native_name", code),
        "is_rtl": data.get("is_rtl", False), "is_active": data.get("is_active", True),
        "sort_order": data.get("sort_order", 50)})
    counts = {"ui": 0, "entries": 0, "red_flags": 0, "mappings": 0}
    for key, text in (data.get("ui") or {}).items():
        if text and text.strip():
            UiText.objects.update_or_create(language=lang, key=key, defaults={"text": text})
            counts["ui"] += 1
    for title, f in (data.get("entries") or {}).items():
        entry = KnowledgeEntry.objects.filter(title=title).first()
        if entry and all((f.get(k) or "").strip() for k in ENTRY_FIELDS):
            defaults = {k: f[k] for k in ENTRY_FIELDS}
            defaults.update({k: f.get(k) or "" for k in OPTIONAL_FIELDS})
            KnowledgeEntryTranslation.objects.update_or_create(entry=entry, language=lang, defaults=defaults)
            counts["entries"] += 1
    for name, message in (data.get("red_flags") or {}).items():
        rule = RedFlagRule.objects.filter(name=name).first()
        if rule and (message or "").strip():
            RedFlagRuleTranslation.objects.update_or_create(rule=rule, language=lang, defaults={"message": message})
            counts["red_flags"] += 1
    for m in data.get("mappings") or []:
        if m.get("term") and m.get("english"):
            KeywordMapping.objects.update_or_create(term=m["term"], defaults={
                "english": m["english"], "kind": "native", "language": code})
            counts["mappings"] += 1
    return lang, counts


def export_language_template(code):
    """A fill-in-the-blanks file for a translator. '_reference' holds the English source text."""
    lang = Language.objects.filter(code=code).first()
    existing_ui = dict(UiText.objects.filter(language__code=code).values_list("key", "text"))
    entries, ref_entries = {}, {}
    for e in KnowledgeEntry.objects.filter(is_active=True):
        tr = KnowledgeEntryTranslation.objects.filter(entry=e, language__code=code).first()
        entries[e.title] = {k: (getattr(tr, k) if tr else "") for k in ENTRY_FIELDS + OPTIONAL_FIELDS}
        ref_entries[e.title] = {k: getattr(e, k) for k in ENTRY_FIELDS + OPTIONAL_FIELDS}
    flags, ref_flags = {}, {}
    for r in RedFlagRule.objects.filter(is_active=True):
        tr = RedFlagRuleTranslation.objects.filter(rule=r, language__code=code).first()
        flags[r.name] = tr.message if tr else ""
        ref_flags[r.name] = r.message
    return {
        "code": code, "name": lang.name if lang else "", "native_name": lang.native_name if lang else "",
        "is_rtl": lang.is_rtl if lang else False, "is_active": True, "sort_order": lang.sort_order if lang else 50,
        "ui": {k: existing_ui.get(k, "") for k in english()},
        "entries": entries, "red_flags": flags,
        "mappings": [{"term": "", "english": ""}],
        "_reference": {"ui": english(), "entries": ref_entries, "red_flags": ref_flags,
                       "mappings_help": "term = word as typed in this language; english = symptom in English, "
                                        "e.g. fever, headache, chest pain, stomach pain, difficulty breathing"},
    }
