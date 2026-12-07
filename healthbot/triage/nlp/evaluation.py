"""Accuracy evaluation over labelled test cases (pure Python, no Django)."""
from .engine import URGENCY_ORDER

LABELS = ["LOW", "MODERATE", "HIGH"]


def evaluate(engine, cases):
    """cases: dicts {query_text, expected_urgency, expected_topic?}. Returns a JSON-serialisable report."""
    confusion = {e: {p: 0 for p in LABELS} for e in LABELS}
    failures, correct, topic_total, topic_hit = [], 0, 0, 0
    under = over = 0
    for c in cases:
        a = engine.analyze(c["query_text"])
        exp, pred = c["expected_urgency"], a.urgency
        confusion[exp][pred] += 1
        ok = exp == pred
        correct += ok
        if not ok:
            if URGENCY_ORDER[pred] < URGENCY_ORDER[exp]:
                under += 1
            else:
                over += 1
            failures.append({"query": c["query_text"], "expected": exp, "predicted": pred,
                             "top_match": a.matches[0].entry["title"] if a.matches else "-",
                             "normalised": a.normalised})
        if c.get("expected_topic"):
            topic_total += 1
            topic_hit += any(m.entry["title"] == c["expected_topic"] for m in a.matches)
    total = len(cases)
    per_class = {}
    for lab in LABELS:
        tp = confusion[lab][lab]
        actual = sum(confusion[lab].values())
        predicted = sum(confusion[e][lab] for e in LABELS)
        per_class[lab] = {"precision": tp / predicted if predicted else None,
                          "recall": tp / actual if actual else None, "support": actual}
    return {"total": total, "correct": correct, "accuracy": correct / total if total else 0.0,
            "high_recall": per_class["HIGH"]["recall"], "under_triage": under, "over_triage": over,
            "topic_hit_at_3": topic_hit / topic_total if topic_total else None,
            "per_class": per_class, "confusion": confusion, "failures": failures}
