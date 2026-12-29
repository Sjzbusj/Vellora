"""通用小工具。"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def pct(value: Decimal | str | float, digits: int = 2) -> str:
    """把 0-1 的比率格式化成百分数文本，例如 0.1234 -> '12.34%'。"""
    quant = Decimal(1).scaleb(-digits)
    return f"{(Decimal(str(value)) * 100).quantize(quant, rounding=ROUND_HALF_UP)}%"
