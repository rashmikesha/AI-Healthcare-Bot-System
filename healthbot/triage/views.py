import json

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import places
from .i18n import active_languages, get_lang_code, strings_for
from .models import (
    EvaluationRun,
    KnowledgeEntryTranslation,
    RedFlagRule,
    RedFlagRuleTranslation,
    TriageHistory,
)
from .services import get_engine, run_evaluation
TONES = {"LOW": "low", "MODERATE": "moderate", "HIGH": "high"}


def _validate(text, agreed, ui):
    if not agreed:
        return ui["err.consent"]
    if len(text) < 3:
        return ui["err.short"]
    if len(text) > settings.MAX_SYMPTOM_CHARS:
        return ui["err.long"]
    return None


def _topic_view(e, lang):
    """One health topic as the patient sees it, in their language (English fallback is flagged)."""
    tr = None
    if lang != "en":
        tr = KnowledgeEntryTranslation.objects.filter(language__code=lang, entry_id=e["id"]).first()
    ok = bool(tr and tr.title and tr.summary and tr.guidance and tr.seek_care)
    if ok:
        return {"title": tr.title, "summary": tr.summary, "guidance": tr.guidance, "seek_care": tr.seek_care,
                "explanation": tr.level_explanation, "english_only": False}
    return {"title": e["title"], "summary": e["summary"], "guidance": e["guidance"], "seek_care": e["seek_care"],
            "explanation": e.get("level_explanation", ""), "english_only": lang != "en"}


def _payload(result, staff, lang):
    """What the chat shows. Patients get plain guidance in their language; technical details are staff-only."""
    ui = strings_for(lang)
    tone = TONES[result.urgency]

    # Which topic do we explain? If an emergency rule fired it is the reason for HIGH, so its topic comes first.
    entry = None
    flag_msgs = {}
    for f in result.red_flags:
        rule = RedFlagRule.objects.filter(name=f.rule).select_related("topic").first()
        if rule and rule.topic and entry is None:
            t = rule.topic
            entry = {"id": t.id, "title": t.title, "summary": t.summary, "guidance": t.guidance,
                     "seek_care": t.seek_care, "level_explanation": t.level_explanation, "urgency": t.urgency}
        if lang != "en":
            ft = RedFlagRuleTranslation.objects.filter(language__code=lang, rule__name=f.rule).first()
            if ft and ft.message:
                flag_msgs[f.rule] = ft.message
    if entry is None and not result.override and result.matches:
        entry = result.matches[0].entry

    top = _topic_view(entry, lang) if entry else None
    # The coloured band explains THIS condition; the generic level sentence is only the fallback.
    meaning = (top["explanation"] if top and top["explanation"] else "") or ui[f"level.{tone}.meaning"]
    data = {
        "urgency": result.urgency, "tone": tone,
        "label": ui[f"level.{tone}.label"], "headline": ui[f"level.{tone}.headline"],
        "meaning": meaning, "action": ui[f"level.{tone}.action"],
        "low_confidence": result.low_confidence,
        "red_flags": [{"rule": f.rule, "message": flag_msgs.get(f.rule, f.message)} for f in result.red_flags],
        "top": top,
        "default_facility": "hospital" if result.urgency in ("HIGH", "MODERATE") else "pharmacy",
    }
    if staff:
        data["debug"] = {"normalised": result.normalised, "applied": result.applied, "reasons": result.reasons,
                         "matches": [{"title": m.entry["title"], "pct": round(m.score * 100), "terms": m.matched_terms}
                                     for m in result.matches]}
    return data


@require_GET
def landing(request):
    """Front page: what the site does, how it works, and the way in."""
    return render(request, "triage/landing.html", {"wrap_class": "max-w-5xl"})


@require_GET
def chat_page(request):
    return render(request, "triage/chat.html", {"max_chars": settings.MAX_SYMPTOM_CHARS})


@require_POST
def set_language(request):
    code = request.POST.get("language", "")
    if code in {l.code for l in active_languages()} | {"en"}:
        request.session["lang"] = code
    nxt = request.POST.get("next") or "/"
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        nxt = "/"
    return redirect(nxt)


@require_POST
def api_chat(request):
    """Chat endpoint. Analyses symptoms and saves history for authenticated users."""
    lang = get_lang_code(request)
    ui = strings_for(lang)
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"error": ui["err.invalid"]}, status=400)
    text = str(data.get("message") or "").strip()
    error = _validate(text, bool(data.get("agree")), ui)
    if error:
        return JsonResponse({"error": error}, status=400)

    result = get_engine().analyze(text)
    payload = _payload(result, request.user.is_staff, lang)

    if request.user.is_authenticated:
        top_title = ((payload.get("top") or {}).get("title") or "")[:150]
        TriageHistory.objects.create(
            user=request.user,
            query_text=text,
            matched_topic=top_title,
            urgency=result.urgency,
            language_code=lang,
        )

    return JsonResponse(payload)

@require_GET
def find_care(request):
    return render(request, "triage/find_care.html", {"default_facility": "hospital"})


@require_GET
def safety(request):
    return render(request, "triage/safety.html")


@require_GET
def api_facilities(request):
    lang = get_lang_code(request)
    ui = strings_for(lang)
    kind = request.GET.get("type", "hospital")
    area = (request.GET.get("area") or "").strip()[:100]
    lat = lng = None
    try:
        if request.GET.get("lat") and request.GET.get("lng"):
            lat, lng = float(request.GET["lat"]), float(request.GET["lng"])
            if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                raise ValueError
    except ValueError:
        return JsonResponse({"error": ui["err.coords"]}, status=400)
    try:
        radius_m = int(min(max(float(request.GET.get("radius", "5")), 0.5), 50) * 1000)
    except ValueError:
        radius_m = 5000
    if lat is None and not area:
        return JsonResponse({"error": ui["err.share_location"]}, status=400)
    fallback = places.maps_fallback_url(kind, lat, lng, area) if kind in places.QUERY else ""
    try:
        data = places.search_facilities(kind, lat, lng, area, radius_m=radius_m, language=lang)
    except places.PlacesError as exc:
        return JsonResponse({"error": ui.get(str(exc), ui["err.search_unavailable"]), "fallback_url": fallback}, status=502)
    data["fallback_url"] = fallback
    return JsonResponse(data)


@staff_member_required
@require_http_methods(["GET", "POST"])
def evaluation(request):
    if request.method == "POST":
        run_evaluation()
        return redirect("triage:evaluation")
    latest = EvaluationRun.objects.first()
    matrix = None
    if latest:
        labels = ["LOW", "MODERATE", "HIGH"]
        conf = latest.report["confusion"]
        matrix = [{"label": e, "cells": [conf[e][p] for p in labels]} for e in labels]
    return render(request, "triage/evaluation.html", {
        "latest": latest, "matrix": matrix, "history": EvaluationRun.objects.all()[:10],
        "per_class": latest.report["per_class"] if latest else None,
    })

def register_view(request):
    if request.user.is_authenticated:
        return redirect("triage:chat")
    form = UserCreationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("triage:chat")
    return render(request, "triage/register.html", {"form": form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect("triage:chat")
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect("triage:chat")
    return render(request, "triage/login.html", {"form": form})


def logout_view(request):
    logout(request)
    return redirect("triage:home")


@login_required(login_url="triage:login")
def history_view(request):
    items = TriageHistory.objects.filter(user=request.user)[:30]
    return render(request, "triage/history.html", {"items": items})

