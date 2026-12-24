"""Real offline migration/refresh/rollback in a disposable canonical-storage copy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def inventory(folder):
    return {path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in folder.rglob('*') if path.is_file()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--storage', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    from dotenv import dotenv_values
    for key in list(os.environ):
        if key.startswith(('RAG_', 'OPENAI_')) or key == 'EMBEDDING_MODEL':
            del os.environ[key]
    os.environ.update(dotenv_values(ROOT / '.env.example'))
    os.environ.update(PYTHON_DOTENV_DISABLED='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', RAG_RERANK_ENABLED='false')
    from rag.core.retriever import Retriever
    from rag.services import IngestionService
    from rag.infrastructure.manifest import IndexStore, IndexVersionError, write_json

    original = args.storage.resolve()
    protected = inventory(original)
    original_store = IndexStore(original)
    manifest = json.loads((original_store.active_path() / 'manifest.json').read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory(prefix='public-rag-phase3-lifecycle-') as directory:
        temporary = Path(directory).resolve()
        assert temporary.is_relative_to(Path(tempfile.gettempdir()).resolve())
        storage, processed, raw = temporary / 'storage', temporary / 'processed', temporary / 'raw'
        shutil.copytree(original, storage)
        shutil.copytree(Path(manifest['config']['processed_dir']), processed)
        raw.mkdir()
        os.environ.update(RAG_STORAGE_DIR=str(storage), RAG_PROCESSED_DIR=str(processed), RAG_DOCS_DIR=str(raw))
        store = IndexStore(storage)
        previous_generation = store.state()['active']
        previous_files = inventory(store.active_path())
        document_files = inventory(processed)
        backend = Retriever(storage).initialize()
        readers = [backend._reader]
        try:
            before = backend.get_chunk_export()
            before_output = backend.retrieve('python file', k=1000, method='keyword')
            service = IngestionService(storage, raw, processed)
            migration = service.ingest(migrate=True, timeout=180)
            assert migration['generation'] != previous_generation
            backend.refresh_collection()
            readers.append(backend._reader)
            assert not backend._bm25_corpora and not backend._evidence_neighbors
            after = backend.get_chunk_export()
            assert after['documents'] == before['documents']
            assert backend.retrieve('python file', k=1000, method='keyword') == before_output
            # Only the private copy is corrupted; its live snapshot remains valid.
            active_manifest = store.active_path() / 'manifest.json'
            active_manifest.write_text('invalid generation', encoding='utf-8')
            live_reader, live_cache = backend._reader, backend._bm25_corpora[None]
            try:
                backend.refresh_collection()
                raise AssertionError('damaged generation accepted')
            except IndexVersionError:
                pass
            assert backend._reader is live_reader and backend._bm25_corpora[None] is live_cache
            assert backend.retrieve('python file', k=1000, method='keyword') == before_output
            assert service.rollback() == previous_generation
            backend.refresh_collection()
            readers.append(backend._reader)
            assert not backend._bm25_corpora
            assert backend.retrieve('python file', k=1000, method='keyword') == before_output
            pointer = store.state()
            write_json(storage / 'active-index.json', dict(active='c' * 32, history=[]))
            try:
                backend.refresh_collection()
                raise AssertionError('missing generation accepted')
            except IndexVersionError:
                pass
            write_json(storage / 'active-index.json', pointer)
            assert inventory(store.active_path()) == previous_files
            assert inventory(processed) == document_files
        finally:
            backend.close()
        assert all(reader.client is None and reader.temporary is None for reader in readers)
        result = dict(status='passed', real_offline_migration=True, chunks=after['total_chunks'], documents=after['total_documents'],
                      export_and_keyword_outputs_exact=True, corrupt_and_missing_generation_refused=True,
                      failed_refresh_retains_live_cache=True, rollback_and_refresh_exact=True, reader_snapshots_cleaned=len(readers),
                      original_generation_files_unchanged=True, copied_documents_unchanged=len(document_files))
    assert inventory(original) == protected
    result['retained_canonical_files_unchanged'] = len(protected)
    with args.output.open('x', encoding='utf-8') as handle:
        json.dump(result, handle, indent=2)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
