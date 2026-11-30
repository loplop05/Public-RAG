import unittest

from rag.retriever import _eligible_chunks, _is_duplicate_chunk, _postprocess_results


class RetrieverFilterTests(unittest.TestCase):
    def test_exact_duplicate_is_removed(self):
        first = {
            "source": "doc.txt",
            "chunk_index": 0,
            "word_start": 0,
            "word_end": 10,
            "section_title": "Section",
            "text": "The same evidence appears here.",
        }
        duplicate = dict(first)
        duplicate["chunk_index"] = 1
        self.assertTrue(_is_duplicate_chunk(duplicate, [first]))

    def test_per_source_cap_is_applied(self):
        chunks = [
            {
                "source": "a.txt",
                "chunk_index": index,
                "word_start": index * 10,
                "word_end": index * 10 + 5,
                "section_title": f"Section {index}",
                "text": f"Unique evidence {index}",
            }
            for index in range(4)
        ]
        chunks.append({
            "source": "b.txt",
            "chunk_index": 0,
            "word_start": 0,
            "word_end": 5,
            "section_title": "Other",
            "text": "Other unique evidence",
        })
        filtered = _postprocess_results(chunks, 5, comprehensive=False)
        self.assertLessEqual(sum(item["source"] == "a.txt" for item in filtered), 3)

    def test_rerank_pool_applies_source_cap_before_candidate_limit(self):
        chunks = [
            {
                "source": "a.txt",
                "chunk_index": index,
                "word_start": index * 10,
                "word_end": index * 10 + 5,
                "section_title": f"Section {index}",
                "text": f"Unique evidence {index}",
            }
            for index in range(10)
        ]
        chunks.extend([
            {
                "source": "b.txt",
                "chunk_index": index,
                "word_start": index * 10,
                "word_end": index * 10 + 5,
                "section_title": f"Other {index}",
                "text": f"Other evidence {index}",
            }
            for index in range(2)
        ])

        candidates = _postprocess_results(chunks, 5, False, limit=10)

        self.assertEqual(len(candidates), 5)
        self.assertIn("b.txt", {chunk["source"] for chunk in candidates})

    def test_low_confidence_chunks_are_rejected(self):
        eligible, comprehensive = _eligible_chunks(
            [{"score": 0.0}, {"score": 0.29}],
            "What is the capital of France?",
        )
        self.assertFalse(comprehensive)
        self.assertEqual(eligible, [])

    def test_comprehensive_queries_use_the_lower_cutoff(self):
        eligible, comprehensive = _eligible_chunks(
            [{"score": 0.25}],
            "List all course requirements",
        )
        self.assertTrue(comprehensive)
        self.assertEqual(len(eligible), 1)


if __name__ == "__main__":
    unittest.main()
