"""Historical reference algorithms for offline measurements only."""
import math
from collections import Counter
from rag.core.retrieval_bm25 import _terms, _tokenize, _keep_token


def _bm25_scores(question: str, records: list[dict]) -> list[float]:
    """Return Okapi BM25 scores for each record in the same order."""
    query_terms = _terms(question)
    if not query_terms or not records:
        return [0.0] * len(records)

    tokenized_documents = [
        [token for token in _tokenize(record["text"]) if _keep_token(token)]
        for record in records
    ]
    document_frequency = Counter(
        token
        for tokens in tokenized_documents
        for token in set(tokens)
    )
    document_count = len(tokenized_documents)
    average_length = sum(map(len, tokenized_documents)) / document_count
    if average_length == 0:
        return [0.0] * document_count

    k1 = 1.5
    b = 0.75
    scores = []
    for tokens in tokenized_documents:
        term_frequency = Counter(tokens)
        document_length = len(tokens)
        normalization = k1 * (1 - b + b * document_length / average_length)
        score = 0.0
        for term in query_terms:
            frequency = term_frequency.get(term, 0)
            if not frequency:
                continue
            # BM25's smoothed IDF stays positive even for common terms.
            idf = math.log(
                1 + (document_count - document_frequency[term] + 0.5)
                / (document_frequency[term] + 0.5)
            )
            score += idf * (frequency * (k1 + 1)) / (frequency + normalization)
        scores.append(score)
    return scores
