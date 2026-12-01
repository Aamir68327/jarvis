"""
JARVIS — Retrieval-Augmented Generation (RAG).

Pipeline for ingesting documents into vector memory and
retrieving/reranking them for context generation.
"""

from __future__ import annotations

from typing import Any

import structlog

logger = structlog.get_logger(__name__)


class RAGPipeline:
    """
    RAG pipeline for document ingestion and retrieval.
    """

    def __init__(self) -> None:
        self._chunk_size = 1000
        self._chunk_overlap = 200

    async def ingest_text(self, text: str, source: str) -> int:
        """
        Chunk and embed a large text document.
        
        Args:
            text: The full document text.
            source: Source identifier/URL/filename.
            
        Returns:
            Number of chunks ingested.
        """
        if not text:
            return 0

        # Simple recursive character chunking
        chunks = self._chunk_text(text, self._chunk_size, self._chunk_overlap)
        
        try:
            from jarvis.memory.semantic import SemanticMemory
            semantic = SemanticMemory()
            
            count = 0
            for i, chunk in enumerate(chunks):
                await semantic.store(
                    content=chunk,
                    metadata={
                        "type": "document",
                        "source": source,
                        "chunk_index": i,
                        "total_chunks": len(chunks)
                    }
                )
                count += 1
                
            logger.info("rag_document_ingested", source=source, chunks=count)
            return count

        except Exception as e:
            logger.error("rag_ingest_failed", error=str(e))
            return 0

    async def retrieve(self, query: str, limit: int = 5) -> str:
        """
        Retrieve and format relevant document chunks for a query.
        
        Args:
            query: The question or context query.
            limit: Max chunks to retrieve.
            
        Returns:
            Formatted string of context.
        """
        try:
            from jarvis.memory.semantic import SemanticMemory
            semantic = SemanticMemory()
            
            # Retrieve from Qdrant
            results = await semantic.search(query, limit=limit, filter_type="document")
            
            if not results:
                return ""
                
            # Optional: Here we could add a cross-encoder reranking step
            
            # Format results
            context_parts = ["--- REFERENCED DOCUMENTS ---"]
            for r in results:
                source = r.get("metadata", {}).get("source", "Unknown")
                content = r.get("content", "")
                context_parts.append(f"Source: {source}\nContent: {content}\n")
                
            return "\n".join(context_parts)
            
        except Exception as e:
            logger.error("rag_retrieve_failed", error=str(e))
            return ""

    def _chunk_text(self, text: str, chunk_size: int, overlap: int) -> list[str]:
        """Split text into overlapping chunks."""
        chunks = []
        start = 0
        text_len = len(text)
        
        while start < text_len:
            end = start + chunk_size
            
            # Adjust end to nearest paragraph or sentence boundary if possible
            if end < text_len:
                # Try to find a paragraph break
                para_break = text.rfind("\n\n", start, end)
                if para_break != -1 and para_break > start + chunk_size // 2:
                    end = para_break + 2
                else:
                    # Try to find a sentence break
                    sent_break = text.rfind(". ", start, end)
                    if sent_break != -1 and sent_break > start + chunk_size // 2:
                        end = sent_break + 2
            
            chunks.append(text[start:end].strip())
            start = end - overlap
            
        return chunks
