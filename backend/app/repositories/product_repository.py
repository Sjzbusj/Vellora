"""产品仓储。"""
from __future__ import annotations

import sqlite3
from typing import Any

from ..constants import MARKETPLACES, PRODUCT_COLUMNS
from ..utils import now_iso
from .base import connection, db_value, row_to_dict

LATEST_SCORE_JOIN = """
LEFT JOIN product_scores s ON s.id = (
    SELECT MAX(id) FROM product_scores WHERE product_id = p.id
)
"""

LIST_SELECT = f"""
SELECT p.*,
       s.id AS score_id, s.demand_score, s.competition_score, s.profit_score,
       s.supply_chain_score, s.logistics_score, s.compliance_score, s.after_sales_score, s.growth_score,
       s.total_score, s.decision, s.decision_label, s.hard_gate_passed,
       s.net_profit, s.net_margin, s.breakeven_acos, s.created_at AS scored_at
FROM products p
{LATEST_SCORE_JOIN}
"""


class ProductRepository:
    def __init__(self, db):
        self.db = db

    # ---------- 写操作（接收连接，便于服务层做事务） ----------
    def insert(self, conn: sqlite3.Connection, data: dict[str, Any]) -> int:
        ts = now_iso()
        values = {col: db_value(data[col]) for col in PRODUCT_COLUMNS}
        values["created_at"] = ts
        values["updated_at"] = ts
        columns = list(values.keys())
        placeholders = ", ".join("?" for _ in columns)
        sql = f"INSERT INTO products ({', '.join(columns)}) VALUES ({placeholders})"
        cur = conn.execute(sql, [values[c] for c in columns])
        return int(cur.lastrowid)

    def update(self, conn: sqlite3.Connection, product_id: int, data: dict[str, Any]) -> int:
        values = {col: db_value(data[col]) for col in PRODUCT_COLUMNS}
        values["updated_at"] = now_iso()
        assignments = ", ".join(f"{col} = ?" for col in values)
        cur = conn.execute(
            f"UPDATE products SET {assignments} WHERE id = ?",
            [*values.values(), product_id],
        )
        return int(cur.rowcount)

    def delete(self, conn: sqlite3.Connection, product_id: int) -> int:
        cur = conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
        return int(cur.rowcount)

    # ---------- 读操作（自行打开连接） ----------
    def get(self, product_id: int) -> dict[str, Any] | None:
        with connection(self.db) as conn:
            row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
            return row_to_dict(row)

    def get_by_sku(self, sku: str, exclude_id: int | None = None) -> dict[str, Any] | None:
        sql = "SELECT * FROM products WHERE sku = ?"
        params: list[Any] = [sku]
        if exclude_id is not None:
            sql += " AND id != ?"
            params.append(exclude_id)
        with connection(self.db) as conn:
            return row_to_dict(conn.execute(sql, params).fetchone())

    def list(
        self,
        *,
        search: str = "",
        decision: str = "",
        marketplace: str = "",
        category: str = "",
        status: str = "",
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        conditions: list[str] = []
        params: list[Any] = []
        if search.strip():
            like = f"%{search.strip()}%"
            conditions.append(
                "(p.name LIKE ? OR p.sku LIKE ? OR p.category LIKE ? OR p.supplier_name LIKE ?)"
            )
            params.extend([like, like, like, like])
        if decision.strip():
            conditions.append("s.decision = ?")
            params.append(decision.strip())
        if marketplace.strip():
            conditions.append("p.marketplace = ?")
            params.append(marketplace.strip())
        if category.strip():
            conditions.append("p.category = ?")
            params.append(category.strip())
        if status.strip():
            conditions.append("p.status = ?")
            params.append(status.strip())
        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""

        with connection(self.db) as conn:
            total = conn.execute(
                f"SELECT COUNT(*) AS c FROM products p {LATEST_SCORE_JOIN}{where}", params
            ).fetchone()["c"]
            rows = conn.execute(
                f"{LIST_SELECT}{where} ORDER BY p.updated_at DESC, p.id DESC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            if item.get("hard_gate_passed") is not None:
                item["hard_gate_passed"] = bool(item["hard_gate_passed"])
            item["marketplace_label"] = MARKETPLACES.get(item["marketplace"], item["marketplace"])
            if item.get("decision_label") is None:
                item["decision_label"] = None
            items.append(item)
        return items, int(total)

    def categories(self) -> list[str]:
        with connection(self.db) as conn:
            rows = conn.execute("SELECT DISTINCT category FROM products ORDER BY category").fetchall()
        return [r["category"] for r in rows]

    def marketplaces(self) -> list[dict[str, str]]:
        with connection(self.db) as conn:
            rows = conn.execute(
                "SELECT DISTINCT marketplace FROM products ORDER BY marketplace"
            ).fetchall()
        return [
            {"code": r["marketplace"], "label": MARKETPLACES.get(r["marketplace"], r["marketplace"])}
            for r in rows
        ]

    def dashboard(self) -> dict[str, Any]:
        with connection(self.db) as conn:
            total = conn.execute("SELECT COUNT(*) AS c FROM products").fetchone()["c"]
            by_decision_rows = conn.execute(
                f"""
                SELECT COALESCE(s.decision, 'unscored') AS decision, COUNT(*) AS c
                FROM products p {LATEST_SCORE_JOIN}
                GROUP BY COALESCE(s.decision, 'unscored')
                """
            ).fetchall()
            avg = conn.execute(
                f"""
                SELECT AVG(CAST(s.total_score AS REAL)) AS avg_score,
                       AVG(CAST(s.net_margin AS REAL)) AS avg_margin,
                       SUM(CASE WHEN s.hard_gate_passed = 1 THEN 1 ELSE 0 END) AS gate_passed
                FROM products p {LATEST_SCORE_JOIN}
                """
            ).fetchone()
            by_category_rows = conn.execute(
                f"""
                SELECT p.category, COUNT(*) AS c,
                       AVG(CAST(s.total_score AS REAL)) AS avg_score
                FROM products p {LATEST_SCORE_JOIN}
                GROUP BY p.category ORDER BY c DESC, p.category LIMIT 6
                """
            ).fetchall()
            report_count = conn.execute(
                "SELECT COUNT(*) AS c FROM ai_reports WHERE status = 'success'"
            ).fetchone()["c"]
        return {
            "total_products": int(total),
            "by_decision": {r["decision"]: int(r["c"]) for r in by_decision_rows},
            "avg_score": round(avg["avg_score"] or 0, 2),
            "avg_net_margin": round(avg["avg_margin"] or 0, 4),
            "gate_passed": int(avg["gate_passed"] or 0),
            "by_category": [dict(r) for r in by_category_rows],
            "report_count": int(report_count),
        }
