"""Look the quotes of rules up in an organization's knowledge base."""
import logging
from typing import Any, Dict, Iterable, List, Tuple

from app.grounding.findings import _normalise

logger = logging.getLogger(__name__)


def find_quotes(quotes: Iterable[str], documents: List[Tuple[str, str]]) -> Dict[str, Dict[str, Any]]:
    """
    For each quote, whether it stands word for word in one of the documents
    (title, text), forgiving only spacing, case, diacritics and punctuation.
    Returns quote -> {"verified": True, "source": title} or {"verified": False}.
    """
    wanted = {quote: _normalise(quote) for quote in quotes}
    found: Dict[str, Dict[str, Any]] = {quote: {"verified": False} for quote in wanted}
    pending = {quote for quote, text in wanted.items() if text}
    for title, text in documents:
        if not pending:
            break
        body = _normalise(text)
        for quote in list(pending):
            if wanted[quote] in body:
                found[quote] = {"verified": True, "source": title}
                pending.discard(quote)
    return found


def lookup(db: Any, org_id: Any, quotes: Iterable[str]) -> Dict[str, Dict[str, Any]]:
    """
    `find_quotes` over every indexed chunk of the organization. A failure
    counts as not found: the caller must not lose its findings over it.
    """
    quotes = list(dict.fromkeys(quotes))
    if not quotes:
        return {}
    try:
        from app.models import KBChunk, KnowledgeSource
        from app.services.regulation_pack import readable_by
        rows = (
            db.query(KnowledgeSource.title, KBChunk.chunk_text)
            .join(KBChunk, KBChunk.knowledge_source_id == KnowledgeSource.id)
            .filter(readable_by(org_id), KnowledgeSource.is_deleted == False)  # noqa: E712  own and shared
            .order_by(KBChunk.knowledge_source_id, KBChunk.chunk_index)
            .all()
        )
    except Exception as error:
        logger.warning(f"Citation lookup failed: {error}")
        return {quote: {"verified": False} for quote in quotes}
    return find_quotes(quotes, [(title, text or "") for title, text in rows])
