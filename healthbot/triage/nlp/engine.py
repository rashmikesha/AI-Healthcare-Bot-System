"""Ties the pipeline together: normalise -> TF-IDF/cosine -> red-flag override -> urgency."""
from dataclasses import dataclass, field

from .matcher import Match, TfidfMatcher
from .preprocess import TextNormaliser
from .safety import RedFlagDetector, RedFlagHit

URGENCY_ORDER = {"LOW": 0, "MODERATE": 1, "HIGH": 2}

MIN_SCORE = 0.10      # below this a knowledge-base entry is not considered a match
ESCALATE_BAND = 0.90  # a runner-up scoring within 90% of the best match can raise LOW to MODERATE
TIE_BAND = 0.95       # a less-urgent entry this close to a HIGH top match wins the tie
HIGH_MIN = 0.45       # a HIGH result from similarity alone needs a strong match; weaker ones fall back to the best
                      # non-HIGH topic (explicit emergencies are caught by the red-flag rules instead)


@dataclass
class Analysis:
    urgency: str
    override: bool = False              # True when a red-flag rule forced HIGH
    low_confidence: bool = False        # True when nothing matched well enough
    red_flags: list = field(default_factory=list)
    matches: list = field(default_factory=list)
    applied: list = field(default_factory=list)   # Singlish/synonym replacements
    normalised: str = ""
    reasons: list = field(default_factory=list)


class TriageEngine:
    def __init__(self, entries, mappings, rules):
        self.normaliser = TextNormaliser(mappings)
        self.matcher = TfidfMatcher(entries, self.normaliser)
        self.detector = RedFlagDetector(rules, self.normaliser)

    def analyze(self, text: str) -> Analysis:
        norm = self.normaliser.normalise(text)
        flags = self.detector.check(norm.tokens)
        matches = self.matcher.rank(norm.tokens, top_n=3)
        a = Analysis(urgency="MODERATE", applied=norm.applied, normalised=norm.text,
                     red_flags=flags, matches=matches)

        if flags:                                   # safety rule overrides similarity ranking
            a.urgency, a.override = "HIGH", True
            a.reasons.append("Emergency warning sign detected: " + ", ".join(f.rule for f in flags) + ".")
            return a

        good = [m for m in matches if m.score >= MIN_SCORE]
        if not good:
            a.low_confidence = True
            a.matches = []
            a.reasons.append("Your description did not clearly match our guidance topics, so a cautious "
                             "(moderate) level is shown.")
            return a

        # Ties/near-ties favour the less urgent topic: HIGH comes from explicit red-flag rules or a
        # clearly-best HIGH match, not from a vague overlap such as the single word "fever".
        top = good[0]
        if top.entry["urgency"] == "HIGH":
            floor = TIE_BAND * top.score if top.score >= HIGH_MIN else 0.0
            alt = next((m for m in good if m.entry["urgency"] != "HIGH" and m.score >= floor), None)
            if alt:
                top = alt
        good = [top] + [m for m in good if m is not top]
        a.matches = good
        a.urgency = top.entry["urgency"]
        a.reasons.append(f"Best match: {top.entry['title']} ({top.score:.0%} similarity).")
        # Precaution: a LOW result is raised to MODERATE if a close runner-up is more urgent.
        runner = [m for m in good[1:] if m.score >= ESCALATE_BAND * top.score
                  and URGENCY_ORDER[m.entry["urgency"]] > URGENCY_ORDER[a.urgency]]
        if runner and a.urgency == "LOW":
            a.urgency = "MODERATE"
            a.reasons.append(f"'{runner[0].entry['title']}' also matched closely, so urgency was raised to moderate as a precaution.")
        return a
