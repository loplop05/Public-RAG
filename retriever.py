
import chromadb
import os
import re
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer  # type: ignore[import-not-found]

load_dotenv()

# Same configuration used during ingestion
MODEL_NAME = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
DB_PATH = os.path.join(os.getenv("RAG_STORAGE_DIR", "storage"), "chroma")
COLLECTION_NAME = os.getenv("RAG_COLLECTION", "rag_documents_v1")

# Initialize once
model = SentenceTransformer(MODEL_NAME)
client = chromadb.PersistentClient(path=DB_PATH)
collection = client.get_collection(name=COLLECTION_NAME)

STOP_WORDS = {
    "what", "when", "where", "which", "who", "how", "does", "do",
    "is", "are", "the", "a", "an", "of", "for", "to", "in", "on",
    "and", "or", "can", "i", "my", "with", "about"
}


def _terms(value: str) -> set[str]:
    return {
        term for term in re.findall(r"[a-z0-9]+", value.lower())
        if term not in STOP_WORDS and len(term) > 1
    }


def retrieve(question: str, k: int = 3, source: str | None = None):
    if not question.strip():
        return []

    if k < 1:
        raise ValueError("k must be at least 1")

    if collection.count() == 0:
        return []

    # 1. Embed ONLY the question
    question_vector = model.encode(
        question,
        normalize_embeddings=True
    ).tolist()

    # Retrieve every small document chunk so exact words can beat a merely
    # related semantic match. This is simple and works well for local indexes.
    options = {
        "query_embeddings": [question_vector],
        "n_results": collection.count(),
        "include": ["documents", "metadatas", "distances"]
    }

    # Optional: search only one source document
    if source is not None:
        options["where"] = {"source": source}

    # 3. Search existing stored vectors
    results = collection.query(**options)

    # 4. Convert database output into useful records
    chunks = []
    question_terms = _terms(question)

    for i, chunk_id in enumerate(results["ids"][0]):
        metadata = results["metadatas"][0][i] or {}

        chunks.append({
            "id": chunk_id,
            "text": results["documents"][0][i],
            "source": metadata.get("source", "unknown"),
            "distance": results["distances"][0][i],
            "chunk_index": metadata.get("chunk_index", i),
        })

    for chunk in chunks:
        matching_terms = question_terms & _terms(chunk["text"])
        keyword_score = len(matching_terms) / max(len(question_terms), 1)
        semantic_score = max(0.0, 1.0 - chunk["distance"] / 2.0)
        chunk["score"] = keyword_score * 0.7 + semantic_score * 0.3

    chunks.sort(key=lambda chunk: chunk["score"], reverse=True)
    min_score = float(os.getenv("RAG_MIN_SCORE", "0.3"))
    return [chunk for chunk in chunks[:k] if chunk["score"] >= min_score]
