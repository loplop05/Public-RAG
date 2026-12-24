import contextlib
import io
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

from rag.core import retriever as module
from rag.services import RAGService
from rag.infrastructure.manifest import IndexStore, write_json


class RetrievalReliabilityTests(unittest.TestCase):
    def collection(self, text='fact evidence'):
        collection = Mock()
        collection.count.return_value = 1
        collection.get.return_value = dict(ids=['id'], documents=[text], metadatas=[dict(source='doc', chunk_index=0)])
        collection.query.return_value = dict(ids=[['id']], documents=[[text]], metadatas=[[dict(source='doc', chunk_index=0)]], distances=[[0.0]])
        return collection

    def backend(self):
        reader = Mock()
        reader.open.return_value = self.collection()
        backend = module.Retriever(reader_factory=Mock(return_value=reader))
        backend._reranker = Mock()
        backend._reranker.predict.return_value = [2.0]
        return backend.initialize(), reader

    def test_failed_open_closes_replacement_and_retains_live_reader_and_cache(self):
        backend, reader = self.backend()
        backend.retrieve('fact', method='keyword')
        corpus = backend._bm25_corpora[None]
        replacement = Mock(open=Mock(side_effect=RuntimeError('missing generation')))
        backend._reader_factory = Mock(return_value=replacement)
        with self.assertRaisesRegex(RuntimeError, 'missing generation'):
            backend.refresh_collection()
        replacement.close.assert_called_once()
        self.assertIs(backend._reader, reader)
        self.assertIs(backend._bm25_corpora[None], corpus)
        reader.close.assert_not_called()
        backend.close()

    def test_failed_open_cleanup_preserves_original_error_and_can_retry(self):
        replacement = Mock(open=Mock(side_effect=RuntimeError('open failure')), close=Mock(side_effect=OSError('cleanup failure')))
        backend = module.Retriever(reader_factory=Mock(return_value=replacement))
        with self.assertRaisesRegex(RuntimeError, 'open failure') as error:
            backend.initialize()
        self.assertIn('cleanup failure', error.exception.__notes__[0])
        replacement.close.side_effect = None
        backend.close()
        self.assertFalse(backend._retired_readers)

    def test_close_invalidates_state_even_on_failure_and_retries_owned_reader(self):
        backend, reader = self.backend()
        backend.retrieve('fact', method='keyword')
        reader.close.side_effect = OSError('busy snapshot')
        with self.assertRaises(OSError):
            backend.close()
        self.assertIsNone(backend.collection)
        self.assertFalse(backend._bm25_documents)
        self.assertFalse(backend._evidence_neighbors)
        with self.assertRaises(RuntimeError):
            backend.retrieve('fact')
        reader.close.side_effect = None
        backend.close()
        self.assertFalse(backend._retired_readers)

    def test_replaced_reader_cleanup_failure_retains_both_resource_owners(self):
        backend, previous = self.backend()
        replacement = Mock()
        replacement.open.return_value = self.collection('new fact')
        backend._reader_factory = Mock(return_value=replacement)
        previous.close.side_effect = OSError('busy previous')
        with self.assertRaises(OSError):
            backend.refresh_collection()
        self.assertIs(backend._reader, replacement)
        self.assertIn(previous, backend._retired_readers)
        previous.close.side_effect = None
        backend.close()
        replacement.close.assert_called_once()

    def test_service_attempts_all_cleanup_and_disables_requests_after_failure(self):
        backend, generator = Mock(), Mock()
        service = RAGService(retriever=backend, generator=generator).initialize()
        backend.close.side_effect = OSError('reader busy')
        generator.close.side_effect = RuntimeError('client busy')
        with self.assertRaisesRegex(OSError, 'reader busy') as error:
            service.close()
        generator.close.assert_called_once()
        self.assertFalse(service._initialized)
        self.assertIn('client busy', error.exception.__notes__[0])

    def test_malformed_reranker_scores_fall_back_without_partial_metadata(self):
        backend, _ = self.backend()
        with patch.object(module, 'RERANK_ENABLED', False):
            baseline = backend.retrieve('fact', method='keyword')
        backend._reranker = Mock()
        for scores in ([], [1, 2], [float('nan')], [float('inf')], ['invalid']):
            backend._reranker.predict.return_value = scores
            with patch.object(module, 'RERANK_ENABLED', True), contextlib.redirect_stdout(io.StringIO()) as output:
                actual = backend.retrieve('fact', method='keyword')
            self.assertEqual(actual, baseline)
            self.assertIn('Reranker unavailable', output.getvalue())
        backend.close()

    def test_embedding_failure_is_reported_without_query_or_cache_pollution(self):
        backend, _ = self.backend()
        backend._model = Mock()
        backend._model.encode.side_effect = RuntimeError('embedding failed')
        with self.assertRaisesRegex(RuntimeError, 'embedding failed'):
            backend.retrieve('fact', method='semantic')
        backend.collection.query.assert_not_called()
        self.assertFalse(backend._bm25_corpora)
        backend.close()

    def test_invalid_requests_fail_before_model_calls_and_empty_collection_is_safe(self):
        backend, _ = self.backend()
        for kwargs in (dict(k=True), dict(k=1.5), dict(k='5'), dict(k=0), dict(source=123), dict(method=123), dict(method='invalid')):
            with self.assertRaises(ValueError):
                backend.retrieve('fact', **kwargs)
        with self.assertRaises(ValueError):
            backend.retrieve(123)
        self.assertIsNone(backend._model)
        backend.collection.count.return_value = 0
        self.assertEqual(backend.retrieve('fact'), [])
        backend.collection.query.assert_not_called()
        backend.close()

    def test_refresh_waits_for_inflight_retrieval(self):
        backend, previous = self.backend()
        started, release, attempted, opened = Event(), Event(), Event(), Event()
        raw = backend.collection.get.return_value
        def get(**kwargs):
            started.set()
            if not release.wait(3):
                raise RuntimeError('test retrieval release timed out')
            return raw
        backend.collection.get.side_effect = get
        replacement = Mock()
        replacement.open.side_effect = lambda: (opened.set(), self.collection('new fact'))[1]
        backend._reader_factory = Mock(return_value=replacement)
        def refresh():
            attempted.set()
            backend.refresh_collection()
        with ThreadPoolExecutor(max_workers=2) as executor:
            retrieval = executor.submit(backend.retrieve, 'fact', method='keyword')
            self.assertTrue(started.wait(2))
            refreshed = executor.submit(refresh)
            self.assertTrue(attempted.wait(2))
            try:
                self.assertFalse(opened.wait(0.05))
                previous.close.assert_not_called()
            finally:
                release.set()
            self.assertEqual(retrieval.result(timeout=3)[0]['text'], 'fact evidence')
            refreshed.result(timeout=3)
        self.assertFalse(backend._bm25_corpora)
        backend.close()

    def test_publish_refresh_and_rollback_isolate_generation_statistics(self):
        with tempfile.TemporaryDirectory() as directory:
            store = IndexStore(Path(directory))
            for identifier in ('a' * 32, 'b' * 32):
                path = store.path_for(identifier)
                (path / 'chroma').mkdir(parents=True)
                (path / 'chroma' / 'placeholder').write_bytes(identifier.encode())
                write_json(path / 'manifest.json', {'config': {}, 'files': {}})
                store.seal(identifier)
            store.publish('a' * 32)
            def reader_factory(*args):
                reader = Mock()
                reader.open.side_effect = lambda: self.collection('fact ' + store.active_path().name)
                return reader
            backend = module.Retriever(directory, reader_factory=reader_factory).initialize()
            with patch.object(module, 'RERANK_ENABLED', False):
                first = backend.retrieve('fact', method='keyword')
                store.publish('b' * 32)
                backend.refresh_collection()
                self.assertFalse(backend._bm25_corpora)
                second = backend.retrieve('fact', method='keyword')
                self.assertNotEqual(first[0]['text'], second[0]['text'])
                store.rollback()
                backend.refresh_collection()
                self.assertEqual(backend.retrieve('fact', method='keyword'), first)
            backend.close()

    def test_optional_neighbor_read_failure_preserves_primary_evidence(self):
        backend, _ = self.backend()
        backend.evidence_expansion = True
        backend.collection.get.side_effect = OSError('snapshot read failed')
        selected = [dict(id='code', source='doc', chunk_index=1, section_title='', text='```code```')]
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(backend._expand_evidence(selected, selected, 5, False), selected)
        self.assertIn('Evidence expansion unavailable', output.getvalue())
        backend.close()
