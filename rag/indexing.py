"""Compatibility alias and worker entry point for the ingestion workflow."""

import sys
from rag.services import ingestion_service as _implementation

if __name__ == "__main__":
    _implementation.worker_main()
else:
    sys.modules[__name__] = _implementation
