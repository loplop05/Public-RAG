"""Compatibility alias for rag.core.chunker."""

import sys
from rag.core import chunker as _implementation

sys.modules[__name__] = _implementation
