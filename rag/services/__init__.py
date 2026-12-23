"""Application services; imports do not initialize infrastructure."""

__all__ = ["RAGService", "IngestionService"]


def __getattr__(name):
    if name == "RAGService":
        from .rag_service import RAGService
        return RAGService
    if name == "IngestionService":
        from .ingestion_service import IngestionService
        return IngestionService
    raise AttributeError(name)
