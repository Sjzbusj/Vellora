"""测试数据构造工具：利润测算输入、评分输入、产品创建载荷、Excel/CSV 文件构造。"""
from __future__ import annotations

import io
from decimal import Decimal
from typing import Any

from openpyxl import Workbook

from backend.app.services.import_service import IMPORT_FIELDS, SAMPLE_PRODUCT_ROWS


def profit_input(**overrides: Any) -> dict[str, Any]:
    """手工核算用利润输入：售价 100 的基线，成本合计 83.70，毛利 16.30。"""
    base: dict[str, Any] = {
        "estimated_sell_price": "100.00",
        "purchase_price": "30.00",
        "first_leg_shipping_cost": "10.00",
        "last_leg_shipping_cost": "8.00",
        "platform_fee_rate": "0.15",
        "advertising_cost": "12.00",
        "storage_cost": "2.00",
        "return_rate": "0.05",
        "return_handling_cost": "6.00",
        "warranty_cost": "1.50",
        "tax_rate": "0.02",
        "exchange_loss_rate": "0.005",
    }
    base.update(overrides)
    return base


def scoring_input(**overrides: Any) -> dict[str, Any]:
    """评分输入：全部评分 4 分、门槛全部满足；默认广告费 8.00 时毛利 20.30、综合得分 80.22。"""
    base: dict[str, Any] = {
        **profit_input(advertising_cost="8.00"),
        "demand_rating": 4,
        "demand_verified": True,
        "competition_rating": 4,
        "supply_chain_rating": 4,
        "logistics_rating": 4,
        "compliance_rating": 4,
        "after_sales_rating": 4,
        "growth_rating": 4,
        "platform_matched": True,
    }
    base.update(overrides)
    return base


def product_payload(**overrides: Any) -> dict[str, Any]:
    """POST /api/products 的合法 JSON 载荷（默认 80.22 分、重点开发）。"""
    base: dict[str, Any] = {
        "sku": "T-PRODUCT-001",
        "name": "测试产品 皮卡货箱侧踏板 2019-2024 重型钢制",
        "category": "皮卡外部改装件",
        "marketplace": "amazon",
        "country": "US",
        "product_url": "",
        "supplier_name": "测试供应商",
        "purchase_price": "30.00",
        "moq": 50,
        "weight_kg": "12.50",
        "package_length_cm": "120.00",
        "package_width_cm": "30.00",
        "package_height_cm": "18.00",
        "estimated_sell_price": "100.00",
        "first_leg_shipping_cost": "10.00",
        "last_leg_shipping_cost": "8.00",
        "platform_fee_rate": "0.15",
        "advertising_cost": "8.00",
        "storage_cost": "2.00",
        "return_rate": "0.05",
        "return_handling_cost": "6.00",
        "warranty_cost": "1.50",
        "tax_rate": "0.02",
        "exchange_loss_rate": "0.005",
        "demand_rating": 4,
        "demand_verified": True,
        "competition_rating": 4,
        "supply_chain_rating": 4,
        "logistics_rating": 4,
        "compliance_rating": 4,
        "after_sales_rating": 4,
        "growth_rating": 4,
        "platform_matched": True,
        "notes": "",
        "status": "active",
    }
    base.update(overrides)
    return base


HEADERS = [spec.header for spec in IMPORT_FIELDS]


def _sample_row(**overrides: Any) -> list[Any]:
    data = dict(SAMPLE_PRODUCT_ROWS[0])
    data.update(overrides)
    return [data.get(spec.field) for spec in IMPORT_FIELDS]


def rows_as_values(rows: list[dict[str, Any]]) -> list[list[Any]]:
    return [[row.get(spec.field) for spec in IMPORT_FIELDS] for row in rows]


def build_xlsx(rows: list[list[Any]], headers: list[str] | None = None, title: str = "导入数据") -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = title
    sheet.append(headers if headers is not None else HEADERS)
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    workbook.close()
    return buffer.getvalue()


def build_csv(rows: list[list[Any]], headers: list[str] | None = None, encoding: str = "utf-8-sig") -> bytes:
    import csv

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(headers if headers is not None else HEADERS)
    for row in rows:
        writer.writerow(["" if cell is None else cell for cell in row])
    return buffer.getvalue().encode(encoding)


def sample_rows(count: int = 1, **overrides: Any) -> list[list[Any]]:
    """基于模板示例数据生成 count 行；多行时自动追加序号，避免 SKU 重复。"""
    result = []
    for idx in range(count):
        row = _sample_row(**overrides)
        if count > 1:
            row[0] = f"{row[0]}-{idx + 1}"
        result.append(row)
    return result


def q(value: Any) -> Decimal:
    return Decimal(str(value))
