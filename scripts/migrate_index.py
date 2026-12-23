"""Explicit index migration (default) or rollback using the existing CLI."""

import sys
from pathlib import Path


def main(argv=None):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from ingest import main as ingest_main
    arguments = sys.argv[1:] if argv is None else argv
    return ingest_main(arguments or ["--migrate"])


if __name__ == "__main__":
    main()
