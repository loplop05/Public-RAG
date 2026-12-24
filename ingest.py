"""Command-line indexing, explicit migration, and pointer-only rollback."""

import argparse
import json
from rag import config
from rag.infrastructure.manifest import IndexStore
from rag.services import IngestionService


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--migrate", action="store_true", help="Build a separate version without modifying the old database")
    operation.add_argument("--rollback", action="store_true", help="Activate the preceding index version")
    operation.add_argument("--cleanup", action="store_true", help="Preview retention cleanup of unreferenced generations")
    operation.add_argument("--recover", metavar="GENERATION", help="Reconcile interrupted ingestion without publishing")
    parser.add_argument("--apply", action="store_true", help="Explicitly delete eligible generations with --cleanup")
    parser.add_argument("--ack-reader-refresh", action="store_true",
                        help="With --recover, attest that all serving readers were refreshed or restarted")
    args = parser.parse_args(argv)
    if args.apply and not args.cleanup:
        parser.error("--apply requires --cleanup")
    if args.ack_reader_refresh and not args.recover:
        parser.error("--ack-reader-refresh requires --recover")
    service = IngestionService()
    if args.cleanup:
        result = IndexStore(service.storage).cleanup(keep=config.INDEX_RETENTION_COUNT,
                                                     days=config.INDEX_RETENTION_DAYS, apply=args.apply)
        print(json.dumps(result, indent=2))
        return result
    if args.recover:
        result = service.recover(args.recover, acknowledge_refresh=args.ack_reader_refresh)
        print(json.dumps({key: result.get(key) for key in
                          ("generation", "state", "publication", "documents_moved", "reader_refresh")}, indent=2))
        return result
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
