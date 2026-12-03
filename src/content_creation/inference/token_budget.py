"""Token Budget Guard and SQLite Ledger for Content Creation Automation.

Maintains an append-only token ledger in data/content_factory.db and enforces
hard caps on tokens, USD cost, and stage calls before quota is drained.
"""

import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Union

from content_creation.storage.sqlite_db import create_connection, get_db_path

logger = logging.getLogger(__name__)


def create_token_ledger_schema(conn: sqlite3.Connection) -> None:
    """Initialize the canonical token_ledger table with monotonic seq_id."""
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS token_ledger (
                seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                topic_id TEXT NOT NULL,
                stage TEXT NOT NULL,
                attempt INTEGER NOT NULL DEFAULT 1,
                model TEXT NOT NULL,
                prompt_tokens INTEGER NOT NULL DEFAULT 0,
                completion_tokens INTEGER NOT NULL DEFAULT 0,
                est_cost_usd REAL NOT NULL DEFAULT 0.0,
                latency_ms REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL
            );
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_token_ledger_run_id ON token_ledger(run_id);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_token_ledger_topic_id ON token_ledger(topic_id);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_token_ledger_stage ON token_ledger(stage);"
        )


class TokenBudgetExceededError(Exception):
    """Raised when token, cost, or stage call limits are breached."""

    pass


class TokenBudgetGuard:
    """In-process guard enforcing token and cost ceilings backed by content_factory.db."""

    def __init__(
        self,
        db_path: Optional[Union[Path, str]] = None,
        max_tokens_per_topic: int = 25000,
        max_usd_per_run: float = 1.00,
        max_calls_per_stage: int = 5,
    ) -> None:
        self.db_path = db_path or get_db_path()
        self.max_tokens_per_topic = max_tokens_per_topic
        self.max_usd_per_run = max_usd_per_run
        self.max_calls_per_stage = max_calls_per_stage
        self._ensure_schema()

    def _get_connection(self) -> sqlite3.Connection:
        return create_connection(self.db_path)

    def _ensure_schema(self) -> None:
        conn = self._get_connection()
        try:
            create_token_ledger_schema(conn)
        finally:
            conn.close()

    def record_usage(
        self,
        run_id: str,
        topic_id: str,
        stage: str,
        attempt: int,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        est_cost_usd: float = 0.0,
        latency_ms: float = 0.0,
    ) -> int:
        """Record an LLM call usage entry into content_factory.db.

        Returns:
            Monotonic seq_id of the inserted record.
        """
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = self._get_connection()
        try:
            with conn:
                cursor = conn.execute(
                    """
                    INSERT INTO token_ledger (
                        run_id, topic_id, stage, attempt, model,
                        prompt_tokens, completion_tokens, est_cost_usd, latency_ms, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        topic_id,
                        stage,
                        attempt,
                        model,
                        prompt_tokens,
                        completion_tokens,
                        est_cost_usd,
                        latency_ms,
                        now_iso,
                    ),
                )
                seq_id = cursor.lastrowid
                logger.info(
                    "[token_ledger] seq_id=%s run_id=%s topic_id=%s stage=%s tokens=%d cost=$%.5f",
                    seq_id,
                    run_id,
                    topic_id,
                    stage,
                    prompt_tokens + completion_tokens,
                    est_cost_usd,
                )
                return int(seq_id) if seq_id is not None else 0
        finally:
            conn.close()

    def check_budget(
        self,
        run_id: str,
        topic_id: str,
        stage: str,
        est_prompt_tokens: int = 0,
    ) -> None:
        """Check all resource caps before executing an LLM call.

        Raises:
            TokenBudgetExceededError: If any hard cap would be breached.
        """
        conn = self._get_connection()
        try:
            # 1. Check topic total tokens
            cursor = conn.execute(
                """
                SELECT COALESCE(SUM(prompt_tokens + completion_tokens), 0)
                FROM token_ledger
                WHERE topic_id = ?
                """,
                (topic_id,),
            )
            row = cursor.fetchone()
            current_topic_tokens = int(row[0]) if row else 0

            if current_topic_tokens + est_prompt_tokens > self.max_tokens_per_topic:
                raise TokenBudgetExceededError(
                    f"Token budget exceeded for topic '{topic_id}': "
                    f"current={current_topic_tokens}, incoming_est={est_prompt_tokens}, "
                    f"limit={self.max_tokens_per_topic}"
                )

            # 2. Check run USD cost
            cursor = conn.execute(
                """
                SELECT COALESCE(SUM(est_cost_usd), 0.0)
                FROM token_ledger
                WHERE run_id = ?
                """,
                (run_id,),
            )
            row = cursor.fetchone()
            current_run_cost = float(row[0]) if row else 0.0

            if current_run_cost >= self.max_usd_per_run:
                raise TokenBudgetExceededError(
                    f"USD cost budget exceeded for run '{run_id}': "
                    f"current=${current_run_cost:.4f}, limit=${self.max_usd_per_run:.4f}"
                )

            # 3. Check stage calls limit
            cursor = conn.execute(
                """
                SELECT COUNT(*)
                FROM token_ledger
                WHERE run_id = ? AND stage = ?
                """,
                (run_id, stage),
            )
            row = cursor.fetchone()
            current_stage_calls = int(row[0]) if row else 0

            if current_stage_calls >= self.max_calls_per_stage:
                raise TokenBudgetExceededError(
                    f"Maximum calls exceeded for stage '{stage}' in run '{run_id}': "
                    f"current_calls={current_stage_calls}, limit={self.max_calls_per_stage}"
                )
        finally:
            conn.close()

    def get_topic_usage(self, topic_id: str) -> Dict[str, Any]:
        """Aggregate total token usage and cost for a topic."""
        conn = self._get_connection()
        try:
            cursor = conn.execute(
                """
                SELECT
                    COALESCE(SUM(prompt_tokens), 0) AS total_prompt,
                    COALESCE(SUM(completion_tokens), 0) AS total_completion,
                    COALESCE(SUM(est_cost_usd), 0.0) AS total_cost,
                    COUNT(*) AS call_count
                FROM token_ledger
                WHERE topic_id = ?
                """,
                (topic_id,),
            )
            row = cursor.fetchone()
            if not row:
                return {
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "cost_usd": 0.0,
                    "calls": 0,
                }
            prompt = int(row[0])
            comp = int(row[1])
            return {
                "prompt_tokens": prompt,
                "completion_tokens": comp,
                "total_tokens": prompt + comp,
                "cost_usd": round(float(row[2]), 6),
                "calls": int(row[3]),
            }
        finally:
            conn.close()

    def get_run_usage(self, run_id: str) -> Dict[str, Any]:
        """Aggregate total token usage and cost for a run."""
        conn = self._get_connection()
        try:
            cursor = conn.execute(
                """
                SELECT
                    COALESCE(SUM(prompt_tokens), 0) AS total_prompt,
                    COALESCE(SUM(completion_tokens), 0) AS total_completion,
                    COALESCE(SUM(est_cost_usd), 0.0) AS total_cost,
                    COUNT(*) AS call_count
                FROM token_ledger
                WHERE run_id = ?
                """,
                (run_id,),
            )
            row = cursor.fetchone()
            if not row:
                return {
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "cost_usd": 0.0,
                    "calls": 0,
                }
            prompt = int(row[0])
            comp = int(row[1])
            return {
                "prompt_tokens": prompt,
                "completion_tokens": comp,
                "total_tokens": prompt + comp,
                "cost_usd": round(float(row[2]), 6),
                "calls": int(row[3]),
            }
        finally:
            conn.close()

    def reset_ledger(self) -> None:
        """Clear all entries in token_ledger (useful for isolated tests)."""
        conn = self._get_connection()
        try:
            with conn:
                conn.execute("DELETE FROM token_ledger;")
        finally:
            conn.close()
