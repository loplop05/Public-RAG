"""Lazy local Sentence Transformers embeddings with unchanged encode options."""


class SentenceTransformerEmbeddings:
    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None

    def encode(self, texts, *, normalize_embeddings=True):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        return self._model.encode(texts, normalize_embeddings=normalize_embeddings)
