import unittest
from types import SimpleNamespace
from unittest.mock import patch

import rag.generator as generator


class FakeCompletions:
    def __init__(self, content):
        self.content = content

    def create(self, **kwargs):
        return SimpleNamespace(
            choices=[SimpleNamespace(
                finish_reason="stop",
                message=SimpleNamespace(content=self.content),
            )]
        )


class GeneratorTests(unittest.TestCase):
    def _generate(self, content, context="[S1]\nSource: doc\nContent:\nEvidence"):
        fake_client = SimpleNamespace(
            chat=SimpleNamespace(completions=FakeCompletions(content))
        )
        with patch.object(generator, "API_KEY", "test-key"), patch.object(
            generator, "client", fake_client
        ):
            return generator.generate_answer("Question", context)

    def test_accepts_answer_with_valid_source_id(self):
        self.assertEqual(self._generate("Supported answer [S1]."), "Supported answer [S1].")

    def test_abstains_without_valid_source_id(self):
        self.assertEqual(
            self._generate("Unsupported answer."),
            generator.UNSUPPORTED_ANSWER,
        )
        self.assertEqual(
            self._generate("Answer [S2]."),
            generator.UNSUPPORTED_ANSWER,
        )

    def test_answer_cleanup_preserves_asterisks_in_technical_text(self):
        self.assertEqual(
            generator._clean_answer("Use *.py and calculate 2 * 3 [S1]."),
            "Use *.py and calculate 2 * 3 [S1].",
        )


if __name__ == "__main__":
    unittest.main()
