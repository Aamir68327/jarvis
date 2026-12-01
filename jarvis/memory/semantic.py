"""
JARVIS — Semantic Memory.

Qdrant vector database integration for semantic similarity search.
Stores embeddings of conversations, facts, and documents.
"""

from __future__ import annotations

import uuid
from typing import Any

import structlog

from jarvis.config.settings import get_settings
from jarvis.config.constants import SEMANTIC_SEARCH_TOP_K, SEMANTIC_SCORE_THRESHOLD

logger = structlog.get_logger(__name__)


class SemanticMemory:
    """
    Qdrant-backed semantic memory.

    Provides vector similarity search for context retrieval.
    Automatically generates embeddings for stored content.
    """

    def __init__(self) -> None:
        self._client = None
        settings = get_settings()
        self._url = settings.qdrant.url
        self._api_key = settings.qdrant.api_key
        self._collection = f"{settings.qdrant.collection_prefix}memory"

    async def initialize(self) -> None:
        """Initialize Qdrant client and collections."""
        try:
            from qdrant_client import AsyncQdrantClient
            from qdrant_client.http import models

            self._client = AsyncQdrantClient(url=self._url, api_key=self._api_key)
            
            # Check if collection exists
            collections = await self._client.get_collections()
            exists = any(c.name == self._collection for c in collections.collections)

            if not exists:
                vector_size = 384

                
                await self._client.create_collection(
                    collection_name=self._collection,
                    vectors_config=models.VectorParams(
                        size=vector_size,
                        distance=models.Distance.COSINE,
                    ),
                )
                logger.info("qdrant_collection_created", collection=self._collection, size=vector_size)

        except Exception as e:
            logger.error("qdrant_init_failed", error=str(e))
            self._client = None

    async def store(
        self,
        content: str,
        metadata: dict[str, Any] | None = None,
        memory_id: str | None = None,
    ) -> str:
        """
        Embed and store content in semantic memory.

        Args:
            content: Text content to store.
            metadata: Additional metadata (e.g., type, source).
            memory_id: Optional specific UUID string.

        Returns:
            The UUID of the stored point.
        """
        if not self._client or not content.strip():
            return ""

        from qdrant_client.http import models
        from jarvis.intelligence.llm_provider import LLMProvider

        try:
            # Generate embedding
            llm = LLMProvider()
            embeddings = await llm.embed([content])
            vector = embeddings[0]

            point_id = memory_id or str(uuid.uuid4())
            payload = metadata or {}
            payload["content"] = content

            await self._client.upsert(
                collection_name=self._collection,
                points=[
                    models.PointStruct(
                        id=point_id,
                        vector=vector,
                        payload=payload,
                    )
                ],
            )
            
            logger.debug("semantic_memory_stored", id=point_id)
            return point_id

        except Exception as e:
            logger.error("semantic_store_failed", error=str(e))
            return ""

    async def search(
        self,
        query: str,
        limit: int = SEMANTIC_SEARCH_TOP_K,
        threshold: float = SEMANTIC_SCORE_THRESHOLD,
        filter_type: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Search for semantically similar memories.

        Args:
            query: Search query text.
            limit: Maximum results to return.
            threshold: Minimum similarity score (cosine).
            filter_type: Optional 'type' metadata filter.

        Returns:
            List of matched memories with content, metadata, and score.
        """
        if not self._client or not query.strip():
            return []

        from qdrant_client.http import models
        from jarvis.intelligence.llm_provider import LLMProvider

        try:
            # Generate query embedding
            llm = LLMProvider()
            embeddings = await llm.embed([query])
            vector = embeddings[0]

            # Build query filter
            query_filter = None
            if filter_type:
                query_filter = models.Filter(
                    must=[
                        models.FieldCondition(
                            key="type",
                            match=models.MatchValue(value=filter_type),
                        )
                    ]
                )

            # Perform search
            results = await self._client.search(
                collection_name=self._collection,
                query_vector=vector,
                query_filter=query_filter,
                limit=limit,
                score_threshold=threshold,
                with_payload=True,
            )

            # Format results
            matched = []
            for r in results:
                payload = r.payload or {}
                matched.append({
                    "id": r.id,
                    "content": payload.get("content", ""),
                    "score": r.score,
                    "metadata": {k: v for k, v in payload.items() if k != "content"},
                })

            return matched

        except Exception as e:
            logger.error("semantic_search_failed", error=str(e))
            return []
