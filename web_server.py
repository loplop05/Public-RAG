"""Compatibility import and executable entry point for api.server."""

import sys
from api import server as _implementation

if __name__ == "__main__":
    _implementation.main()
else:
    sys.modules[__name__] = _implementation
