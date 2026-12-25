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
        return PDFParser().parse(str(path)).get("text", "")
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
    db.delete(source)
    db.commit()
    return True
