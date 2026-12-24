"""Chunk identity, text and positional overlap deduplication."""
import re
from collections import defaultdict


def _normalized_text(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _text_similarity(left: str, right: str) -> float:
    left_tokens = set(_normalized_text(left).split())
    right_tokens = set(_normalized_text(right).split())
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def _ranges_overlap(left: dict, right: dict) -> float:
    if left.get("source") != right.get("source"):
        return 0.0
    if left.get("section_title", "") != right.get("section_title", ""):
        return 0.0
    left_start, left_end = left.get("word_start"), left.get("word_end")
    right_start, right_end = right.get("word_start"), right.get("word_end")
    if not all(isinstance(value, int) for value in (left_start, left_end, right_start, right_end)):
        return 0.0
    overlap = max(0, min(left_end, right_end) - max(left_start, right_start))
    shorter = min(left_end - left_start, right_end - right_start)
    return overlap / shorter if shorter > 0 else 0.0


def _is_duplicate_chunk(candidate: dict, selected: list[dict]) -> bool:
    candidate_key = (
        candidate.get("source"),
        candidate.get("chunk_index"),
        candidate.get("word_start"),
        candidate.get("word_end"),
    )
    candidate_text = _normalized_text(candidate.get("text", ""))
    for previous in selected:
        previous_key = (
            previous.get("source"),
            previous.get("chunk_index"),
            previous.get("word_start"),
            previous.get("word_end"),
        )
        if candidate_key == previous_key:
            return True
        previous_text = _normalized_text(previous.get("text", ""))
        if candidate_text and candidate_text == previous_text:
            return True
        if (
            _ranges_overlap(candidate, previous) >= 0.5
            and _text_similarity(candidate.get("text", ""), previous.get("text", "")) >= 0.35
        ):
            return True
    return False


class _DuplicateIndex:
    """Represent only selected chunks; rejected duplicates never affect selection."""

    def __init__(self):
        self.keys = set()
        self.texts = set()
        self.groups = defaultdict(list)

    def add_if_unique(self, candidate):
        key = tuple(candidate.get(field) for field in ("source", "chunk_index", "word_start", "word_end"))
        if key in self.keys:
            return False
        text = _normalized_text(candidate.get("text", ""))
        if text and text in self.texts:
            return False
        tokens = set(text.split())
        group = (candidate.get("source"), candidate.get("section_title", ""))
        for previous, previous_tokens in self.groups[group]:
            if _ranges_overlap(candidate, previous) >= 0.5:
                similarity = len(tokens & previous_tokens) / len(tokens | previous_tokens) if tokens and previous_tokens else 0.0
                if similarity >= 0.35:
                    return False
        self.keys.add(key)
        if text:
            self.texts.add(text)
        self.groups[group].append((candidate, tokens))
        return True
