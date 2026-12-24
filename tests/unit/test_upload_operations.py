import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from rag.services.upload_operations import UploadOperations, OperationConflict, OperationCapacity


class UploadOperationTests(unittest.TestCase):
    def test_durable_success_conflicts_and_principal_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            operation = Mock(return_value={"index_version": "generation"})
            documents = [("a.md", b"a")]
            first = UploadOperations(directory).execute("batch-001", documents, operation)
            second = UploadOperations(directory).execute("batch-001", documents, operation)
            self.assertEqual(first, second)
            operation.assert_called_once()
            with self.assertRaises(OperationConflict):
                UploadOperations(directory).execute("batch-001", [("a.md", b"changed")], operation)
            UploadOperations(directory).execute("batch-001", documents, operation, principal="another-client")
            self.assertEqual(operation.call_count, 2)
            self.assertNotIn("batch-001", " ".join(path.name for path in Path(directory).iterdir()))

    def test_failed_or_interrupted_operation_is_never_repeated(self):
        with tempfile.TemporaryDirectory() as directory:
            operation = Mock(side_effect=RuntimeError("failure after possible publication"))
            with self.assertRaises(RuntimeError):
                UploadOperations(directory).execute("batch-001", [("a.md", b"a")], operation)
            with self.assertRaises(OperationConflict):
                UploadOperations(directory).execute("batch-001", [("a.md", b"a")], operation)
            operation.assert_called_once()
            with self.assertRaises(OperationCapacity):
                UploadOperations(directory, capacity=1).execute("batch-002", [("b.md", b"b")], operation)
