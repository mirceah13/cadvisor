"""
Shared regulations: the pack every organization can search without uploading it.

A shared regulation is a knowledge source with no organization. It is indexed
once for the whole installation, read by every organization, and changed by
nobody through the API (only by scripts/regulation_pack.py).

An organization's own copy wins: a shared regulation is left out for an
organization that has uploaded a regulation with the same title, so nothing
is found or quoted twice.
"""
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import and_, exists, func, or_
from sqlalchemy.orm import Session, aliased

from app.models import KBChunk, KBSourceStatus, KnowledgeSource

logger = logging.getLogger(__name__)


def is_shared(source: KnowledgeSource) -> bool:
    return source.org_id is None


def readable_by(org_id: UUID):
    """Filter on KnowledgeSource: the organization's own regulations, and the shared ones it has no copy of."""
    own = aliased(KnowledgeSource)
    has_own_copy = exists().where(
        own.org_id == org_id, own.is_deleted == False,  # noqa: E712
        func.lower(func.trim(own.title)) == func.lower(func.trim(KnowledgeSource.title)))
    return or_(
        KnowledgeSource.org_id == org_id,
        and_(KnowledgeSource.org_id.is_(None), KnowledgeSource.is_deleted == False,  # noqa: E712
             KnowledgeSource.status == KBSourceStatus.INDEXED, ~has_own_copy),
    )


def shared(db: Session) -> List[KnowledgeSource]:
    return db.query(KnowledgeSource).filter(
        KnowledgeSource.org_id.is_(None), KnowledgeSource.is_deleted == False  # noqa: E712
    ).order_by(KnowledgeSource.created_at).all()


def _existing(db: Session, title: str) -> Optional[KnowledgeSource]:
    return next((s for s in shared(db) if s.title.strip().lower() == title.strip().lower()), None)


def _new(db: Session, title: str, category: str, language: str, standard_code: Optional[str],
         origin: Dict[str, Any]) -> KnowledgeSource:
    if _existing(db, title):
        raise ValueError(f"'{title}' is already in the pack; remove it first to load it again")
    source = KnowledgeSource(
        org_id=None, uploaded_by=None, title=title.strip(), source_type="document", category=category,
        language=language, standard_code=standard_code, jurisdiction="RO" if language == "ro" else None,
        status=KBSourceStatus.PROCESSING, meta_data={"pack": origin},
    )
    db.add(source)
    db.flush()
    return source


def read_text(path: Path) -> str:
    """The text of a regulation file on disk (.docx, .pdf or plain text)."""
    from app.services.cad_parser import DOCXParser, PDFParser
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return DOCXParser().parse(str(path)).get("text", "")
    if suffix == ".pdf":
        read = PDFParser().parse(str(path))
        return read.get("reading_text") or read.get("text", "")
    if suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8")
    raise ValueError(f"Unsupported file type: {suffix}")


async def load_file(db: Session, path: Path, title: str, category: str = "fire_safety", language: str = "ro",
                    standard_code: Optional[str] = None) -> KnowledgeSource:
    """
    Index a regulation file as a shared regulation. This calls the embedding
    model once per excerpt, which is billed by the provider.
    """
    from app.services.chunking import ChunkingStrategy
    from app.services.knowledge_base import KnowledgeBaseService

    text = read_text(path)
    if len(text) < 50:
        raise ValueError("No text could be read from the file")
    source = _new(db, title, category, language, standard_code, {"loaded_from": path.name})
    db.commit()
    try:
        await KnowledgeBaseService(db).ingest_document(source.id, text, ChunkingStrategy.name_for_category(category))
        indexed = db.query(func.count(KBChunk.id)).filter(KBChunk.knowledge_source_id == source.id).scalar() or 0
        if not indexed:
            raise ValueError("No excerpt could be indexed")
    except Exception:
        db.rollback()
        db.query(KnowledgeSource).filter(KnowledgeSource.id == source.id).delete()
        db.commit()
        raise
    source = db.query(KnowledgeSource).filter(KnowledgeSource.id == source.id).one()
    source.status = KBSourceStatus.INDEXED
    db.commit()
    return source


_MIME = {".pdf": "application/pdf",
         ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def index_images(db: Session, source_id: UUID, path: Path) -> int:
    """
    Index the figures of a shared regulation from its file, replacing any it had.
    Each figure is sent to the image embedding service and stored; returns how many were kept.
    """
    from types import SimpleNamespace
    from sqlalchemy.orm.attributes import flag_modified
    from app.models import KBImage
    from app.tasks.kb import _process_document_images

    source = db.query(KnowledgeSource).filter(KnowledgeSource.id == source_id, KnowledgeSource.org_id.is_(None)).first()
    if not source:
        raise ValueError("No shared regulation has that id")
    mime = _MIME.get(path.suffix.lower())
    if not mime or not path.exists():
        raise ValueError("Figures can be read from a .pdf or .docx file")
    _remove_images(db, source.id)
    stored = _process_document_images(source, SimpleNamespace(filename=path.name, mime_type=mime), db, str(path))
    embedded = db.query(func.count(KBImage.id)).filter(
        KBImage.knowledge_source_id == source.id, KBImage.visual_embedding.isnot(None)).scalar() or 0
    source.meta_data = {**(source.meta_data or {}), "images_count": stored, "images_embedded": embedded}
    flag_modified(source, "meta_data")
    db.commit()
    return stored


def finish_images(db: Session, source_id: UUID, embed=None, fetch=None) -> Dict[str, int]:
    """
    Give an embedding to the stored figures of a shared regulation that have none, for
    instance after the embedding service refused part of a run. Figures that have one are
    not sent again. Stops after three refusals in a row. Returns {"done", "left"}.
    """
    from sqlalchemy.orm.attributes import flag_modified
    from app.models import KBImage

    source = db.query(KnowledgeSource).filter(KnowledgeSource.id == source_id, KnowledgeSource.org_id.is_(None)).first()
    if not source:
        raise ValueError("No shared regulation has that id")
    if embed is None or fetch is None:
        from app.services.storage import StorageService
        from app.services.visual_embeddings import VisualEmbeddingService
        storage = StorageService()
        embed = embed or VisualEmbeddingService().generate_image_embedding

        def fetch(key, _client=storage.client, _bucket=storage.bucket_name):      # noqa: F811
            response = _client.get_object(_bucket, key)
            try:
                return response.read()
            finally:
                response.close()
    waiting = (db.query(KBImage)
               .filter(KBImage.knowledge_source_id == source.id, KBImage.visual_embedding.is_(None),
                       KBImage.format.notin_([".emf", ".wmf", ".svg"]))
               .order_by(KBImage.image_index).all())
    done = refused = 0
    for image in waiting:
        vector = embed(fetch(image.storage_key))
        if vector is None:
            refused += 1
            if refused >= 3:
                break
            continue
        refused = 0
        image.visual_embedding = vector
        done += 1
        if done % 10 == 0:
            db.commit()
    db.commit()         # save the last ones before counting
    embedded = db.query(func.count(KBImage.id)).filter(
        KBImage.knowledge_source_id == source.id, KBImage.visual_embedding.isnot(None)).scalar() or 0
    source.meta_data = {**(source.meta_data or {}), "images_embedded": embedded}
    flag_modified(source, "meta_data")
    db.commit()
    return {"done": done, "left": len(waiting) - done}


def _remove_images(db: Session, source_id: UUID) -> None:
    """A regulation's figures, out of the index and out of storage."""
    from app.models import KBImage
    images = db.query(KBImage).filter(KBImage.knowledge_source_id == source_id).all()
    if not images:
        return
    try:
        from app.services.storage import StorageService
        storage = StorageService()
        for image in images:
            try:
                storage.client.remove_object(storage.bucket_name, image.storage_key)
            except Exception:
                pass
    except Exception:
        pass
    for image in images:
        db.delete(image)
    db.commit()


def share_copy(db: Session, source_id: UUID) -> KnowledgeSource:
    """
    Put a copy of a regulation that is already indexed into the pack. Nothing
    is sent to the embedding model: the excerpts and their vectors are copied.
    Images are not copied. The original stays with its organization.
    """
    original = db.query(KnowledgeSource).filter(KnowledgeSource.id == source_id).first()
    if not original or original.is_deleted:
        raise ValueError("No such regulation")
    if original.org_id is None:
        raise ValueError("That regulation is already shared")
    if getattr(original.status, "value", original.status) != "indexed":
        raise ValueError("Only an indexed regulation can be shared")
    source = _new(db, original.title, original.category, original.language, original.standard_code,
                  {"copied_from": str(original.id)})
    copied = 0
    for chunk in db.query(KBChunk).filter(KBChunk.knowledge_source_id == original.id).order_by(KBChunk.chunk_index):
        if chunk.embedding is None:
            continue
        db.add(KBChunk(knowledge_source_id=source.id, org_id=None, chunk_index=chunk.chunk_index,
                       chunk_text=chunk.chunk_text, embedding=chunk.embedding,
                       chunk_metadata={**(chunk.chunk_metadata or {}), "source_id": str(source.id)}))
        copied += 1
    if not copied:
        db.rollback()
        raise ValueError("That regulation has no indexed excerpts")
    source.status = KBSourceStatus.INDEXED
    db.commit()
    return source


def remove(db: Session, source_id: UUID) -> bool:
    """Take a regulation out of the pack, with its excerpts. Only shared ones can be removed here."""
    source = db.query(KnowledgeSource).filter(KnowledgeSource.id == source_id, KnowledgeSource.org_id.is_(None)).first()
    if not source:
        return False
    _remove_images(db, source.id)
    db.delete(source)
    db.commit()
    return True
