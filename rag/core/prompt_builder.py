
import re

from rag import config


def build_context(chunks, question=None, *, token_budget=None):
    """Keep whole chunks within a conservative UTF-8 byte token upper bound.

    Byte-level tokenizers use at most one token per UTF-8 byte. This avoids
    tokenizer downloads and model-specific assumptions about words per token.
    The budget covers reference material, including labels, but not the prompt,
    question or completion. Zero preserves the existing unlimited context.
    """
    if token_budget is None:
        token_budget = config.GENERATION_CONTEXT_TOKENS
    if type(token_budget) is not int or token_budget < 0:
        raise ValueError("token_budget must be zero or a positive integer")
    if question:
        comprehensive_terms = (
            "list", "all", "each", "every", "divided", "breakdown",
            "requirements", "modules", "percentages", "percentage",
        )
        if any(
            re.search(rf"\b{re.escape(term)}\b", question, re.IGNORECASE)
            for term in comprehensive_terms
        ):
            chunks = sorted(
                chunks,
                key=lambda chunk: (
                    chunk.get("source", ""),
                    chunk.get("chunk_index", 0),
                ),
            )

    context_parts = []
    sources = []
    used = 0

    for i, chunk in enumerate(chunks, start=1):
        source_id = f"S{i}"

        source = chunk.get("source", "unknown")
        text = chunk.get("text", "")
        section_title = chunk.get("section_title", "")

        part = f"""
                [{source_id}]
                Source: {source}
                Chunk: {chunk.get('chunk_index', 'unknown')}
                Section: {section_title or 'General'}
                Content:
                {text}
"""
        if token_budget:
            cost = len(part.encode("utf-8")) + (1 if context_parts else 0)
            if used + cost > token_budget:
                break
            used += cost
        context_parts.append(part)

        sources.append({
            "id": source_id,
            "source": source,
            "chunk_index": chunk.get("chunk_index", "unknown"),
            "section_title": section_title,
        })

    context = "\n".join(context_parts)

    return context, sources
