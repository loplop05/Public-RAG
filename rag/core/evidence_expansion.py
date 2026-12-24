"""Opt-in structural support selection over normalized evidence records."""
from rag.config import CHUNK_SIZE, MAX_CHUNKS_PER_SOURCE, RAG_TOP_K
from rag.core.retrieval_dedup import _is_duplicate_chunk


def expand_evidence(selected, ranked, k, comprehensive, *, enabled, neighbors, load_positions, on_fallback):
    """Opt-in structural support; never promote a new primary retrieval hit."""
    if not enabled or len(selected) >= k:
        return selected
    by_id = {chunk['id']: chunk for chunk in ranked}
    expanded = list(selected)
    # Secondary/long-tail hits need not directly support the question. Only
    # the best primary hit can initiate structural context expansion.
    for anchor in selected[:1]:
        if len(expanded) >= k:
            break
        if anchor.get('section_title') or not anchor.get('text', '').lstrip().startswith('```'):
            continue
        source = anchor.get('source')
        if source not in neighbors:
            positions = load_positions(source)
            if positions is None:
                on_fallback("evidence_expansion_fallback")
                print("Evidence expansion unavailable; using primary evidence")
                return selected
            neighbors[source] = positions
        positions = neighbors[source]
        index = anchor.get('chunk_index')
        if type(index) is not int or positions.get(index, {}).get('id') != anchor['id']:
            continue
        previous = positions.get(index - 1)
        if not previous or previous['id'] not in by_id:
            continue
        text = previous.get('text', '').strip()
        if not previous.get('section_title') or not text.startswith('#') or not text.endswith(':') or len(text.split()) > CHUNK_SIZE:
            continue
        # Preserve the original scores and text. Support is explicitly labeled
        # rather than pretending this chunk independently met the threshold.
        support = dict(by_id[previous['id']])
        if support['text'] != previous['text'] or _is_duplicate_chunk(support, expanded):
            continue
        if not comprehensive and MAX_CHUNKS_PER_SOURCE and k <= RAG_TOP_K:
            if sum(chunk.get('source') == source for chunk in expanded) >= MAX_CHUNKS_PER_SOURCE:
                continue
        support.update(evidence_role='supporting', supports_chunk_id=anchor['id'])
        expanded.append(support)
    return expanded
