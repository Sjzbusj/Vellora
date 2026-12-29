"""产品 CRUD、重算与单产品评分卡导出接口。"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response, status

from ..container import Container
from ..schemas.product import ProductCreate, ProductDetail, ProductListResponse, ProductUpdate
from ..services.rules_service import RuleConfigError
from .deps import binary_response, get_container

router = APIRouter(prefix="/api/products", tags=["products"])


@router.get("", response_model=ProductListResponse)
def list_products(
    search: str = Query(default="", max_length=200),
    decision: str = Query(default=""),
    marketplace: str = Query(default=""),
    category: str = Query(default="", max_length=100),
    status_filter: str = Query(default="", alias="status"),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    container: Container = Depends(get_container),
):
    return container.product_service.list_products(
        search=search,
        decision=decision,
        marketplace=marketplace,
        category=category,
        status=status_filter,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=ProductDetail, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, container: Container = Depends(get_container)):
    return container.product_service.create(payload)


@router.get("/{product_id}", response_model=ProductDetail)
def get_product(product_id: int, container: Container = Depends(get_container)):
    return container.product_service.get_detail(product_id)


@router.put("/{product_id}", response_model=ProductDetail)
def update_product(product_id: int, payload: ProductUpdate, container: Container = Depends(get_container)):
    return container.product_service.update(product_id, payload)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: int, container: Container = Depends(get_container)) -> Response:
    container.product_service.delete(product_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{product_id}/recalculate", response_model=ProductDetail)
def recalculate_product(product_id: int, container: Container = Depends(get_container)):
    return container.product_service.recalculate(product_id)


@router.get("/{product_id}/export/excel")
def export_product_excel(product_id: int, container: Container = Depends(get_container)):
    detail = container.product_service.get_detail(product_id)
    try:
        content = container.export_service.export_product_scorecard(detail)
    except RuleConfigError as exc:
        raise RuntimeError(str(exc)) from exc
    stamp = datetime.now().strftime("%Y%m%d")
    filename = f"选品评分卡_{detail['sku']}_{stamp}.xlsx"
    return binary_response(
        content,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename,
        f"scorecard_{detail['sku']}_{stamp}.xlsx",
    )
