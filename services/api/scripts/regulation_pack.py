"""
The regulation pack: regulations every organization can search without uploading them.

    docker compose exec api python scripts/regulation_pack.py list
    docker compose exec api python scripts/regulation_pack.py share <regulation id>
    docker compose exec api python scripts/regulation_pack.py load <file> --title "..." [--category fire_safety] [--language ro] [--code "P 118-1/2025"]
    docker compose exec api python scripts/regulation_pack.py remove <regulation id>

`share` copies a regulation an organization has already indexed into the pack.
It sends nothing to the embedding model and costs nothing.

`load` indexes a file from disk (.docx, .pdf, .txt). It calls the embedding
model once per excerpt, which the provider bills, and sends each figure of the
file to the image embedding service (leave that out with --no-images).

    docker compose exec api python scripts/regulation_pack.py images <regulation id> <file>

`images` indexes, or indexes again, the figures of a shared regulation from its file.
Without a file it only sends the stored figures that still have no embedding.

An organization that has its own regulation with the same title keeps using
its own; the shared one is left out for it.
"""
import argparse
import asyncio
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0, "/app")

from sqlalchemy import func  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.models import KBChunk  # noqa: E402
from app.services import regulation_pack  # noqa: E402


def _line(db, source) -> str:
    excerpts = db.query(func.count(KBChunk.id)).filter(KBChunk.knowledge_source_id == source.id).scalar() or 0
    return f"{source.id}  {getattr(source.status, 'value', source.status):<10} {excerpts:>6} excerpts  {source.title}"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("share").add_argument("source_id", type=UUID)
    commands.add_parser("remove").add_argument("source_id", type=UUID)
    load = commands.add_parser("load")
    load.add_argument("file", type=Path)
    load.add_argument("--title", required=True)
    load.add_argument("--category", default="fire_safety")
    load.add_argument("--language", default="ro")
    load.add_argument("--code", default=None)
    load.add_argument("--no-images", action="store_true")
    images = commands.add_parser("images")
    images.add_argument("source_id", type=UUID)
    images.add_argument("file", type=Path, nargs="?")
    args = parser.parse_args(argv)

    db = SessionLocal()
    try:
        if args.command == "list":
            sources = regulation_pack.shared(db)
            print("\n".join(_line(db, s) for s in sources) if sources else "The pack is empty.")
        elif args.command == "share":
            print("Shared:", _line(db, regulation_pack.share_copy(db, args.source_id)))
        elif args.command == "load":
            source = asyncio.run(regulation_pack.load_file(
                db, args.file, args.title, args.category, args.language, args.code))
            print("Loaded:", _line(db, source))
            if not args.no_images and args.file.suffix.lower() in (".pdf", ".docx"):
                print("Figures indexed:", regulation_pack.index_images(db, source.id, args.file))
        elif args.command == "images" and args.file:
            print("Figures indexed:", regulation_pack.index_images(db, args.source_id, args.file))
        elif args.command == "images":
            result = regulation_pack.finish_images(db, args.source_id)
            print(f"Figures given an embedding: {result['done']}; still without one: {result['left']}")
        elif args.command == "remove":
            if not regulation_pack.remove(db, args.source_id):
                print("No shared regulation has that id.", file=sys.stderr)
                return 1
            print("Removed.")
        return 0
    except ValueError as error:
        print(f"Not done: {error}", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
