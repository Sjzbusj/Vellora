"""读取、校验和缓存选品规则。"""
from __future__ import annotations

import copy
import json
from decimal import Decimal
from pathlib import Path

from ..constants import DIMENSION_FIELDS

EXPECTED_GATE_CODES = (
    "stable_demand",
    "competition_enterable",
    "profit_meets_minimum",
    "supply_chain_stable",
    "logistics_suitable",
    "compliance_low_risk",
    "after_sales_manageable",
    "platform_matched",
)


class RuleConfigError(RuntimeError):
    pass


class RulesService:
    def __init__(self, rules_path: Path):
        self.rules_path = Path(rules_path)
        self._cache_key: tuple[int, int] | None = None
        self._cache: dict | None = None

    def load(self) -> dict:
        if not self.rules_path.exists():
            raise RuleConfigError(f"规则文件不存在：{self.rules_path}")
        stat = self.rules_path.stat()
        key = (stat.st_mtime_ns, stat.st_size)
        if self._cache_key == key and self._cache is not None:
            return copy.deepcopy(self._cache)
        try:
            raw = json.loads(self.rules_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise RuleConfigError(f"规则文件不是合法 JSON：{exc}") from exc
        self._validate(raw)
        self._cache_key = key
        self._cache = raw
        return copy.deepcopy(raw)

    @staticmethod
    def _validate(raw: dict) -> None:
        if not isinstance(raw, dict):
            raise RuleConfigError("规则文件顶层必须是对象")
        weights = raw.get("weights")
        if not isinstance(weights, dict) or set(weights.keys()) != set(DIMENSION_FIELDS):
            raise RuleConfigError("weights 必须包含且仅包含 8 个评分维度：" + ", ".join(DIMENSION_FIELDS))
        total = sum((Decimal(str(v)) for v in weights.values()), Decimal("0"))
        if any(Decimal(str(v)) <= 0 for v in weights.values()):
            raise RuleConfigError("weights 中每个权重必须大于 0")
        if total != Decimal("1"):
            raise RuleConfigError(f"weights 之和必须等于 1，当前为 {total}")

        thresholds = raw.get("decision_thresholds") or {}
        try:
            kd = float(thresholds["key_development"])
            sb = float(thresholds["small_batch_test"])
            watch = float(thresholds["watch"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RuleConfigError("decision_thresholds 必须包含 key_development / small_batch_test / watch") from exc
        if not (100 >= kd > sb > watch >= 0):
            raise RuleConfigError("决策阈值必须满足 100 ≥ 重点开发 > 小批量测试 > 观察 ≥ 0")

        gates = raw.get("hard_gates")
        if not isinstance(gates, list):
            raise RuleConfigError("hard_gates 必须是数组")
        codes = [g.get("code") for g in gates if isinstance(g, dict)]
        if tuple(codes) != EXPECTED_GATE_CODES:
            raise RuleConfigError("hard_gates 必须按既定顺序包含 8 个硬性门槛：" + ", ".join(EXPECTED_GATE_CODES))

        profit = raw.get("profit") or {}
        try:
            minimum = Decimal(str(profit["minimum_net_margin"]))
            target = Decimal(str(profit["target_net_margin"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise RuleConfigError("profit 必须包含 minimum_net_margin / target_net_margin") from exc
        if not (Decimal("0") <= minimum < target):
            raise RuleConfigError("净利润门槛必须满足 0 ≤ minimum_net_margin < target_net_margin")

        ratings = raw.get("ratings") or {}
        try:
            rmin = int(ratings["min"])
            rmax = int(ratings["max"])
            gmin = int(ratings["gate_min"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RuleConfigError("ratings 必须包含 min / max / gate_min") from exc
        if not (rmin <= gmin <= rmax):
            raise RuleConfigError("ratings 必须满足 min ≤ gate_min ≤ max")
