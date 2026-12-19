"""Retrieval layer: turns raw vector hits into prompt-ready, startup-scoped context."""
from __future__ import annotations

from typing import List, Optional, Sequence

from memory.vector_store import VectorMemory
from monitoring.logger import WorkflowLogger


class ContextRetriever:
    def __init__(self, memory: VectorMemory, logger: Optional[WorkflowLogger] = None):
        self.memory = memory
        self.logger = logger

    def retrieve(self, startup_id: str, query: str, doc_types: Optional[Sequence[str]] = None,
                 k: int = 4, min_score: float = 0.05) -> List[dict]:
        hits = self.memory.query(startup_id, query, n_results=k, doc_types=doc_types)
        hits = [h for h in hits if h["score"] >= min_score]
        if self.logger:
            self.logger.memory_retrieval(query, k, len(hits), list(doc_types or ["all"]))
        return hits

    def context_block(self, startup_id: str, query: str, doc_types: Optional[Sequence[str]] = None,
                      k: int = 4, max_chars: int = 2200) -> str:
        """Formatted text appended to agent task descriptions (empty string if no memory)."""
        hits = self.retrieve(startup_id, query, doc_types, k)
        if not hits:
            return ""
        lines, used = [], 0
        for h in hits:
            m = h["metadata"]
            piece = f"- [{m['doc_type']} | workflow {m['workflow_id'] or 'n/a'} | score {h['score']}] {h['text']}"
            if used + len(piece) > max_chars:
                break
            lines.append(piece)
            used += len(piece)
        return "RETRIEVED MEMORY (this startup only):\n" + "\n".join(lines)
