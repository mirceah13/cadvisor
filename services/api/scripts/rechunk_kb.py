"""
Read every knowledge base document again and rebuild its chunks.

Run after a change to how documents are read or cut (for example, tables kept
under their captions):

    docker compose exec api python scripts/rechunk_kb.py

All or nothing per source: the document is read, cut and embedded first, and
the stored chunks are replaced in one transaction only if every new chunk got
a vector. Images extracted from the document are not touched.
"""
import asyncio
import os
import sys

sys.path.insert(0, "/app")

from app.core.database import SessionLocal  # noqa: E402
from app.models import File, KBChunk, KnowledgeSource  # noqa: E402
from app.services.chunking import ChunkingStrategy  # noqa: E402
from app.services.embeddings import EmbeddingService  # noqa: E402
from app.tasks.kb import _extract_text_from_file  # noqa: E402


def rechunk(db, service, source) -> bool:
    file = db.query(File).filter(File.id == source.file_id).first()
    if not file or file.org_id != source.org_id:
        print(f"  skipped: no file for '{source.title}'")
        return True
    text, path = _extract_text_from_file(file)
    try:
        os.unlink(path)
    except OSError:
        pass
    strategy = ChunkingStrategy.name_for_category(source.category)
    metadata = {"source_id": str(source.id), "source_type": source.source_type,
                "title": source.title, "category": source.category}
    chunks = ChunkingStrategy.by_name(strategy).chunk_text(text, metadata)
    old = db.query(KBChunk).filter(KBChunk.knowledge_source_id == source.id).count()
    print(f"  '{source.title[:60]}': {len(text)} characters, {old} chunks now, {len(chunks)} after")
    if not chunks:
        print("  nothing could be read; left as it was")
        return False
    vectors = asyncio.run(service.generate_embeddings_batch([c.text for c in chunks], batch_size=100))
    failed = sum(1 for v in vectors if not v or len(v) != service.dimension)
    if failed:
        print(f"  {failed} chunks could not be embedded; left as it was")
        return False
    db.query(KBChunk).filter(KBChunk.knowledge_source_id == source.id).delete(synchronize_session=False)
    for chunk, vector in zip(chunks, vectors):
        db.add(KBChunk(
            knowledge_source_id=source.id, org_id=source.org_id, chunk_index=chunk.chunk_index,
            chunk_text=chunk.text, embedding=vector,
            chunk_metadata={**chunk.metadata, "start_char": chunk.start_char,
                            "end_char": chunk.end_char, "length": len(chunk.text)},
        ))
    db.commit()
    print(f"  replaced {old} chunks with {len(chunks)}")
    return True


def main() -> int:
    db = SessionLocal()
    service = EmbeddingService()
    try:
        sources = db.query(KnowledgeSource).filter(
            KnowledgeSource.source_type == "document", KnowledgeSource.file_id.isnot(None)
        ).all()
        print(f"{len(sources)} document sources, embedding with {service.provider}:{service.model}")
        ok = True
        for source in sources:
            try:
                ok = rechunk(db, service, source) and ok
            except Exception as error:  # one bad document must not stop the rest
                db.rollback()
                print(f"  failed on '{source.title[:60]}': {error}")
                ok = False
        return 0 if ok else 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
