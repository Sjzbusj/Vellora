"""导入批次仓储。"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .base import connection, row_to_dict


class ImportRepository:
    def __init__(self, db):
        self.db = db

    def insert(self, conn: sqlite3.Connection, data: dict[str, Any]) -> int:
        cur = conn.execute(
            """
            INSERT INTO import_batches
                (filename, file_type, total_rows, valid_rows, imported_rows, error_rows, status, errors_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data["filename"],
                data["file_type"],
                data["total_rows"],
                data["valid_rows"],
                data["imported_rows"],
                data["error_rows"],
                data["status"],
                data["errors_json"],
                data["created_at"],
            ),
        )
        return int(cur.lastrowid)

    def list(self, limit: int = 20) -> list[dict[str, Any]]:
        with connection(self.db) as conn:
            rows = conn.execute(
                "SELECT * FROM import_batches ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        results = []
        for row in rows:
            data = row_to_dict(row)
            data["errors"] = json.loads(data.pop("errors_json") or "[]")
            results.append(data)
        return results
