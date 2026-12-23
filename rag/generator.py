"""Compatibility alias for rag.infrastructure.llm_client."""

import sys
from rag.infrastructure import llm_client as _implementation

sys.modules[__name__] = _implementation
