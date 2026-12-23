"""Lazy local CrossEncoder adapter; scoring options are supplied unchanged."""


class CrossEncoderReranker:
    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None

    def predict(self, pairs, *, show_progress_bar=False):
        if self._model is None:
            from sentence_transformers import CrossEncoder
            self._model = CrossEncoder(self.model_name)
        return self._model.predict(pairs, show_progress_bar=show_progress_bar)
