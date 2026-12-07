"""Language support. English text lives in data/ui_en.json; every other language is stored in the
database (Language + UiText + entry translations) so new languages can be added without touching code."""
import json
import pathlib

from django.db import DatabaseError
from django.db.models import Count, Max

DATA = pathlib.Path(__file__).resolve().parent / "data"
_EN = json.loads((DATA / "ui_en.json").read_text(encoding="utf-8"))
_cache = {}   # code -> (fingerprint, strings)


def english():
    return _EN


def active_languages():
    from .models import Language
    try:
        return list(Language.objects.filter(is_active=True))
    except DatabaseError:
        return []


def strings_for(code):
    """All interface strings for a language; anything not translated falls back to English."""
    if not code or code == "en":
        return _EN
    from .models import UiText
    try:
        agg = UiText.objects.filter(language__code=code).aggregate(n=Count("id"), last=Max("updated_at"))
        fp = (agg["n"], agg["last"])
        hit = _cache.get(code)
        if hit and hit[0] == fp:
            return hit[1]
        rows = dict(UiText.objects.filter(language__code=code).exclude(text="").values_list("key", "text"))
    except DatabaseError:
        return _EN
    merged = {**_EN, **rows}
    _cache[code] = (fp, merged)
    return merged


def get_lang_code(request):
    """Session choice first, then the browser's Accept-Language, then English."""
    valid = {l.code for l in active_languages()} | {"en"}
    code = request.session.get("lang")
    if code in valid:
        return code
    for part in request.META.get("HTTP_ACCEPT_LANGUAGE", "").split(","):
        c = part.split(";")[0].strip().lower().split("-")[0]
        if c in valid:
            return c
    return "en"
