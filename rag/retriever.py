"""Compatibility alias for rag.core.retriever."""

import sys
from rag.core import retriever as _implementation

sys.modules[__name__] = _implementation
