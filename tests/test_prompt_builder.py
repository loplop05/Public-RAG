import unittest

from rag.prompt_builder import build_context


class PromptBuilderTests(unittest.TestCase):
    def test_small_does_not_trigger_comprehensive_reordering(self):
        chunks = [
            {"source": "z.txt", "chunk_index": 0, "text": "Best match"},
            {"source": "a.txt", "chunk_index": 0, "text": "Other match"},
        ]

        _, sources = build_context(chunks, question="How do small panels work?")

        self.assertEqual([source["source"] for source in sources], ["z.txt", "a.txt"])


if __name__ == "__main__":
    unittest.main()
