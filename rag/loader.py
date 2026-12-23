"""Compatibility alias for rag.core.loader."""

import sys
from rag.core import loader as _implementation

sys.modules[__name__] = _implementation
