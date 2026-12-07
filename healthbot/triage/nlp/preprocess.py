"""Step 1 of the pipeline: text cleaning + Singlish / other-language / synonym normalisation.

Everything here is rule-based and explainable: every replacement that is applied is
recorded so the UI can show the user exactly how their words were understood.
"""
import re
import unicodedata
from dataclasses import dataclass, field

# Common English filler words that carry no symptom information.
ENGLISH_STOPWORDS = {
    "i", "im", "me", "my", "a", "an", "the", "is", "am", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "having", "got", "get", "getting", "feel", "feeling", "feels", "felt",
    "since", "from", "for", "of", "to", "in", "on", "at", "by", "with", "and", "or", "it", "its",
    "this", "that", "very", "really", "quite", "also", "some", "please", "help", "can", "do", "does",
    "am", "so", "just", "again", "now", "she", "he", "they", "her", "his", "their", "we", "our", "after",
    "before", "when", "while", "about", "there", "these", "those", "ago", "today", "yesterday",
}

# Singlish filler words (compared after canonicalisation, see canon()).
SINGLISH_FILLERS = {
    "mata", "mage", "thiyenawa", "tiyenawa", "thiyanawa", "tiyanawa", "wenawa", "wage", "eka", "ekak",
    "ne", "nedda", "kiyala", "hari", "ma", "api", "oya", "dang", "ada", "iye", "heta", "wuna",
    "la", "saha", "ha", "ekka", "ak", "ek", "tika", "thawa", "nam", "nathnam", "kiyanne", "ayeth",
}

SINHALA_SCRIPT = re.compile(r"[\u0D80-\u0DFF]")


def canon(word: str) -> str:
    """Canonical spelling used to match Singlish variants (v/w and doubled letters
    are interchangeable in romanised Sinhala: kassa/kasa, ridenawa/ridenava)."""
    w = word.lower().replace("v", "w")
    return re.sub(r"(.)\1+", r"\1", w)


def stem(token: str) -> str:
    """Very light plural stripping (stools -> stool). Deliberately simple and transparent."""
    if len(token) > 3 and token.endswith("s") and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


_ZERO_WIDTH = dict.fromkeys([0x200C, 0x200D], None)   # ZWNJ / ZWJ: typed inconsistently in Sinhala, so dropped on both sides


def clean(text: str) -> list:
    """Lower-case, drop punctuation, keep letters/marks/digits of ANY script (Latin, Sinhala, Tamil, ...)."""
    text = unicodedata.normalize("NFKC", text or "").lower().translate(_ZERO_WIDTH)
    text = re.sub(r"[\u2019'`]", "", text)          # can't -> cant
    text = "".join(ch if unicodedata.category(ch)[0] in "LMN" else " " for ch in text)
    return text.split()


@dataclass
class NormalisedText:
    tokens: list
    applied: list = field(default_factory=list)   # [{"source","english","kind"}]

    @property
    def text(self) -> str:
        return " ".join(self.tokens)


class TextNormaliser:
    """mappings: iterable of dicts {term, english, kind}. kind 'singlish' = romanised Sinhala (fuzzy spelling);
    'native' (Sinhala/Tamil script etc.) and 'synonym' (English) are matched exactly."""

    def __init__(self, mappings):
        self._singlish = {}   # canonical token tuple -> (english, original term)
        self._synonym = {}    # exact token tuple -> (english, original term)
        for m in mappings:
            if not m.get("is_active", True):
                continue
            toks = clean(m["term"])
            if not toks:
                continue
            if m.get("kind", "singlish") == "singlish":
                self._singlish[tuple(canon(t) for t in toks)] = (m["english"], m["term"])
            else:
                self._synonym[tuple(toks)] = (m["english"], m["term"])
        lens = [len(k) for k in list(self._singlish) + list(self._synonym)] or [1]
        self._maxlen = max(lens)

    def normalise(self, text: str) -> NormalisedText:
        raw = clean(text)
        canon_tokens = [canon(t) for t in raw]
        out, applied, i, n = [], [], 0, len(raw)
        while i < n:
            matched = False
            for L in range(min(self._maxlen, n - i), 0, -1):
                hit = self._synonym.get(tuple(raw[i:i + L]))
                kind = "synonym"
                if hit is None:
                    hit = self._singlish.get(tuple(canon_tokens[i:i + L]))
                    kind = "singlish"
                if hit:
                    english, term = hit
                    out.extend(clean(english))
                    applied.append({"source": " ".join(raw[i:i + L]), "english": english, "kind": kind})
                    i += L
                    matched = True
                    break
            if not matched:
                out.append(raw[i])
                i += 1
        kept = [t for t in out if t not in ENGLISH_STOPWORDS and canon(t) not in SINGLISH_FILLERS]
        return NormalisedText(tokens=[stem(t) for t in kept], applied=applied)
