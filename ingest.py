"""Command-line indexing, explicit migration, and pointer-only rollback."""

import argparse
from rag import config
from rag.index_store import IndexStore
from rag.indexing import ingest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--migrate", action="store_true", help="Build a separate version without modifying the old database")
    operation.add_argument("--rollback", action="store_true", help="Activate the preceding index version")
    args = parser.parse_args(argv)
    if args.rollback:
        generation = IndexStore(config.STORAGE_DIR).rollback()
        print("Active index:", generation or "legacy")
        return generation
    result = ingest(migrate=args.migrate)
    print(result["log"], end="")
    print("Active index:", result["generation"])
    return result


if __name__ == "__main__":
    main()
