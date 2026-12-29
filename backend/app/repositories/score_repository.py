"""评分快照仓储。"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .base import connection, db_value, row_to_dict

SCORE_COLUMNS = (
    "product_id",
    "demand_score",
    "competition_score",
    "profit_score",
    "supply_chain_score",
    "logistics_score",
    "compliance_score",
    "after_sales_score",
    "growth_score",
    "total_score",
    "hard_gate_passed",
    "hard_gates_json",
    "decision",
    "decision_label",
    "reasons_json",
    "net_profit",
    "net_margin",
    "breakeven_acos",
    "profit_json",
    "calculation_json",
    "rules_version",
    "created_at",
)


def _deserialize(row: sqlite3.Row | None) -> dict[str, Any] | None:
    data = row_to_dict(row)
    if data is None:
        return None
    data["hard_gate_passed"] = bool(data["hard_gate_passed"])
    data["hard_gates"] = json.loads(data.pop("hard_gates_json") or "[]")
    data["reasons"] = json.loads(data.pop("reasons_json") or "[]")
    data["profit"] = json.loads(data.pop("profit_json") or "{}")
    data["calculation"] = json.loads(data.pop("calculation_json") or "{}")
    return data


class ScoreRepository:
    def __init__(self, db):
        self.db = db

    def insert(self, conn: sqlite3.Connection, data: dict[str, Any]) -> int:
        values = [db_value(data[col]) for col in SCORE_COLUMNS]
        placeholders = ", ".join("?" for _ in SCORE_COLUMNS)
        cur = conn.execute(
            f"INSERT INTO product_scores ({', '.join(SCORE_COLUMNS)}) VALUES ({placeholders})",
            values,
        )
        return int(cur.lastrowid)

    def get(self, score_id: int) -> dict[str, Any] | None:
        with connection(self.db) as conn:
            row = conn.execute("SELECT * FROM product_scores WHERE id = ?", (score_id,)).fetchone()
        return _deserialize(row)

    def latest_for_product(self, product_id: int) -> dict[str, Any] | None:
        with connection(self.db) as conn:
            row = conn.execute(
                "SELECT * FROM product_scores WHERE product_id = ? ORDER BY id DESC LIMIT 1",
                (product_id,),
            ).fetchone()
        return _deserialize(row)

    def list_for_product(self, product_id: int, limit: int = 50) -> list[dict[str, Any]]:
        with connection(self.db) as conn:
            rows = conn.execute(
                "SELECT * FROM product_scores WHERE product_id = ? ORDER BY id DESC LIMIT ?",
                (product_id, limit),
            ).fetchall()
        return [_deserialize(r) for r in rows if r is not None]
