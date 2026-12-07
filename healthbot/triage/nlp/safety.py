"""Step 3: rule-based emergency override. Runs independently of TF-IDF similarity."""
import itertools
from dataclasses import dataclass

WINDOW = 8   # terms joined by '&' must all occur within this many tokens of each other


@dataclass
class RedFlagHit:
    rule: str
    pattern: str
    message: str


def _positions(tokens, term):
    n = len(term)
    return [i for i in range(len(tokens) - n + 1) if tokens[i:i + n] == term]


class RedFlagDetector:
    """rules: dicts {name, patterns (one per line; 'a&b' = both terms close together), message}.
    Patterns pass through the same normaliser as user text so wording/Singlish variants match.
    There is NO negation handling on purpose: for safety, "no chest pain" still escalates."""

    def __init__(self, rules, normaliser):
        self._rules = []
        for r in rules:
            if not r.get("is_active", True):
                continue
            compiled = []
            for line in (r.get("patterns") or "").splitlines():
                line = line.strip()
                if not line:
                    continue
                terms = [normaliser.normalise(t).tokens for t in line.split("&")]
                terms = [t for t in terms if t]
                if terms:
                    compiled.append((line, terms))
            self._rules.append((r["name"], r.get("message", ""), compiled))

    def check(self, tokens):
        hits = []
        for name, message, patterns in self._rules:
            for line, terms in patterns:
                pos = [_positions(tokens, t) for t in terms]
                if any(not p for p in pos):
                    continue
                if len(terms) == 1 or any(max(c) - min(c) <= WINDOW for c in itertools.product(*pos)):
                    hits.append(RedFlagHit(name, line, message))
                    break   # one hit per rule is enough
        return hits
