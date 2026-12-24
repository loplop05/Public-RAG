import random
import unittest
from unittest.mock import patch
from rag.core import retriever as module


def reference_unique(chunks):
    selected = []
    for chunk in chunks:
        if not module._is_duplicate_chunk(chunk, selected):
            selected.append(chunk)
    return selected


class DuplicateIndexTests(unittest.TestCase):
    def chunk(self, index, text='', source='a', start=0, end=10, section='s'):
        return dict(source=source, chunk_index=index, text=text, word_start=start, word_end=end, section_title=section)

    def assert_equivalent(self, chunks):
        self.assertEqual(module._postprocess_results(chunks, 1000, True), reference_unique(chunks))

    def test_exact_cross_source_and_empty_text_identity(self):
        chunks = [self.chunk(0, 'SAME text!'), self.chunk(1, 'same TEXT', 'b'),
                  self.chunk(2), self.chunk(3), self.chunk(2, 'different text')]
        self.assert_equivalent(chunks)
        self.assertEqual(len(reference_unique(chunks)), 3)

    def test_near_duplicates_ranges_sections_and_threshold_edges(self):
        chunks = [self.chunk(0, 'a b c d'), self.chunk(1, 'a b c e', start=5, end=15),
                  self.chunk(2, 'a b c f', start=6, end=16), self.chunk(3, 'a b c g', section='other'),
                  self.chunk(4, 'a b c h', source='b'), self.chunk(5, 'new text', start=None),
                  self.chunk(6, 'more text', start=10, end=0)]
        self.assert_equivalent(chunks)

    def test_rejected_duplicates_do_not_suppress_later_chunks(self):
        chunks = [self.chunk(0, 'a b c d', start=0, end=10),
                  self.chunk(1, 'a b c e', start=5, end=15),
                  self.chunk(2, 'a b c f', start=10, end=20)]
        self.assert_equivalent(chunks)
        self.assertEqual(module._postprocess_results(chunks, 1000, True), [chunks[0], chunks[2]])

    def test_randomized_order_ranking_and_source_cap_equivalence(self):
        rng = random.Random(33)
        for _ in range(25):
            chunks = [self.chunk(rng.randrange(20), rng.choice(['one two', 'one three', '', 'four five', 'one two three']),
                                 rng.choice(['a', 'b', None]), rng.choice([None, 0, 5, 10]), rng.choice([0, 10, 20]), rng.choice(['s', '', 't']))
                      for _ in range(60)]
            self.assert_equivalent(chunks)
            expected = reference_unique(chunks)
            for k in (1, 5, 1000):
                counts, capped = {}, []
                for chunk in expected:
                    source = chunk.get('source', '')
                    counts[source] = counts.get(source, 0) + 1
                    if k > module.RAG_TOP_K or not module.MAX_CHUNKS_PER_SOURCE or counts[source] <= module.MAX_CHUNKS_PER_SOURCE:
                        capped.append(chunk)
                self.assertEqual(module._postprocess_results(chunks, k, False), capped[:k])

    def test_normalization_is_linear_and_cross_source_range_checks_are_skipped(self):
        chunks = [self.chunk(i, f'unique evidence {i}', source=str(i)) for i in range(40)]
        with patch.object(module, '_normalized_text', wraps=module._normalized_text) as normalize, patch.object(module, '_ranges_overlap', wraps=module._ranges_overlap) as overlap:
            self.assertEqual(module._postprocess_results(chunks, 1000, True), chunks)
            self.assertEqual(normalize.call_count, 40)
            overlap.assert_not_called()
