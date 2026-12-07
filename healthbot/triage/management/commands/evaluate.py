from django.core.management.base import BaseCommand

from triage.services import run_evaluation


class Command(BaseCommand):
    help = "Run the accuracy evaluation on all labelled test cases and store the result."

    def handle(self, *args, **opts):
        run = run_evaluation()
        r = run.report
        self.stdout.write(f"Accuracy: {run.accuracy:.1%} ({run.correct}/{run.total})")
        if r["high_recall"] is not None:
            self.stdout.write(f"Recall for HIGH urgency (safety-critical): {r['high_recall']:.1%}")
        self.stdout.write(f"Under-triage: {r['under_triage']}  Over-triage: {r['over_triage']}")
        for lab, v in r["per_class"].items():
            p = "-" if v["precision"] is None else f"{v['precision']:.0%}"
            rc = "-" if v["recall"] is None else f"{v['recall']:.0%}"
            self.stdout.write(f"  {lab:<9} precision {p:>4}  recall {rc:>4}  n={v['support']}")
        for f in r["failures"]:
            self.stdout.write(self.style.WARNING(f"  MISS: '{f['query']}' expected {f['expected']} got {f['predicted']}"))
