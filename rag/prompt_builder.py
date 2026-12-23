"""Compatibility alias for rag.core.prompt_builder."""

import sys
from rag.core import prompt_builder as _implementation

sys.modules[__name__] = _implementation
