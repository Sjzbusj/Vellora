"""产品与评分快照编排服务。"""
from __future__ import annotations

import sqlite3
from typing import Any

from ..constants import DECISION_LABELS, MARKETPLACES
from ..errors import ConflictError, NotFoundError, ValidationError
from ..repositories.product_repository import ProductRepository
from ..repositories.score_repository import ScoreRepository
from ..schemas.product import ProductCreate, ProductUpdate
from .scoring_service import ScoringService


class ProductService:
    def __init__(
        self,
        db,
        product_repo: ProductRepository,
        score_repo: ScoreRepository,
        scoring_service: ScoringService,
    ):
        self.db = db
        self.products = product_repo
        self.scores = score_repo
        self.scoring = scoring_service

    # ---------- 查询 ----------
    def list_products(
        self,
        *,
        search: str = "",
        decision: str = "",
        marketplace: str = "",
        category: str = "",
        status: str = "",
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        if decision and decision not in DECISION_LABELS:
            raise ValidationError(f"未知的决策筛选值：{decision}")
        limit = max(1, min(int(limit), 200))
        offset = max(0, int(offset))
        items, total = self.products.list(
            search=search,
            decision=decision,
            marketplace=marketplace,
            category=category,
            status=status,
            limit=limit,
            offset=offset,
        )
        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "categories": self.products.categories(),
            "marketplaces": [
                {"code": code, "label": MARKETPLACES[code]}
                for code in MARKETPLACES
                if code in {c["code"] for c in self.products.marketplaces()}
            ],
        }

    def get_detail(self, product_id: int) -> dict[str, Any]:
        product = self.products.get(product_id)
        if product is None:
            raise NotFoundError(f"产品不存在：{product_id}")
        history = self.scores.list_for_product(product_id)
        return {
            **product,
            "latest_score": history[0] if history else None,
            "score_history": history,
        }

    def get_product_or_404(self, product_id: int) -> dict[str, Any]:
        product = self.products.get(product_id)
        if product is None:
            raise NotFoundError(f"产品不存在：{product_id}")
        return product

    # ---------- 写操作 ----------
    def create(self, payload: ProductCreate) -> dict[str, Any]:
        data = payload.model_dump()
        if self.products.get_by_sku(data["sku"]):
            raise ConflictError(f"SKU 已存在：{data['sku']}", details={"field": "sku"})
        result = self.scoring.score(data)
        try:
            with self.db.session() as conn:
                product_id = self.products.insert(conn, data)
                snapshot = self.scoring.build_snapshot(product_id, result)
                self.scores.insert(conn, snapshot)
                conn.commit()
        except sqlite3.IntegrityError as exc:
            raise ConflictError(f"SKU 已存在：{data['sku']}", details={"field": "sku"}) from exc
        return self.get_detail(product_id)

    def update(self, product_id: int, payload: ProductUpdate) -> dict[str, Any]:
        existing = self.get_product_or_404(product_id)
        data = payload.model_dump()
        if self.products.get_by_sku(data["sku"], exclude_id=existing["id"]):
            raise ConflictError(f"SKU 已存在：{data['sku']}", details={"field": "sku"})
        result = self.scoring.score(data)
        try:
            with self.db.session() as conn:
                updated = self.products.update(conn, product_id, data)
                if updated == 0:
                    raise NotFoundError(f"产品不存在：{product_id}")
                snapshot = self.scoring.build_snapshot(product_id, result)
                self.scores.insert(conn, snapshot)
                conn.commit()
        except sqlite3.IntegrityError as exc:
            raise ConflictError(f"SKU 已存在：{data['sku']}", details={"field": "sku"}) from exc
        return self.get_detail(product_id)

    def delete(self, product_id: int) -> None:
        with self.db.session() as conn:
            deleted = self.products.delete(conn, product_id)
            conn.commit()
        if deleted == 0:
            raise NotFoundError(f"产品不存在：{product_id}")

    def recalculate(self, product_id: int) -> dict[str, Any]:
        product = self.get_product_or_404(product_id)
        result = self.scoring.score(product)
        with self.db.session() as conn:
            snapshot = self.scoring.build_snapshot(product_id, result)
            self.scores.insert(conn, snapshot)
            conn.commit()
        return self.get_detail(product_id)

    # ---------- 总览 ----------
    def dashboard(self) -> dict[str, Any]:
        stats = self.products.dashboard()
        by_decision = {key: int(stats["by_decision"].get(key, 0)) for key in DECISION_LABELS}
        recent_items, _ = self.products.list(limit=5, offset=0)
        return {
            "total_products": stats["total_products"],
            "by_decision": by_decision,
            "avg_score": stats["avg_score"],
            "avg_net_margin": stats["avg_net_margin"],
            "gate_passed": stats["gate_passed"],
            "by_category": stats["by_category"],
            "report_count": stats["report_count"],
            "recent": recent_items,
            "decision_labels": DECISION_LABELS,
        }
