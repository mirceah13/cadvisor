"""
Re-embed every stored knowledge base chunk with the configured embedding model.

Run after changing EMBEDDING_PROVIDER or the embedding model, because vectors
from different models cannot be compared:

    docker compose exec api python scripts/reembed_kb.py

All or nothing: every chunk is embedded first, and the stored vectors are only
replaced if none failed. The chunk text is not touched.
"""
import asyncio
import sys

sys.path.insert(0, "/app")

from app.core.database import SessionLocal  # noqa: E402
from app.models import KBChunk  # noqa: E402
from app.services.embeddings import EmbeddingService  # noqa: E402


def main() -> int:
    db = SessionLocal()
    service = EmbeddingService()
    try:
        rows = db.query(KBChunk.id, KBChunk.chunk_text).order_by(KBChunk.id).all()
        print(f"{len(rows)} chunks to embed with {service.provider}:{service.model}")
        if not rows:
            return 0
        vectors = asyncio.run(service.generate_embeddings_batch([r.chunk_text for r in rows], batch_size=100))
        failed = sum(1 for v in vectors if not v or len(v) != service.dimension)
        if failed:
            print(f"{failed} chunks could not be embedded; nothing was changed")
            return 1
        for row, vector in zip(rows, vectors):
            db.query(KBChunk).filter(KBChunk.id == row.id).update({"embedding": vector}, synchronize_session=False)
        db.commit()
        print(f"Replaced {len(rows)} vectors")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
