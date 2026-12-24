"""Tokenization and cached Okapi BM25 corpus statistics."""
import math
import re
from collections import Counter


STOP_WORDS = {
    "what", "when", "where", "which", "who", "how", "does", "do",
    "is", "are", "the", "a", "an", "of", "for", "to", "in", "on",
    "and", "or", "can", "i", "my", "with", "about", "before", "after",
    "explain", "describe", "list", "tell", "give", "show",
}


# Preserve exact technical identifiers as well as their component tokens.
TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:[._:/-][a-z0-9]+)*", re.IGNORECASE)


TOKEN_SEPARATOR_PATTERN = re.compile(r"[._:/-]+")


def _tokenize(value: str) -> list[str]:
    value = value or ""
    tokens: list[str] = []
    for raw_token in TOKEN_PATTERN.findall(value.lower()):
        tokens.append(raw_token)
        tokens.extend(
            part
            for part in TOKEN_SEPARATOR_PATTERN.split(raw_token)
            if part and part != raw_token
        )
    return tokens


def _keep_token(token: str) -> bool:
    # Keep numeric tokens such as "3" because they are often meaningful in
    # course codes, versions, percentages, and policy limits.
    return token not in STOP_WORDS and (len(token) > 1 or token.isdigit())


def _terms(value: str) -> set[str]:
    return {token for token in _tokenize(value) if _keep_token(token)}


class _BM25Corpus:
    """Query-independent statistics; scoring preserves the original arithmetic."""

    def __init__(self, keys, documents):
        self.documents = {key: documents[key] for key in keys}
        self.count = len(keys)
        self.average_length = sum(length for _, length in self.documents.values()) / self.count if keys else 0
        self.frequency = Counter(term for counts, _ in self.documents.values() for term in counts)

    def score(self, question, keys):
        terms = _terms(question)
        if not terms or not self.average_length:
            return [0.0] * len(keys)
        scores = []
        for key in keys:
            counts, length = self.documents[key]
            normalization = 1.5 * (1 - 0.75 + 0.75 * length / self.average_length)
            score = 0.0
            for term in terms:
                frequency = counts.get(term, 0)
                if frequency:
                    idf = math.log(1 + (self.count - self.frequency[term] + 0.5) / (self.frequency[term] + 0.5))
                    score += idf * (frequency * (1.5 + 1)) / (frequency + normalization)
            scores.append(score)
        return scores


def keyword_scores(question, records, source, documents, corpora):
    """Reuse instance-owned preparation; callers own locking and invalidation."""
    keys = [(record["id"], record["text"]) for record in records]
    # Vector ordering varies by question: statistics depend on membership,
    # while returned scores must follow the current record order.
    signature = frozenset(keys)
    cached = corpora.get(source)
    if cached is None or cached[0] != signature:
        for key in keys:
            if key not in documents:
                tokens = [token for token in _tokenize(key[1]) if _keep_token(token)]
                documents[key] = (Counter(tokens), len(tokens))
        cached = (signature, _BM25Corpus(keys, documents))
        corpora[source] = cached
    return cached[1].score(question, keys)
