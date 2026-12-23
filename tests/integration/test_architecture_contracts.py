import importlib
import subprocess
import sys
import unittest
from unittest.mock import patch

from api.schemas import parse_ask_payload


class ArchitectureContractTests(unittest.TestCase):
    def test_legacy_module_aliases_preserve_identity_and_patch_targets(self):
        aliases = {
            "rag.loader": "rag.core.loader", "rag.chunker": "rag.core.chunker",
            "rag.retriever": "rag.core.retriever", "rag.prompt_builder": "rag.core.prompt_builder",
            "rag.generator": "rag.infrastructure.llm_client", "rag.contracts": "rag.models",
            "rag.indexing": "rag.services.ingestion_service", "web_server": "api.server",
        }
        for legacy, canonical in aliases.items():
            with self.subTest(module=legacy):
                self.assertIs(importlib.import_module(legacy), importlib.import_module(canonical))
        with patch("rag.generator.API_KEY", "test-key"):
            self.assertEqual(importlib.import_module("rag.infrastructure.llm_client").API_KEY, "test-key")

    def test_public_service_and_index_exports_remain_compatible(self):
        from rag.services import RAGService, IngestionService
        from rag.services.rag_service import RAGService as CanonicalRAG
        from rag.services.ingestion_service import IngestionService as CanonicalIngestion
        from rag.index_store import IndexStore, IndexReader
        from rag.infrastructure.manifest import IndexStore as CanonicalStore
        from rag.infrastructure.vector_store import IndexReader as CanonicalReader
        self.assertIs(RAGService, CanonicalRAG)
        self.assertIs(IngestionService, CanonicalIngestion)
        self.assertIs(IndexStore, CanonicalStore)
        self.assertIs(IndexReader, CanonicalReader)

    def test_http_question_conversion_matches_existing_contract(self):
        self.assertEqual(parse_ask_payload({"question": "  Question  "}).question, "Question")
        self.assertEqual(parse_ask_payload({"question": 123}).question, "123")
        for payload in ({}, {"question": " "}):
            with self.assertRaisesRegex(ValueError, "Question cannot be empty"):
                parse_ask_payload(payload)

    def test_migration_script_delegates_without_running_indexing(self):
        from scripts.migrate_index import main
        with patch("ingest.main", return_value={}) as cli:
            main([])
            cli.assert_called_with(["--migrate"])
            main(["--rollback"])
            cli.assert_called_with(["--rollback"])

    def test_modules_import_in_both_orders_without_database_models_or_file_creation(self):
        names = [
            "rag.models", "rag.core.loader", "rag.core.chunker", "rag.core.retriever",
            "rag.core.prompt_builder", "rag.infrastructure.manifest", "rag.infrastructure.vector_store",
            "rag.infrastructure.embeddings", "rag.infrastructure.reranker", "rag.infrastructure.llm_client",
            "rag.services.rag_service", "rag.services.ingestion_service", "rag.services", "rag.evaluation",
            "api.schemas", "api.server", "rag.loader", "rag.generator", "rag.indexing", "rag.index_store",
            "rag.contracts", "rag.retriever", "ingest", "evaluation", "web_server", "scripts.migrate_index",
        ]
        script = """
import importlib, io, os, sys
from unittest.mock import patch
sys.dont_write_bytecode = True
real_open = open
real_os_open = os.open
def guarded_open(file, mode='r', *args, **kwargs):
    if any(flag in mode for flag in ('w', 'a', 'x', '+')):
        raise AssertionError('import attempted filesystem write')
    return real_open(file, mode, *args, **kwargs)
def guarded_os_open(file, flags, *args, **kwargs):
    if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
        raise AssertionError('import attempted filesystem write')
    return real_os_open(file, flags, *args, **kwargs)
with patch('builtins.open', side_effect=guarded_open), patch('io.open', side_effect=guarded_open), patch('os.open', side_effect=guarded_os_open), patch('pathlib.Path.mkdir', side_effect=AssertionError('mkdir')), patch('os.makedirs', side_effect=AssertionError('makedirs')):
    for name in sys.argv[1:]:
        importlib.import_module(name)
    from rag.services import RAGService, IngestionService
    RAGService(); IngestionService()
assert 'chromadb' not in sys.modules
assert 'sentence_transformers' not in sys.modules
"""
        for ordering in (names, names[::-1]):
            result = subprocess.run([sys.executable, "-c", script, *ordering], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
