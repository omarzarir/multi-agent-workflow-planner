"""ChromaDB-backed vector memory with strict per-startup isolation.

Embedding
---------
* ``hash`` (default): a deterministic hashing-trick embedding (unigrams + bigrams, 384 dims,
  L2-normalised). Needs no download and no API key, so the project runs fully offline.
  It captures lexical overlap (not deep semantics).
* ``default``: ChromaDB's bundled ONNX MiniLM model (semantic). It downloads ~80 MB on first
  use, so it is opt-in via EMBEDDING_BACKEND=default.

Chunking: paragraph-aware windows of ~600 characters with 100 characters of overlap.
Metadata per chunk: startup_id, workflow_id, doc_type, title, chunk_index, created_at.
Isolation: every read/write requires a startup_id, and every query adds a
``where startup_id == <id>`` filter on top of the vector search.
Persistence: ``chromadb.PersistentClient`` writing to DATA_DIR/chroma.
"""
from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import chromadb
from chromadb import Documents, EmbeddingFunction, Embeddings
from chromadb.config import Settings as ChromaSettings

from utils.config import get_settings
from utils.helpers import now_iso

COLLECTION_NAME = "startup_memory"
DOC_TYPES = ("profile", "research", "funding", "pitch", "review")
EMBED_DIM = 384


def _stem(w: str) -> str:
    """Very light suffix stripping so 'farmers' and 'farmer' share a feature."""
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


class HashEmbeddingFunction(EmbeddingFunction[Documents]):
    """Deterministic offline embedding (hashing trick over word uni/bi-grams)."""

    def __init__(self, dim: int = EMBED_DIM):
        self.dim = dim

    @staticmethod
    def name() -> str:
        return "hash_embedding_v1"

    def get_config(self) -> Dict[str, Any]:
        return {"dim": self.dim}

    @staticmethod
    def build_from_config(config: Dict[str, Any]) -> "HashEmbeddingFunction":
        return HashEmbeddingFunction(config.get("dim", EMBED_DIM))

    def _embed_one(self, text: str) -> List[float]:
        words = [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower())]
        feats = words + [f"{a}_{b}" for a, b in zip(words, words[1:])]
        vec = [0.0] * self.dim
        for f in feats:
            h = int(hashlib.md5(f.encode("utf-8")).hexdigest(), 16)
            idx = h % self.dim
            sign = 1.0 if (h >> 64) & 1 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def __call__(self, input: Documents) -> Embeddings:  # noqa: A002 (chroma signature)
        import numpy as np
        return [np.array(self._embed_one(t), dtype="float32") for t in input]


def chunk_text(text: str, size: int = 600, overlap: int = 100) -> List[str]:
    """Paragraph-aware sliding-window chunking."""
    text = (text or "").strip()
    if not text:
        return []
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?=[-*#\d])", text) if p.strip()]
    chunks: List[str] = []
    buf = ""
    for p in paras:
        if len(p) > size:  # hard-split very long paragraphs
            if buf:
                chunks.append(buf)
                buf = ""
            step = size - overlap
            for i in range(0, len(p), step):
                chunks.append(p[i:i + size])
            continue
        if len(buf) + len(p) + 1 <= size:
            buf = f"{buf}\n{p}".strip()
        else:
            chunks.append(buf)
            tail = buf[-overlap:] if overlap and buf else ""
            tail = tail[tail.find(" ") + 1:] if " " in tail else tail  # start the overlap on a word boundary
            buf = f"{tail}\n{p}".strip()
    if buf:
        chunks.append(buf)
    return [c for c in chunks if c.strip()]


def _make_embedding_function(backend: str):
    if backend == "default":
        from chromadb.utils import embedding_functions
        return embedding_functions.DefaultEmbeddingFunction()
    return HashEmbeddingFunction()


class VectorMemory:
    def __init__(self, persist_dir: Optional[Path] = None, backend: Optional[str] = None):
        s = get_settings()
        self.persist_dir = Path(persist_dir or s.chroma_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.backend = backend or s.embedding_backend
        self.client = chromadb.PersistentClient(
            path=str(self.persist_dir),
            settings=ChromaSettings(anonymized_telemetry=False, allow_reset=True),
        )
        self.collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=_make_embedding_function(self.backend),
            metadata={"hnsw:space": "cosine"},
        )

    # -- write -------------------------------------------------------------------
    def add_document(self, startup_id: str, doc_type: str, text: str, workflow_id: str = "",
                     title: str = "") -> int:
        """Chunk + embed + upsert. Returns the number of chunks stored."""
        self._require_id(startup_id)
        if doc_type not in DOC_TYPES:
            raise ValueError(f"doc_type must be one of {DOC_TYPES}")
        chunks = chunk_text(text)
        if not chunks:
            return 0
        ts = now_iso()
        ids, metas = [], []
        for i, c in enumerate(chunks):
            digest = hashlib.sha1(f"{startup_id}|{workflow_id}|{doc_type}|{title}|{i}".encode()).hexdigest()[:20]
            ids.append(f"{startup_id}-{digest}")
            metas.append({"startup_id": startup_id, "workflow_id": workflow_id or "",
                          "doc_type": doc_type, "title": title or doc_type,
                          "chunk_index": i, "created_at": ts})
        self.collection.upsert(ids=ids, documents=chunks, metadatas=metas)
        return len(chunks)

    # -- read --------------------------------------------------------------------
    def query(self, startup_id: str, query: str, n_results: int = 4,
              doc_types: Optional[Sequence[str]] = None) -> List[Dict[str, Any]]:
        self._require_id(startup_id)
        where: Dict[str, Any] = {"startup_id": startup_id}
        if doc_types:
            where = {"$and": [{"startup_id": startup_id}, {"doc_type": {"$in": list(doc_types)}}]}
        total = len(self.get_all(startup_id))
        if total == 0 or not query.strip():
            return []
        res = self.collection.query(query_texts=[query], n_results=min(n_results * 3, total), where=where)
        hits, seen = [], set()
        for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
            key = (meta["doc_type"], doc)
            if key in seen:  # identical chunks from re-runs of the same startup: keep the best one only
                continue
            seen.add(key)
            hits.append({"text": doc, "metadata": meta, "distance": float(dist),
                         "score": round(1.0 - float(dist), 4)})
        return hits[:n_results]

    def get_all(self, startup_id: str, doc_type: Optional[str] = None) -> List[Dict[str, Any]]:
        self._require_id(startup_id)
        where: Dict[str, Any] = {"startup_id": startup_id}
        if doc_type:
            where = {"$and": [{"startup_id": startup_id}, {"doc_type": doc_type}]}
        res = self.collection.get(where=where, include=["documents", "metadatas"])
        rows = [{"id": i, "text": d, "metadata": m}
                for i, d, m in zip(res["ids"], res["documents"], res["metadatas"])]
        return sorted(rows, key=lambda r: (r["metadata"]["created_at"], r["metadata"]["doc_type"],
                                           r["metadata"]["chunk_index"]))

    def list_startups(self) -> Dict[str, int]:
        res = self.collection.get(include=["metadatas"])
        counts: Dict[str, int] = {}
        for m in res["metadatas"]:
            counts[m["startup_id"]] = counts.get(m["startup_id"], 0) + 1
        return counts

    def stats(self) -> Dict[str, Any]:
        res = self.collection.get(include=["metadatas"])
        by_type: Dict[str, int] = {}
        for m in res["metadatas"]:
            by_type[m["doc_type"]] = by_type.get(m["doc_type"], 0) + 1
        return {"total_chunks": len(res["ids"]), "by_type": by_type,
                "startups": len({m["startup_id"] for m in res["metadatas"]}),
                "embedding_backend": self.backend, "persist_dir": str(self.persist_dir)}

    # -- delete ------------------------------------------------------------------
    def delete_startup(self, startup_id: str) -> int:
        self._require_id(startup_id)
        ids = self.collection.get(where={"startup_id": startup_id})["ids"]
        if ids:
            self.collection.delete(ids=ids)
        return len(ids)

    @staticmethod
    def _require_id(startup_id: str) -> None:
        if not startup_id or not str(startup_id).strip():
            raise ValueError("startup_id is required for every memory operation (isolation rule).")
