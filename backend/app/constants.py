"""业务常量与字段集合。"""
from __future__ import annotations

MARKETPLACES: dict[str, str] = {
    "amazon": "Amazon",
    "tiktok_shop": "TikTok Shop",
    "ebay": "eBay",
    "shopify": "独立站",
    "other": "其他平台",
}

DECISION_LABELS: dict[str, str] = {
    "key_development": "重点开发",
    "small_batch_test": "小批量测试",
    "watch": "观察",
    "reject": "淘汰",
}

MARKETPLACE_ALIASES: dict[str, str] = {
    "amazon": "amazon",
    "亚马逊": "amazon",
    "tiktok shop": "tiktok_shop",
    "tiktok_shop": "tiktok_shop",
    "tiktok": "tiktok_shop",
    "抖音小店": "tiktok_shop",
    "ebay": "ebay",
    "shopify": "shopify",
    "独立站": "shopify",
    "other": "other",
    "其他": "other",
    "其他平台": "other",
}

MONEY_FIELDS: tuple[str, ...] = (
    "purchase_price",
    "estimated_sell_price",
    "first_leg_shipping_cost",
    "last_leg_shipping_cost",
    "advertising_cost",
    "storage_cost",
    "return_handling_cost",
    "warranty_cost",
)

RATE_FIELDS: tuple[str, ...] = (
    "platform_fee_rate",
    "return_rate",
    "tax_rate",
    "exchange_loss_rate",
)

DIMENSION_FIELDS: tuple[str, ...] = (
    "demand",
    "competition",
    "profit",
    "supply_chain",
    "logistics",
    "compliance",
    "after_sales",
    "growth",
)

DIMENSION_LABELS: dict[str, str] = {
    "demand": "需求强度",
    "competition": "竞争机会",
    "profit": "利润质量",
    "supply_chain": "供应链",
    "logistics": "物流仓储",
    "compliance": "合规安全",
    "after_sales": "售后风险",
    "growth": "增长潜力",
}

DIMENSION_RATING_FIELDS: dict[str, str] = {
    "demand": "demand_rating",
    "competition": "competition_rating",
    "supply_chain": "supply_chain_rating",
    "logistics": "logistics_rating",
    "compliance": "compliance_rating",
    "after_sales": "after_sales_rating",
    "growth": "growth_rating",
}

PRODUCT_COLUMNS: tuple[str, ...] = (
    "sku",
    "name",
    "category",
    "marketplace",
    "country",
    "product_url",
    "supplier_name",
    "purchase_price",
    "moq",
    "weight_kg",
    "package_length_cm",
    "package_width_cm",
    "package_height_cm",
    "estimated_sell_price",
    "first_leg_shipping_cost",
    "last_leg_shipping_cost",
    "platform_fee_rate",
    "advertising_cost",
    "storage_cost",
    "return_rate",
    "return_handling_cost",
    "warranty_cost",
    "tax_rate",
    "exchange_loss_rate",
    "demand_rating",
    "demand_verified",
    "competition_rating",
    "supply_chain_rating",
    "logistics_rating",
    "compliance_rating",
    "after_sales_rating",
    "growth_rating",
    "platform_matched",
    "notes",
    "status",
)
