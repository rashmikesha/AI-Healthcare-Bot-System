"""Step 2: TF-IDF vectorisation + cosine similarity against the knowledge base."""
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel


@dataclass
class Match:
    entry: dict
    score: float
    matched_terms: list


class TfidfMatcher:
    def __init__(self, entries, normaliser):
        self.entries = list(entries)
        self.normaliser = normaliser
        docs = []
        for e in self.entries:
            kw = normaliser.normalise(e["keywords"]).text
            title = normaliser.normalise(e["title"]).text
            summary = normaliser.normalise(e.get("summary", "")).text
            # keywords are the strongest signal, so they are repeated (explicit, tunable weighting)
            docs.append(f"{kw} {kw} {title} {summary}")
        self.vectorizer = TfidfVectorizer(tokenizer=str.split, token_pattern=None, lowercase=False,
                                          ngram_range=(1, 2), sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform(docs) if docs else None
        self._features = self.vectorizer.get_feature_names_out() if docs else []

    def rank(self, query_tokens, top_n=3):
        if self.matrix is None or not query_tokens:
            return []
        q = self.vectorizer.transform([" ".join(query_tokens)])
        sims = linear_kernel(q, self.matrix).ravel()
        order = sims.argsort()[::-1][:top_n]
        results = []
        for idx in order:
            if sims[idx] <= 0:
                continue
            contrib = q.multiply(self.matrix[idx]).tocoo()
            top = sorted(zip(contrib.data, contrib.col), reverse=True)[:5]
            results.append(Match(self.entries[idx], float(sims[idx]), [self._features[c] for _, c in top]))
        return results
