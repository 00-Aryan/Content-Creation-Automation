"""Hybrid Dual Index (SQLite FTS5 + ChromaDB) for Video RAG Foundation.

Provides unified persistent storage for video chunks:
- SQLite table `rag_chunks` with pre-filter columns and WAL mode.
- SQLite FTS5 table `rag_chunks_fts` for BM25 lexical retrieval.
- ChromaDB vector index (`ChromaVectorIndex`) and deterministic fallback (`InMemoryVectorIndex`)
  for dense semantic retrieval of micro-beats.
"""

import json
from pathlib import Path
import re
import sqlite3
from typing import Any, Protocol, Sequence

from content_creation.clipper.embeddings import (
    EmbeddingProvider,
    cosine_similarity,
)
from content_creation.clipper.rag_chunker import ChunkingResult
from content_creation.contracts.video_rag import (
    RetrievalQueryContract,
    VideoChunkContract,
)


class VectorIndexProtocol(Protocol):
    """Protocol for vector indexing backends (ChromaDB or InMemory)."""

    def upsert(
        self,
        ids: Sequence[str],
        embeddings: Sequence[Sequence[float]],
        metadatas: Sequence[dict[str, Any]],
    ) -> None:
        """Upsert vector embeddings with metadata."""
        ...

    def query(
        self,
        query_embedding: Sequence[float],
        top_k: int = 10,
        where: dict[str, Any] | None = None,
    ) -> list[tuple[str, float]]:
        """Query vector index, returning list of (chunk_id, similarity) pairs."""
        ...


class InMemoryVectorIndex:
    """Lightweight in-memory vector index for deterministic tests and offline use."""

    def __init__(self) -> None:
        self._vectors: dict[str, list[float]] = {}
        self._metadatas: dict[str, dict[str, Any]] = {}

    def upsert(
        self,
        ids: Sequence[str],
        embeddings: Sequence[Sequence[float]],
        metadatas: Sequence[dict[str, Any]],
    ) -> None:
        for cid, emb, meta in zip(ids, embeddings, metadatas):
            self._vectors[cid] = [float(x) for x in emb]
            self._metadatas[cid] = dict(meta)

    def query(
        self,
        query_embedding: Sequence[float],
        top_k: int = 10,
        where: dict[str, Any] | None = None,
    ) -> list[tuple[str, float]]:
        results: list[tuple[str, float]] = []
        for cid, vec in self._vectors.items():
            meta = self._metadatas.get(cid, {})
            if where:
                match = True
                for k, v in where.items():
                    if meta.get(k) != v:
                        match = False
                        break
                if not match:
                    continue

            sim = cosine_similarity(query_embedding, vec)
            results.append((cid, sim))

        results.sort(key=lambda item: item[1], reverse=True)
        return results[:top_k]


class ChromaVectorIndex:
    """Persistent ChromaDB vector index with cosine similarity space."""

    def __init__(self, chroma_dir: Path) -> None:
        self._chroma_dir = Path(chroma_dir)
        self._collection: Any | None = None

    def _get_collection(self) -> Any:
        if self._collection is None:
            try:
                import chromadb  # type: ignore[import-not-found]
            except ImportError as exc:
                raise RuntimeError(
                    "chromadb is not installed. Run: uv pip install chromadb"
                ) from exc
            self._chroma_dir.mkdir(parents=True, exist_ok=True)
            client = chromadb.PersistentClient(path=str(self._chroma_dir))
            self._collection = client.get_or_create_collection(
                name="clipper_micro_beats",
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    def upsert(
        self,
        ids: Sequence[str],
        embeddings: Sequence[Sequence[float]],
        metadatas: Sequence[dict[str, Any]],
    ) -> None:
        if not ids:
            return
        col = self._get_collection()
        col.upsert(
            ids=list(ids),
            embeddings=[list(e) for e in embeddings],
            metadatas=list(metadatas),
        )

    def query(
        self,
        query_embedding: Sequence[float],
        top_k: int = 10,
        where: dict[str, Any] | None = None,
    ) -> list[tuple[str, float]]:
        col = self._get_collection()
        chroma_where = where if where else None
        res = col.query(
            query_embeddings=[list(query_embedding)],
            n_results=top_k,
            where=chroma_where,
        )
        output: list[tuple[str, float]] = []
        if res and res.get("ids") and res["ids"][0]:
            matched_ids = res["ids"][0]
            distances = res.get("distances", [[]])[0]
            for idx, cid in enumerate(matched_ids):
                dist = distances[idx] if idx < len(distances) else 1.0
                similarity = max(-1.0, min(1.0, 1.0 - float(dist)))
                output.append((cid, similarity))
        return output


class VideoRAGStore:
    """Hybrid SQLite FTS5 + ChromaDB storage engine for Video RAG."""

    def __init__(
        self,
        db_path: Path,
        chroma_dir: Path,
        embedding_provider: EmbeddingProvider,
        *,
        vector_backend: VectorIndexProtocol | None = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.chroma_dir = Path(chroma_dir)
        self.embedding_provider = embedding_provider

        if vector_backend is not None:
            self.vector_index: VectorIndexProtocol = vector_backend
        else:
            self.vector_index = ChromaVectorIndex(self.chroma_dir)

        self._init_sqlite()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        return conn

    def _init_sqlite(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._get_connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS rag_chunks (
                    chunk_id TEXT PRIMARY KEY,
                    video_id TEXT,
                    source_url TEXT,
                    track TEXT,
                    chunk_level TEXT,
                    parent_chunk_id TEXT,
                    start_second REAL,
                    end_second REAL,
                    duration_sec REAL,
                    word_count INTEGER,
                    rms_zscore REAL,
                    silence_ratio REAL,
                    scene_cuts_per_min REAL,
                    youtube_heatmap_peak REAL,
                    wps_zscore REAL,
                    composite_energy_score REAL,
                    entities_json TEXT,
                    raw_json TEXT,
                    indexed_at TEXT
                );
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_rag_chunks_vid ON rag_chunks(video_id);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_rag_chunks_level ON rag_chunks(chunk_level);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_rag_chunks_parent ON rag_chunks(parent_chunk_id);"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_rag_chunks_energy ON rag_chunks(composite_energy_score);"
            )
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS rag_chunks_fts USING fts5(
                    chunk_id UNINDEXED,
                    text
                );
                """
            )

    def index_chunks(self, result: ChunkingResult) -> int:
        """Idempotently index parent arcs and micro-beats into SQLite and vector backend."""
        all_chunks = list(result.parent_arcs) + list(result.micro_beats)
        if not all_chunks:
            return 0

        with self._get_connection() as conn:
            for chunk in all_chunks:
                dur = round(chunk.end_second - chunk.start_second, 3)
                words = len(chunk.text.split())
                entities_json = json.dumps(list(chunk.reaction.lexical.entities))
                raw_json = chunk.model_dump_json()

                conn.execute(
                    """
                    INSERT OR REPLACE INTO rag_chunks (
                        chunk_id, video_id, source_url, track, chunk_level,
                        parent_chunk_id, start_second, end_second, duration_sec,
                        word_count, rms_zscore, silence_ratio, scene_cuts_per_min,
                        youtube_heatmap_peak, wps_zscore, composite_energy_score,
                        entities_json, raw_json, indexed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        chunk.chunk_id,
                        chunk.video_id,
                        chunk.source_url,
                        chunk.track,
                        chunk.chunk_level,
                        chunk.parent_chunk_id,
                        chunk.start_second,
                        chunk.end_second,
                        dur,
                        words,
                        chunk.reaction.audio.rms_zscore,
                        chunk.reaction.audio.silence_ratio,
                        chunk.reaction.visual.scene_cuts_per_min,
                        chunk.reaction.visual.youtube_heatmap_peak,
                        chunk.reaction.lexical.wps_zscore,
                        chunk.reaction.composite_energy_score,
                        entities_json,
                        raw_json,
                        chunk.indexed_at.isoformat(),
                    ),
                )

                # Update FTS5 for micro_beat chunks
                if chunk.chunk_level == "micro_beat":
                    conn.execute(
                        "DELETE FROM rag_chunks_fts WHERE chunk_id = ?;",
                        (chunk.chunk_id,),
                    )
                    conn.execute(
                        "INSERT INTO rag_chunks_fts (chunk_id, text) VALUES (?, ?);",
                        (chunk.chunk_id, chunk.text),
                    )

        # Index vectors for micro beats
        if result.micro_beats:
            beat_ids = [b.chunk_id for b in result.micro_beats]
            beat_texts = [b.text for b in result.micro_beats]
            embeddings = self.embedding_provider.embed_texts(beat_texts)
            metadatas = [
                {"video_id": b.video_id, "track": b.track, "chunk_id": b.chunk_id}
                for b in result.micro_beats
            ]
            self.vector_index.upsert(
                ids=beat_ids, embeddings=embeddings, metadatas=metadatas
            )

        return len(all_chunks)

    def get_chunk(self, chunk_id: str) -> VideoChunkContract | None:
        """Hydrate a single chunk by ID from SQLite."""
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT raw_json FROM rag_chunks WHERE chunk_id = ?;",
                (chunk_id,),
            )
            row = cursor.fetchone()
            if row:
                return VideoChunkContract.model_validate_json(row[0])
        return None

    def get_chunks_by_ids(
        self, chunk_ids: Sequence[str]
    ) -> dict[str, VideoChunkContract]:
        """Batch hydrate chunks by ID."""
        if not chunk_ids:
            return {}
        placeholders = ",".join("?" for _ in chunk_ids)
        result: dict[str, VideoChunkContract] = {}
        with self._get_connection() as conn:
            cursor = conn.execute(
                f"SELECT chunk_id, raw_json FROM rag_chunks WHERE chunk_id IN ({placeholders});",
                list(chunk_ids),
            )
            for cid, raw in cursor.fetchall():
                result[cid] = VideoChunkContract.model_validate_json(raw)
        return result

    def _build_pre_filter_clauses(
        self, query: RetrievalQueryContract
    ) -> tuple[str, list[Any]]:
        clauses = ["chunk_level = 'micro_beat'", "silence_ratio <= ?"]
        params: list[Any] = [query.max_silence_ratio]

        if query.video_id:
            clauses.append("video_id = ?")
            params.append(query.video_id)

        if query.track:
            clauses.append("track = ?")
            params.append(query.track)

        if query.min_rms_zscore is not None:
            clauses.append("rms_zscore >= ?")
            params.append(query.min_rms_zscore)

        if query.required_entities:
            for ent in query.required_entities:
                clauses.append("LOWER(entities_json) LIKE ?")
                params.append(f"%{ent.lower()}%")

        where_sql = " AND ".join(clauses)
        return where_sql, params

    def list_filtered_micro_beats(
        self, query: RetrievalQueryContract, *, limit: int = 40
    ) -> list[VideoChunkContract]:
        """SQL hard pre-filter on micro-beats ordered by composite energy score."""
        where_sql, params = self._build_pre_filter_clauses(query)
        params.append(limit)

        sql = f"""
            SELECT raw_json FROM rag_chunks
            WHERE {where_sql}
            ORDER BY composite_energy_score DESC
            LIMIT ?;
        """
        results: list[VideoChunkContract] = []
        with self._get_connection() as conn:
            cursor = conn.execute(sql, params)
            for row in cursor.fetchall():
                results.append(VideoChunkContract.model_validate_json(row[0]))
        return results

    def search_bm25_micro_beats(
        self, query_text: str, query: RetrievalQueryContract, *, limit: int = 30
    ) -> list[tuple[VideoChunkContract, float]]:
        """Safe BM25 lexical search using SQLite FTS5."""
        tokens = re.findall(r"\w+", query_text)
        if not tokens:
            return []

        # Safe FTS5 phrase/term expression
        safe_match = " ".join(f'"{t}"' for t in tokens)
        where_sql, params = self._build_pre_filter_clauses(query)

        sql = f"""
            SELECT c.raw_json, bm25(rag_chunks_fts) as rank
            FROM rag_chunks_fts f
            JOIN rag_chunks c ON f.chunk_id = c.chunk_id
            WHERE rag_chunks_fts MATCH ? AND {where_sql}
            ORDER BY rank ASC
            LIMIT ?;
        """
        query_params = [safe_match] + params + [limit]
        results: list[tuple[VideoChunkContract, float]] = []

        with self._get_connection() as conn:
            try:
                cursor = conn.execute(sql, query_params)
                for raw, rank in cursor.fetchall():
                    results.append(
                        (VideoChunkContract.model_validate_json(raw), float(rank))
                    )
            except sqlite3.OperationalError:
                return []
        return results

    def search_dense_micro_beats(
        self, query_text: str, query: RetrievalQueryContract, *, limit: int = 30
    ) -> list[tuple[VideoChunkContract, float]]:
        """Dense semantic search using vector index and hydrated SQLite contracts."""
        embeddings = self.embedding_provider.embed_texts([query_text])
        if not embeddings:
            return []
        query_vec = embeddings[0]

        where_dict: dict[str, Any] = {}
        if query.video_id:
            where_dict["video_id"] = query.video_id
        if query.track:
            where_dict["track"] = query.track

        vector_hits = self.vector_index.query(
            query_embedding=query_vec, top_k=limit * 2, where=where_dict or None
        )
        if not vector_hits:
            return []

        hit_ids = [cid for cid, _ in vector_hits]
        sim_map = dict(vector_hits)
        hydrated = self.get_chunks_by_ids(hit_ids)

        filtered: list[tuple[VideoChunkContract, float]] = []
        for cid in hit_ids:
            chunk = hydrated.get(cid)
            if not chunk or chunk.chunk_level != "micro_beat":
                continue
            if chunk.reaction.audio.silence_ratio > query.max_silence_ratio:
                continue
            if (
                query.min_rms_zscore is not None
                and chunk.reaction.audio.rms_zscore < query.min_rms_zscore
            ):
                continue
            if query.required_entities:
                chunk_ents_lower = [
                    e.lower() for e in chunk.reaction.lexical.entities
                ]
                if not all(
                    req.lower() in chunk_ents_lower
                    for req in query.required_entities
                ):
                    continue

            filtered.append((chunk, sim_map.get(cid, 0.0)))
            if len(filtered) >= limit:
                break

        return filtered
