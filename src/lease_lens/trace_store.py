"""SQLite trace store for lease analysis runs and agent execution traces."""

import sqlite3
from pathlib import Path

from lease_lens.schemas import AgentRunResult, AnalysisRecord

DEFAULT_DB_PATH = Path("data/lease_lens.db")


class TraceStore:
    """Lightweight SQLite persistence for extraction audits and agent traces."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS lease_runs (
                    run_id TEXT PRIMARY KEY,
                    timestamp_utc TEXT NOT NULL,
                    file_name TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    needs_human_review INTEGER NOT NULL,
                    risk_score INTEGER NOT NULL,
                    record_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS agent_traces (
                    trace_id TEXT PRIMARY KEY,
                    timestamp_utc TEXT NOT NULL,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    total_tokens INTEGER NOT NULL,
                    total_latency_ms INTEGER NOT NULL,
                    trace_json TEXT NOT NULL
                )
                """
            )

    def save_run(self, record: AnalysisRecord) -> None:
        """Insert or replace an analyzed lease record."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO lease_runs (
                    run_id, timestamp_utc, file_name, file_path,
                    needs_human_review, risk_score, record_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.run_id,
                    record.timestamp_utc,
                    record.file_name,
                    record.file_path,
                    1 if record.audit.needs_human_review else 0,
                    record.audit.risk_score,
                    record.model_dump_json(),
                ),
            )

    def list_runs(self, limit: int = 50) -> list[AnalysisRecord]:
        """Return stored lease runs ordered most recent first."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT record_json FROM lease_runs
                ORDER BY timestamp_utc DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [AnalysisRecord.model_validate_json(row[0]) for row in rows]

    def get_latest_by_file(self, file_name: str) -> AnalysisRecord | None:
        """Fetch the most recent analysis record for a given PDF filename."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT record_json FROM lease_runs
                WHERE file_name = ?
                ORDER BY timestamp_utc DESC
                LIMIT 1
                """,
                (file_name,),
            ).fetchone()
        return AnalysisRecord.model_validate_json(row[0]) if row else None

    def get_high_risk_runs(self) -> list[AnalysisRecord]:
        """Return the latest run for each unique file that needs human review."""
        latest_by_file: dict[str, AnalysisRecord] = {}
        for record in self.list_runs(limit=200):
            if record.file_name not in latest_by_file:
                latest_by_file[record.file_name] = record
        return [
            rec for rec in latest_by_file.values() if rec.audit.needs_human_review
        ]

    def save_agent_trace(self, result: AgentRunResult) -> None:
        """Persist a tool-calling agent conversation and step trace."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO agent_traces (
                    trace_id, timestamp_utc, question, answer,
                    provider, model, total_tokens, total_latency_ms, trace_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result.trace_id,
                    result.timestamp_utc,
                    result.question,
                    result.answer,
                    result.provider,
                    result.model,
                    result.total_tokens,
                    result.total_latency_ms,
                    result.model_dump_json(),
                ),
            )

    def list_agent_traces(self, limit: int = 20) -> list[AgentRunResult]:
        """Return stored agent runs ordered most recent first."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT trace_json FROM agent_traces
                ORDER BY timestamp_utc DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [AgentRunResult.model_validate_json(row[0]) for row in rows]
