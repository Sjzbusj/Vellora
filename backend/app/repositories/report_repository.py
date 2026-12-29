"""AI 报告仓储。"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .base import connection, row_to_dict

REPORT_COLUMNS = (
    "product_id",
    "score_id",
    "provider",
    "model_name",
    "prompt_version",
    "status",
    "report_markdown",
    "structured_result_json",
    "raw_response",
    "error_message",
    "created_at",
)


def _deserialize(row: sqlite3.Row | None) -> dict[str, Any] | None:
    data = row_to_dict(row)
    if data is None:
        return None
    data["structured_result"] = json.loads(data.pop("structured_result_json") or "{}")
    return data


class ReportRepository:
    def __init__(self, db):
        self.db = db

    def insert(self, conn: sqlite3.Connection, data: dict[str, Any]) -> int:
        values = [data.get(col) for col in REPORT_COLUMNS]
        placeholders = ", ".join("?" for _ in REPORT_COLUMNS)
        cur = conn.execute(
            f"INSERT INTO ai_reports ({', '.join(REPORT_COLUMNS)}) VALUES ({placeholders})",
            values,
        )
        return int(cur.lastrowid)

    def get(self, report_id: int) -> dict[str, Any] | None:
        with connection(self.db) as conn:
            row = conn.execute("SELECT * FROM ai_reports WHERE id = ?", (report_id,)).fetchone()
        return _deserialize(row)

    def list_for_product(self, product_id: int, limit: int = 50) -> list[dict[str, Any]]:
        with connection(self.db) as conn:
            rows = conn.execute(
                "SELECT * FROM ai_reports WHERE product_id = ? ORDER BY id DESC LIMIT ?",
                (product_id, limit),
            ).fetchall()
        return [_deserialize(r) for r in rows if r is not None]
