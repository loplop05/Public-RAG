"""Small shared runtime settings used by retrieval and evaluation."""

import math
import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")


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
