"""Bridges the Django database and the pure-Python NLP engine."""
import os
import threading

from django.db import DatabaseError
from django.db.models import Count, Max

from .models import EvaluationRun, KeywordMapping, KnowledgeEntry, LabelledTestCase, RedFlagRule
from .nlp.engine import TriageEngine
from .nlp.evaluation import evaluate

_lock = threading.Lock()
_cache = {"engine": None, "fingerprint": None}


def _fingerprint():
    """Cheap change detector (row counts + newest update) so admin edits take effect in every
    worker process without restarting the server."""
    parts = []
    for model in (KnowledgeEntry, KeywordMapping, RedFlagRule):
        agg = model.objects.aggregate(n=Count("id"), last=Max("updated_at"))
        parts.append((agg["n"], agg["last"]))
    return tuple(parts)


def _build():
    entries = list(KnowledgeEntry.objects.filter(is_active=True).values(
        "id", "title", "urgency", "keywords", "summary", "guidance", "seek_care", "level_explanation", "source_note",
        "clinician_reviewed"))
    mappings = list(KeywordMapping.objects.filter(is_active=True).values("term", "english", "kind"))
    rules = list(RedFlagRule.objects.filter(is_active=True).values("name", "patterns", "message"))
    return TriageEngine(entries, mappings, rules)


def _fallback_engine():
    """Stateless fallback when the database is unavailable (e.g., unmigrated serverless /tmp)."""
    try:
        return TriageEngine([], [], [])
    except TypeError:
        return TriageEngine()


def get_engine():
    if os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"):
        with _lock:
            if _cache["engine"] is None:
                try:
                    fp = _fingerprint()
                    _cache["engine"], _cache["fingerprint"] = _build(), fp
                except DatabaseError:
                    _cache["engine"] = _fallback_engine()
            return _cache["engine"]

    try:
        fp = _fingerprint()
    except DatabaseError:
        with _lock:
            if _cache["engine"] is None:
                _cache["engine"] = _fallback_engine()
            return _cache["engine"]

    with _lock:
        if _cache["engine"] is None or _cache["fingerprint"] != fp:
            try:
                _cache["engine"], _cache["fingerprint"] = _build(), fp
            except DatabaseError:
                if _cache["engine"] is None:
                    _cache["engine"] = _fallback_engine()
        return _cache["engine"]


def run_evaluation():
    """Runs the current engine over every LabelledTestCase and stores the report."""
    cases = list(LabelledTestCase.objects.values("query_text", "expected_urgency", "expected_topic"))
    report = evaluate(get_engine(), cases)
    return EvaluationRun.objects.create(total=report["total"], correct=report["correct"],
                                        accuracy=report["accuracy"], high_recall=report["high_recall"], report=report)