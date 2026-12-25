"""
Knowledge Base Service
Manages ingestion, storage, and retrieval of knowledge sources
"""

import logging
from typing import List, Optional, Dict, Any
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import func, text
from sqlalchemy.orm.attributes import flag_modified

from app.models import KnowledgeSource, KBChunk
from app.services.regulation_pack import readable_by
from app.services.storage import StorageService
from app.services.chunking import ChunkingService, ChunkingStrategy
from app.services.embeddings import EmbeddingService
from app.services.visual_embeddings import VisualEmbeddingService

logger = logging.getLogger(__name__)


class KnowledgeBaseService:
    """Service for managing knowledge base"""
    
    def __init__(self, db: Session):
        self.db = db
        self.storage = StorageService()
        self.embedding_service = EmbeddingService()
        self.visual_embedding_service = VisualEmbeddingService()
    
    async def ingest_document(
        self,
        source_id: UUID,
        text_content: str,
        chunking_strategy: str = "general"
    ) -> int:
        """
        Ingest document into knowledge base
        
        Args:
            source_id: KnowledgeSource ID
            text_content: Extracted text from document
            chunking_strategy: "general", "code_standards", or "technical_specs"
            
        Returns:
            Number of chunks created
        """
        # Get source record
        source = self.db.query(KnowledgeSource).filter(
            KnowledgeSource.id == source_id
        ).first()
        
        if not source:
            raise ValueError(f"KnowledgeSource {source_id} not found")

        # Delete existing chunks and images so re-processing starts clean
        deleted = self.db.query(KBChunk).filter(
            KBChunk.knowledge_source_id == source_id
        ).delete(synchronize_session=False)
        if deleted:
            logger.info(f"Deleted {deleted} existing chunks for source {source_id} before re-ingestion")
        try:
            from app.models import KBImage
            self.db.query(KBImage).filter(
                KBImage.knowledge_source_id == source_id
            ).delete(synchronize_session=False)
        except Exception:
            pass  # KBImage table may not exist yet
        self.db.commit()

        # Select chunking strategy
        if chunking_strategy == "code_standards":
            chunker = ChunkingStrategy.code_standards()
        elif chunking_strategy == "technical_specs":
            chunker = ChunkingStrategy.technical_specs()
        else:
            chunker = ChunkingStrategy.general_documents()
        
        # Chunk text
        metadata = {
            "source_id": str(source_id),
            "source_type": source.source_type,
            "title": source.title,
            "category": source.category
        }
        
        chunks = chunker.chunk_text(text_content, metadata)
        
        logger.info(f"Created {len(chunks)} chunks for source {source_id}")
        
        # Update progress: chunking complete
        source.meta_data = source.meta_data or {}
        source.meta_data["progress"] = {
            "stage": "embedding",
            "total_chunks": len(chunks),
            "processed_chunks": 0,
            "message": "Generating embeddings..."
        }
        flag_modified(source, "meta_data")
        self.db.commit()
        self.db.refresh(source)

        # Embed and save in batches so the progress bar advances in real time.
        # Each iteration: call Jina for one batch → save those chunks → commit → update %
        EMBED_BATCH = 50
        chunks_created = 0
        total_chunks = len(chunks)

        for batch_start in range(0, total_chunks, EMBED_BATCH):
            batch_chunks = chunks[batch_start: batch_start + EMBED_BATCH]
            batch_texts = [c.text for c in batch_chunks]

            batch_embeddings = await self.embedding_service.generate_embeddings_batch(
                batch_texts, batch_size=EMBED_BATCH
            )

            for chunk, embedding in zip(batch_chunks, batch_embeddings):
                if not embedding:
                    logger.warning(f"Failed to generate embedding for chunk {chunk.chunk_index}")
                    continue
                kb_chunk = KBChunk(
                    knowledge_source_id=source_id,
                    org_id=source.org_id,
                    chunk_index=chunk.chunk_index,
                    chunk_text=chunk.text,
                    embedding=embedding,
                    chunk_metadata={
                        **chunk.metadata,
                        "start_char": chunk.start_char,
                        "end_char": chunk.end_char,
                        "length": len(chunk.text)
                    }
                )
                self.db.add(kb_chunk)
                chunks_created += 1

            processed_so_far = min(batch_start + EMBED_BATCH, total_chunks)
            source.meta_data["progress"] = {
                "stage": "embedding",
                "total_chunks": total_chunks,
                "processed_chunks": processed_so_far,
                "message": f"Embedded {processed_so_far} of {total_chunks} chunks..."
            }
            flag_modified(source, "meta_data")
            self.db.commit()
            self.db.refresh(source)
            logger.info(f"Progress: {processed_so_far}/{total_chunks} chunks embedded for {source_id}")
        
        # Update source status
        source.status = "indexed"
        source.meta_data = source.meta_data or {}
        source.meta_data["chunks_count"] = chunks_created
        source.meta_data["progress"] = {
            "stage": "complete",
            "total_chunks": chunks_created,
            "processed_chunks": chunks_created,
            "message": "Processing complete"
        }
        flag_modified(source, "meta_data")
        
        self.db.commit()
        self.db.refresh(source)
        
        logger.info(f"Ingested {chunks_created} chunks for source {source_id} - Status: {source.status}")
        return chunks_created
    
    async def semantic_search(
        self,
        query: str,
        org_id: UUID,
        limit: int = 5,
        category: Optional[str] = None,
        min_similarity: float = 0.5
    ) -> List[Dict[str, Any]]:
        """
        Semantic search over knowledge base
        
        Args:
            query: Search query
            org_id: Organization ID
            limit: Maximum number of results
            category: Optional category filter
            min_similarity: Minimum cosine similarity threshold
            
        Returns:
            List of relevant chunks with similarity scores
        """
        # Generate query embedding
        query_embedding = await self.embedding_service.generate_embedding(query)
        
        if not query_embedding:
            logger.error("Failed to generate query embedding")
            return []
        
        # Build query with similarity calculation
        similarity_expr = (1 - KBChunk.embedding.cosine_distance(query_embedding))
        
        query_obj = self.db.query(
            KBChunk.id,
            KBChunk.chunk_text,
            KBChunk.chunk_index,
            KBChunk.chunk_metadata,
            KnowledgeSource.title,
            KnowledgeSource.source_type,
            KnowledgeSource.category,
            similarity_expr.label('similarity')
        ).join(
            KnowledgeSource,
            KBChunk.knowledge_source_id == KnowledgeSource.id
        ).filter(
            readable_by(org_id),
            KnowledgeSource.status == "indexed",
            similarity_expr >= min_similarity
        )
        
        # Apply category filter
        if category:
            query_obj = query_obj.filter(KnowledgeSource.category == category)
        
        # Order by similarity and limit
        query_obj = query_obj.order_by(similarity_expr.desc()).limit(limit)
        
        results = query_obj.all()
        
        # Format results
        formatted_results = []
        for result in results:
            formatted_results.append({
                "chunk_id": str(result.id),
                "content": result.chunk_text,
                "chunk_index": result.chunk_index,
                "similarity": float(result.similarity),
                "source": {
                    "title": result.title,
                    "type": result.source_type,
                    "category": result.category
                },
                "metadata": result.chunk_metadata or {}
            })
        
        logger.info(f"Found {len(formatted_results)} results for query: {query[:50]}...")
        return formatted_results

    async def semantic_search_images(
        self,
        query: str,
        org_id: UUID,
        limit: int = 5,
        category: Optional[str] = None,
        min_similarity: float = 0.4,
    ) -> List[Dict[str, Any]]:
        """
        Search knowledge base images by semantic similarity.

        Uses Jina CLIP to embed the *text* query into the same 768-dim space
        as the stored visual embeddings, then finds the most similar diagrams /
        figures via cosine distance in pgvector.

        Returns a list of matching images with OCR text, similarity score,
        source metadata, and a short-lived presigned URL for the image.
        """
        from app.models import KBImage

        # Embed query text using Jina CLIP (multimodal — text and image share the
        # same embedding space, so a text query can retrieve similar images).
        query_embedding = self.visual_embedding_service.generate_text_embedding(query)
        if not query_embedding:
            logger.warning("Could not generate visual query embedding; skipping image search")
            return []

        similarity_expr = (1 - KBImage.visual_embedding.cosine_distance(query_embedding))

        q = (
            self.db.query(
                KBImage.id,
                KBImage.storage_key,
                KBImage.ocr_text,
                KBImage.ocr_confidence,
                KBImage.image_index,
                KBImage.format,
                KBImage.width,
                KBImage.height,
                KBImage.image_metadata,
                KnowledgeSource.title,
                KnowledgeSource.category,
                similarity_expr.label("similarity"),
            )
            .join(KnowledgeSource, KBImage.knowledge_source_id == KnowledgeSource.id)
            .filter(
                readable_by(org_id),
                KnowledgeSource.status == "indexed",
                KBImage.visual_embedding.isnot(None),
                similarity_expr >= min_similarity,
            )
        )

        if category:
            q = q.filter(KnowledgeSource.category == category)

        rows = q.order_by(similarity_expr.desc()).limit(limit).all()

        results = []
        for row in rows:
            # Best-effort presigned URL — non-fatal if storage is unreachable
            presigned_url = None
            try:
                presigned_url = self.storage.generate_download_url(row.storage_key, expires_minutes=60)
            except Exception:
                pass

            ocr = (row.ocr_text or "").strip()
            results.append({
                "image_id": str(row.id),
                "similarity": float(row.similarity),
                "ocr_text": ocr,
                "has_text": bool(ocr),
                "image_index": row.image_index,
                "format": row.format,
                "width": row.width,
                "height": row.height,
                "presigned_url": presigned_url,
                "metadata": row.image_metadata or {},
                "source": {
                    "title": row.title,
                    "category": row.category,
                },
            })

        logger.info(
            f"Image search: {len(results)} matches for query '{query[:60]}' "
            f"(org={org_id}, category={category})"
        )
        return results

    def create_knowledge_source(
        self,
        org_id: UUID,
        title: str,
        source_type: str,
        category: str,
        uploaded_by: UUID,
        file_id: Optional[UUID] = None,
        url: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> KnowledgeSource:
        """
        Create a new knowledge source
        
        Args:
            org_id: Organization ID
            title: Source title
            source_type: "document", "url", "text"
            category: Category (e.g., "building_code", "fire_safety")
            uploaded_by: User ID who uploaded
            file_id: Optional file ID if source is a document
            url: Optional URL if source is from web
            metadata: Additional metadata
            
        Returns:
            Created KnowledgeSource
        """
        # Get storage_key from file if document type
        storage_key = None
        if source_type == "document" and file_id:
            from app.models import File
            file_record = self.db.query(File).filter(File.id == file_id).first()
            if file_record:
                storage_key = file_record.storage_key
        
        source = KnowledgeSource(
            org_id=org_id,
            title=title,
            source_type=source_type,
            category=category,
            file_id=file_id,
            url=url,
            storage_key=storage_key,
            status="uploaded",
            uploaded_by=uploaded_by,
            meta_data=metadata or {}
        )
        
        self.db.add(source)
        self.db.commit()
        self.db.refresh(source)
        
        logger.info(f"Created knowledge source {source.id}: {title}")
        return source
    
    def get_source(self, source_id: UUID, org_id: UUID, shared: bool = False) -> Optional[KnowledgeSource]:
        """
        A regulation of this organization. With `shared`, also one from the
        shared pack: for reading only, never for changing it.
        """
        return self.db.query(KnowledgeSource).filter(
            KnowledgeSource.id == source_id,
            readable_by(org_id) if shared else KnowledgeSource.org_id == org_id
        ).first()
    
    def list_sources(
        self,
        org_id: UUID,
        category: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[KnowledgeSource]:
        """List knowledge sources"""
        query = self.db.query(KnowledgeSource).filter(readable_by(org_id))
        
        if category:
            query = query.filter(KnowledgeSource.category == category)
        
        if status:
            query = query.filter(KnowledgeSource.status == status)
        
        return query.order_by(
            KnowledgeSource.created_at.desc()
        ).limit(limit).offset(offset).all()
    
    def get_chunks_count(self, source_id: UUID) -> int:
        """Get actual count of chunks for a source"""
        return self.db.query(func.count(KBChunk.id)).filter(
            KBChunk.knowledge_source_id == source_id
        ).scalar() or 0
    
    def delete_source(self, source_id: UUID, org_id: UUID) -> bool:
        """Delete knowledge source and all its chunks"""
        source = self.get_source(source_id, org_id)
        
        if not source:
            return False
        
        # Delete all chunks
        self.db.query(KBChunk).filter(
            KBChunk.knowledge_source_id == source_id
        ).delete()
        
        # Delete all images
        from app.models import KBImage
        self.db.query(KBImage).filter(
            KBImage.knowledge_source_id == source_id
        ).delete()
        
        # Delete source
        self.db.delete(source)
        self.db.commit()
        
        logger.info(f"Deleted knowledge source {source_id}")
        return True
    
    async def visual_search(
        self,
        query_image_path: str,
        org_id: UUID,
        limit: int = 5,
        category: Optional[str] = None,
        min_similarity: float = 0.5
    ) -> List[Dict[str, Any]]:
        """
        Visual similarity search using image
        
        Args:
            query_image_path: Path to query image
            org_id: Organization ID
            limit: Maximum number of results
            category: Optional category filter
            min_similarity: Minimum similarity threshold
            
        Returns:
            List of similar images with metadata
        """
        from app.models import KBImage, KnowledgeSource
        from app.services.visual_embeddings import VisualEmbeddingService
        
        visual_embedder = VisualEmbeddingService()
        
        # Generate query embedding
        query_embedding = visual_embedder.generate_image_embedding_from_path(query_image_path)
        
        if not query_embedding:
            logger.error("Failed to generate query image embedding")
            return []
        
        # Build query with similarity calculation
        similarity_expr = (1 - KBImage.visual_embedding.cosine_distance(query_embedding))
        
        query_obj = self.db.query(
            KBImage.id,
            KBImage.storage_key,
            KBImage.ocr_text,
            KBImage.image_metadata,
            KBImage.format,
            KBImage.width,
            KBImage.height,
            KnowledgeSource.title,
            KnowledgeSource.category,
            similarity_expr.label('similarity')
        ).join(
            KnowledgeSource,
            KBImage.knowledge_source_id == KnowledgeSource.id
        ).filter(
            readable_by(org_id),
            KnowledgeSource.status == "indexed",
            similarity_expr >= min_similarity
        )
        
        # Apply category filter
        if category:
            query_obj = query_obj.filter(KnowledgeSource.category == category)
        
        # Execute query
        results = query_obj.order_by(
            similarity_expr.desc()
        ).limit(limit).all()
        
        # Format results
        formatted_results = []
        for result in results:
            formatted_results.append({
                'image_id': str(result.id),
                'storage_key': result.storage_key,
                'ocr_text': result.ocr_text,
                'annotations': result.image_metadata.get('annotations', []) if result.image_metadata else [],
                'format': result.format,
                'dimensions': {'width': result.width, 'height': result.height} if result.width else None,
                'source': {
                    'title': result.title,
                    'category': result.category
                },
                'similarity': float(result.similarity)
            })
        
        logger.info(f"Visual search returned {len(formatted_results)} results")
        return formatted_results
    
    async def hybrid_search(
        self,
        text_query: str,
        org_id: UUID,
        limit: int = 10,
        category: Optional[str] = None,
        include_images: bool = True,
        min_text_similarity: float = 0.5,
        min_visual_similarity: float = 0.5
    ) -> Dict[str, Any]:
        """
        Hybrid search combining text and visual results
        
        Args:
            text_query: Text search query
            org_id: Organization ID
            limit: Maximum total results
            category: Optional category filter
            include_images: Whether to include visual search
            min_text_similarity: Minimum text similarity threshold
            min_visual_similarity: Minimum visual similarity threshold
            
        Returns:
            Combined search results with text chunks and images
        """
        results = {
            'text_chunks': [],
            'images': []
        }
        
        # Text search (existing functionality)
        text_results = await self.semantic_search(
            query=text_query,
            org_id=org_id,
            limit=limit // 2 if include_images else limit,
            category=category,
            min_similarity=min_text_similarity
        )
        results['text_chunks'] = text_results
        
        # Visual search using text description
        if include_images:
            from app.models import KBImage, KnowledgeSource
            from app.services.visual_embeddings import VisualEmbeddingService
            
            visual_embedder = VisualEmbeddingService()
            
            # Generate query embedding from text (CLIP cross-modal)
            query_embedding = visual_embedder.generate_text_embedding(text_query)
            
            if query_embedding:
                similarity_expr = (1 - KBImage.visual_embedding.cosine_distance(query_embedding))
                
                query_obj = self.db.query(
                    KBImage.id,
                    KBImage.storage_key,
                    KBImage.ocr_text,
                    KBImage.image_metadata,
                    KBImage.format,
                    KnowledgeSource.title,
                    KnowledgeSource.category,
                    similarity_expr.label('similarity')
                ).join(
                    KnowledgeSource,
                    KBImage.knowledge_source_id == KnowledgeSource.id
                ).filter(
                    readable_by(org_id),
                    KnowledgeSource.status == "indexed",
                    similarity_expr >= min_visual_similarity
                )
                
                if category:
                    query_obj = query_obj.filter(KnowledgeSource.category == category)
                
                image_results = query_obj.order_by(
                    similarity_expr.desc()
                ).limit(limit // 2).all()
                
                results['images'] = [
                    {
                        'image_id': str(img.id),
                        'storage_key': img.storage_key,
                        'ocr_text': img.ocr_text,
                        'annotations': img.image_metadata.get('annotations', []) if img.image_metadata else [],
                        'format': img.format,
                        'source': {
                            'title': img.title,
                            'category': img.category
                        },
                        'similarity': float(img.similarity)
                    }
                    for img in image_results
                ]
        
        logger.info(f"Hybrid search returned {len(results['text_chunks'])} text chunks and {len(results['images'])} images")
        return results
