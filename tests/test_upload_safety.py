import tempfile
import unittest
from pathlib import Path

from web_server import _quarantine_failed_files


class UploadSafetyTests(unittest.TestCase):
    def test_failed_upload_is_moved_out_of_raw_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw_file = root / "raw" / "broken.pdf"
            failed_dir = root / "failed"
            raw_file.parent.mkdir()
            raw_file.write_bytes(b"broken")

            moved = _quarantine_failed_files([raw_file], failed_dir)

            self.assertFalse(raw_file.exists())
            self.assertEqual(len(moved), 1)
            self.assertEqual(moved[0].read_bytes(), b"broken")
            self.assertEqual(moved[0].parent, failed_dir)


if __name__ == "__main__":
    unittest.main()
