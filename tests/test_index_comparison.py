import copy
import unittest

from scripts.compare_indexes import compare_exports


def export(records):
    return {"manifest": {"config": {"chunk_size": 180}, "files": {}}, "records": records}


def record(text, source="guide.md"):
    return {"text": text, "metadata": {"source": source, "chunk_index": 0}, "embedding": [1.0, 0.0]}


class IndexComparisonTests(unittest.TestCase):
    def test_same_id_and_metadata_do_not_hide_changed_content(self):
        before = export({"same-id": record("explanation and example")})
        after = copy.deepcopy(before)
        after["records"]["same-id"]["text"] = "example only"
        report = compare_exports(before, after)
        self.assertEqual(report["summary"]["same_id_text_changes"], 1)
        self.assertEqual(report["summary"]["same_id_metadata_changes"], 0)
        self.assertEqual(report["summary"]["added_ids"], [])
        self.assertTrue(report["chunks"][0]["text_changed"])

    def test_vector_drift_is_separate_from_boundary_changes(self):
        before = export({"id": record("same source text")})
        after = copy.deepcopy(before)
        after["records"]["id"]["embedding"] = [1.0, 1e-8]
        report = compare_exports(before, after)
        self.assertEqual(report["summary"]["same_id_text_changes"], 0)
        self.assertEqual(report["summary"]["same_id_embedding_changes"], 1)
        self.assertAlmostEqual(report["chunks"][0]["embedding_difference"]["max_absolute_delta"], 1e-8)

    def test_additions_removals_and_configuration_are_reported(self):
        before = export({"old": record("old")})
        after = export({"new": record("new")})
        after["manifest"]["config"]["chunker_version"] = "v2"
        report = compare_exports(before, after)
        self.assertEqual(report["summary"]["removed_ids"], ["old"])
        self.assertEqual(report["summary"]["added_ids"], ["new"])
        self.assertEqual(report["configuration_differences"]["chunker_version"], {"before": None, "after": "v2"})

    def test_identical_exports_have_no_differences(self):
        data = export({"id": record("same")})
        report = compare_exports(data, copy.deepcopy(data))
        self.assertEqual(report["chunks"], [])
        self.assertEqual(report["configuration_differences"], {})
