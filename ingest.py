"""Command-line indexing, explicit migration, and pointer-only rollback."""

import argparse
from rag.services import IngestionService


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--migrate", action="store_true", help="Build a separate version without modifying the old database")
    operation.add_argument("--rollback", action="store_true", help="Activate the preceding index version")
    args = parser.parse_args(argv)
    service = IngestionService()
    if args.rollback:
        generation = service.rollback()
        print("Active index:", generation or "legacy")
        return generation
    result = service.ingest(migrate=args.migrate)
    print(result["log"], end="")
    print("Active index:", result["generation"])
    return result


if __name__ == "__main__":
    main()
