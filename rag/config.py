"""Shared startup settings for ingestion, retrieval, generation and evaluation.

Load the repository .env once without overriding the process environment.
Keep the established defaults and parsing rules; restart after changing settings.
"""

import math
import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
if os.getenv("RAG_LOAD_DOTENV", "true").lower() == "true":
    load_dotenv(dotenv_path=ENV_FILE)


def _positive_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be an integer") from error
    if value < 1:
        raise ValueError(f"{name} must be at least 1")
    return value


def _bounded_float(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be a number") from error
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be between 0 and 1")
    return value


def resolve_project_path(env_name: str, default: str) -> Path:
    path = Path(os.getenv(env_name) or default)
    return path if path.is_absolute() else PROJECT_ROOT / path


RAG_TOP_K = _positive_int("RAG_TOP_K", 5)
RAG_MIN_SCORE = _bounded_float("RAG_MIN_SCORE", 0.3)
RAG_COMPREHENSIVE_MIN_SCORE = _bounded_float(
    "RAG_COMPREHENSIVE_MIN_SCORE", 0.2
)


# Shared settings retain the original parsing, fallback and clamping rules.
RAW_DOCS = resolve_project_path("RAG_DOCS_DIR", "data/raw")
PROCESSED_DOCS = resolve_project_path("RAG_PROCESSED_DIR", "data/processed")
CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", "180"))
OVERLAP = int(os.getenv("RAG_CHUNK_OVERLAP", "30"))

MODEL_NAME = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
STORAGE_DIR = resolve_project_path("RAG_STORAGE_DIR", "storage")
# Applied only by the explicit administrative cleanup command.
INDEX_RETENTION_COUNT = _positive_int("RAG_INDEX_RETENTION_COUNT", 3)
INDEX_RETENTION_DAYS = _positive_int("RAG_INDEX_RETENTION_DAYS", 7)
DB_PATH = str(STORAGE_DIR / "chroma")
COLLECTION_NAME = os.getenv("RAG_COLLECTION", "rag_documents_v1")

DEFAULT_SEARCH_MODE = (os.getenv("RAG_SEARCH_MODE") or "hybrid").strip().lower()
HYBRID_SEMANTIC_WEIGHT = float(os.getenv("RAG_HYBRID_SEMANTIC_WEIGHT", "0.65"))
if not 0 <= HYBRID_SEMANTIC_WEIGHT <= 1:
    raise ValueError("RAG_HYBRID_SEMANTIC_WEIGHT must be between 0 and 1")
RERANK_ENABLED = (os.getenv("RAG_RERANK_ENABLED") or "true").strip().lower() in {
    "1", "true", "yes", "on"
}
RERANK_MODEL_NAME = os.getenv(
    "RAG_RERANK_MODEL",
    "cross-encoder/ms-marco-MiniLM-L-6-v2",
)
RERANK_CANDIDATES = max(int(os.getenv("RAG_RERANK_CANDIDATES", "10")), 1)
# Zero preserves exhaustive retrieval. Positive values are opt-in quality/latency
# tradeoffs; comprehensive queries and requests larger than the budget bypass it.
SEMANTIC_CANDIDATE_LIMIT = int(os.getenv("RAG_SEMANTIC_CANDIDATE_LIMIT", "0"))
if SEMANTIC_CANDIDATE_LIMIT < 0:
    raise ValueError("RAG_SEMANTIC_CANDIDATE_LIMIT must be zero or positive")
EVIDENCE_EXPANSION = (os.getenv("RAG_EVIDENCE_EXPANSION") or "false").strip().lower() in {"1", "true", "yes", "on"}
MAX_CHUNKS_PER_SOURCE = max(int(os.getenv("RAG_MAX_CHUNKS_PER_SOURCE", "3")), 0)
RERANK_MIN_SCORE = (
    float(os.getenv("RAG_RERANK_MIN_SCORE"))
    if os.getenv("RAG_RERANK_MIN_SCORE") not in {None, ""}
    else None
)
RERANK_RELATIVE_CUTOFF = max(
    float(os.getenv("RAG_RERANK_RELATIVE_CUTOFF", "2.0")),
    0.0,
)

MODEL = (os.getenv("OPENAI_MODEL") or "gpt-4o-mini").strip()
# Independent of retrieval k/candidate limits and completion output limits.
# Zero retains the existing complete context; positive budgets are opt-in.
GENERATION_CONTEXT_TOKENS = int(os.getenv("RAG_GENERATION_CONTEXT_TOKENS", "0"))
if GENERATION_CONTEXT_TOKENS < 0:
    raise ValueError("RAG_GENERATION_CONTEXT_TOKENS must be zero or positive")
MAX_OUTPUT_TOKENS = int(os.getenv("OPENAI_MAX_OUTPUT_TOKENS") or "512")
RETRY_MAX_OUTPUT_TOKENS = max(
    int(os.getenv("OPENAI_RETRY_MAX_OUTPUT_TOKENS") or "2048"),
    MAX_OUTPUT_TOKENS,
)
TEMPERATURE = float(os.getenv("OPENAI_TEMPERATURE") or "0.2")
API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
BASE_URL = (os.getenv("OPENAI_BASE_URL") or "").strip()

FULL_EVAL_CACHE_PATH = PROJECT_ROOT / "storage" / "answer_evaluation_cache.json"
EVALUATION_HISTORY_PATH = PROJECT_ROOT / "storage" / "evaluation_history.jsonl"
FULL_EVAL_DELAY = max(float(os.getenv("RAG_FULL_EVAL_DELAY", "0.25")), 0.0)
FULL_EVAL_RETRIES = max(int(os.getenv("RAG_FULL_EVAL_RETRIES", "2")), 0)


def evaluation_model() -> str:
    """Preserve the evaluator's optional raw model-name fallback."""
    return os.getenv("OPENAI_MODEL") or ""
