import unittest
from unittest.mock import Mock
from rag.core.retriever import Retriever
from rag.core.prompt_builder import build_context


class EvidenceExpansionTests(unittest.TestCase):
    def setup_backend(self):
        backend = Retriever(evidence_expansion=True)
        anchor = dict(id='code', source='guide.md', chunk_index=4, section_title='', text='```example\nprocess(resource)\n```', score=0.8)
        support = dict(id='intro', source='guide.md', chunk_index=3, section_title='Resource use', text='## Resource use\nUse the scoped operation to release resources:', score=0.1)
        backend.collection = Mock()
        backend.collection.get.return_value = dict(ids=['intro', 'code'], documents=[support['text'], anchor['text']],
            metadatas=[dict(source='guide.md', chunk_index=3, section_title='Resource use'), dict(source='guide.md', chunk_index=4)])
        return backend, anchor, support

    def test_general_structural_support_preserves_ids_scores_citations_and_k(self):
        backend, anchor, support = self.setup_backend()
        result = backend._expand_evidence([anchor], [anchor, support], 5, False)
        self.assertEqual(result[0], anchor)
        self.assertEqual(result[1]['score'], 0.1)
        self.assertEqual(result[1]['supports_chunk_id'], 'code')
        context, sources = build_context(result)
        self.assertEqual([source['chunk_index'] for source in sources], [4, 3])
        self.assertIn(support['text'], context)
        self.assertEqual(backend._expand_evidence([anchor], [anchor, support], 1, False), [anchor])

    def test_baseline_empty_noncode_and_existing_support_do_not_expand(self):
        backend, anchor, support = self.setup_backend()
        self.assertEqual(backend._expand_evidence([], [anchor, support], 5, False), [])
        self.assertEqual(backend._expand_evidence([support], [anchor, support], 5, False), [support])
        self.assertEqual(backend._expand_evidence([anchor, support], [anchor, support], 5, False), [anchor, support])
        backend.evidence_expansion = False
        self.assertEqual(backend._expand_evidence([anchor], [anchor, support], 5, False), [anchor])

    def test_missing_ambiguous_or_noninteger_indices_are_rejected(self):
        for value in (None, '4', True):
            backend, anchor, support = self.setup_backend()
            backend.collection.get.return_value['metadatas'][1]['chunk_index'] = value
            self.assertEqual(backend._expand_evidence([anchor], [anchor, support], 5, False), [anchor])
        backend, anchor, support = self.setup_backend()
        raw = backend.collection.get.return_value
        raw['ids'].append('ambiguous'); raw['documents'].append('other'); raw['metadatas'].append(raw['metadatas'][0])
        self.assertEqual(backend._expand_evidence([anchor], [anchor, support], 5, False), [anchor])

    def test_heading_boundary_and_unavailable_candidates_are_respected(self):
        backend, anchor, support = self.setup_backend()
        self.assertEqual(backend._expand_evidence([anchor], [anchor], 5, False), [anchor])
        backend, anchor, support = self.setup_backend()
        backend.collection.get.return_value['documents'][0] = 'Unrelated prose.'
        self.assertEqual(backend._expand_evidence([anchor], [anchor, support], 5, False), [anchor])

    def test_neighbor_metadata_is_cached_and_invalidated_on_refresh_and_close(self):
        backend, anchor, support = self.setup_backend()
        for _ in range(3):
            backend._expand_evidence([anchor], [anchor, support], 5, False)
        backend.collection.get.assert_called_once()
        backend._reader_factory = Mock(return_value=Mock())
        backend.refresh_collection()
        self.assertFalse(backend._evidence_neighbors)
        backend.close()
        self.assertFalse(backend._evidence_neighbors)

    def test_source_cap_and_configuration_validation(self):
        backend, anchor, support = self.setup_backend()
        selected = [anchor, dict(anchor, id='other1', chunk_index=8), dict(anchor, id='other2', chunk_index=9)]
        self.assertEqual(backend._expand_evidence(selected, [anchor, support], 5, False), selected)
        with self.assertRaises(ValueError):
            Retriever(evidence_expansion='true')

    def test_long_tail_code_cannot_expand_comprehensive_evidence(self):
        backend, anchor, support = self.setup_backend()
        for count in (1, 5):
            primary = [dict(support, id=f'primary-{i}') for i in range(count)]
            selected = primary + [anchor]
            self.assertEqual(backend._expand_evidence(selected, selected + [support], 1000, True), selected)
        backend.collection.get.assert_not_called()
