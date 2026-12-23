import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from rag.chunker import chunk_text_with_metadata
from rag.loader import _read_pdf, _read_text


class ChunkerTests(unittest.TestCase):
    def test_plain_pdf_headings_get_section_titles(self):
        text = "Document Title\nSection One\nThis is body text with enough words to identify it as body content."
        chunks = chunk_text_with_metadata(text, chunk_size=100, overlap=0, plain_pdf=True)
        self.assertEqual(chunks[0]["section_title"], "Document Title")
        self.assertEqual(chunks[1]["section_title"], "Section One")

    def test_txt_behavior_does_not_enable_plain_pdf_heading_detection(self):
        text = "Document Title\nSection One\nThis is body text with enough words to identify it as body content."
        chunks = chunk_text_with_metadata(text, chunk_size=100, overlap=0)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0]["section_title"], "")

    def test_markdown_heading_with_body_does_not_absorb_next_section(self):
        text = "# First\nBody one\n\n# Second\nBody two"
        chunks = chunk_text_with_metadata(text, chunk_size=100, overlap=0)

        self.assertEqual([chunk["section_title"] for chunk in chunks], ["First", "Second"])

    def test_text_loader_detects_bomless_utf16_and_cp1252(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            little_endian = root / "little.txt"
            big_endian = root / "big.txt"
            windows_text = root / "windows.txt"
            little_endian.write_bytes("Solar energy".encode("utf-16-le"))
            big_endian.write_bytes("Solar energy".encode("utf-16-be"))
            windows_text.write_bytes(bytes([67, 97, 102, 233]))

            self.assertEqual(_read_text(little_endian), "Solar energy")
            self.assertEqual(_read_text(big_endian), "Solar energy")
            self.assertEqual(_read_text(windows_text), "Café")

    def test_pdf_cleanup_keeps_repeated_body_lines(self):
        pages = [
            SimpleNamespace(extract_text=lambda: "\n".join([
                "Shared Header",
                "Intro one",
                "Section one",
                "Repeated body line",
                "Body two",
                "Body three",
                "Body four",
                "Shared Footer",
            ])),
            SimpleNamespace(extract_text=lambda: "\n".join([
                "Shared Header",
                "Intro two",
                "Section two",
                "Repeated body line",
                "Body five",
                "Body six",
                "Body seven",
                "Shared Footer",
            ])),
        ]
        with patch("rag.loader.PdfReader", return_value=SimpleNamespace(pages=pages)):
            text = _read_pdf(Path("test.pdf"))

        self.assertIn("Repeated body line", text)
        self.assertNotIn("Shared Header", text)
        self.assertNotIn("Shared Footer", text)


if __name__ == "__main__":
    unittest.main()
