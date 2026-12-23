"""Compatibility alias for rag.models."""

import sys
from rag import models as _implementation

sys.modules[__name__] = _implementation
