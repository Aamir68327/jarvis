"""
JARVIS — Memory Scoring.

Calculates the relevance of a memory based on semantic similarity,
importance, recency decay, and access frequency.
"""

from __future__ import annotations

import math
from datetime import datetime

from jarvis.config.constants import MEMORY_RECENCY_HALF_LIFE_HOURS


def calculate_memory_score(
    semantic_score: float,
    importance: float,
    created_at: datetime | None,
    access_count: int = 0,
) -> float:
    """
    Calculate the total relevance score for a memory item.
    
    Args:
        semantic_score: Vector similarity score (0.0 to 1.0).
        importance: Assigned importance of the fact (0.0 to 1.0).
        created_at: Creation timestamp for recency decay.
        access_count: Number of times this memory has been recalled.
        
    Returns:
        Combined score used for ranking memories.
    """
    # 1. Base Score = Semantic Similarity * Importance
    base_score = semantic_score * (0.5 + (importance * 0.5))
    
    # 2. Recency Decay
    recency_multiplier = 1.0
    if created_at is not None:
        try:
            # Handle timezone-aware datetimes safely
            now = datetime.now(created_at.tzinfo) if created_at.tzinfo else datetime.now()
            hours_old = (now - created_at).total_seconds() / 3600.0
            
            if hours_old > 0:
                # Exponential decay formula: N(t) = N0 * (1/2)^(t/t_half)
                recency_multiplier = math.pow(0.5, hours_old / MEMORY_RECENCY_HALF_LIFE_HOURS)
                # Ensure it doesn't drop below 0.3 (old important memories still matter)
                recency_multiplier = max(0.3, recency_multiplier)
        except Exception:
            pass

    # 3. Frequency Boost (logarithmic)
    frequency_boost = 0.0
    if access_count > 0:
        # e.g., 1 access = 0.0, 10 accesses = 0.1, 100 accesses = 0.2
        frequency_boost = min(0.3, math.log10(access_count) * 0.1)
        
    final_score = (base_score * recency_multiplier) + frequency_boost
    
    # Cap at 1.0
    return min(1.0, max(0.0, final_score))
