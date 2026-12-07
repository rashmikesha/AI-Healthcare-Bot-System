"""Run the NLP pipeline + evaluation WITHOUT Django/MySQL (handy for quick experiments).
Usage:  python scripts/offline_eval.py ["optional symptom text"]"""
import json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from triage.nlp.engine import TriageEngine
from triage.nlp.evaluation import evaluate
from triage.nlp.loader import load

engine = TriageEngine(load("knowledge_base.json"), load("keyword_mappings.json"), load("red_flags.json"))
if len(sys.argv) > 1:
    a = engine.analyze(" ".join(sys.argv[1:]))
    print("normalised:", a.normalised, "| urgency:", a.urgency, "| override:", a.override)
    for m in a.matches:
        print(f"  {m.score:.2f} {m.entry['title']} {m.matched_terms}")
    sys.exit()
r = evaluate(engine, load("test_cases.json"))
print(f"accuracy {r['accuracy']:.1%} ({r['correct']}/{r['total']}) | HIGH recall {r['high_recall']:.1%} | "
      f"under-triage {r['under_triage']} | over-triage {r['over_triage']} | topic@3 {r['topic_hit_at_3']:.1%}")
print(json.dumps(r["confusion"]))
for f in r["failures"]:
    print("FAIL", f)
