"""Excel / CSV 导入：字段规格、示例数据与校验导入服务。"""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from pydantic import ValidationError as PydanticValidationError

from ..constants import MARKETPLACE_ALIASES, MARKETPLACES
from ..errors import ValidationError
from ..repositories.base import connection
from ..schemas.ai import ImportPreviewRow, ImportResult
from ..schemas.product import ProductCreate
from ..utils import now_iso
from .scoring_service import ScoringService

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_DATA_ROWS = 1000


@dataclass(frozen=True)
class ImportField:
    header: str
    field: str
    kind: str
    required: bool
    default: Any = ""
    help: str = ""


IMPORT_FIELDS: tuple[ImportField, ...] = (
    ImportField("SKU*", "sku", "sku", True, help="唯一产品编码，只能包含非空白字符，例如 PT-FENDER-001。重复 SKU 会报错。"),
    ImportField("产品名称*", "name", "text", True, help="产品名称，建议包含车型/年款/位置/材质等关键信息。"),
    ImportField("品类*", "category", "text", True, help="例如：皮卡外部改装件、重卡外部改装件。"),
    ImportField("平台*", "marketplace", "marketplace", True, help="Amazon / TikTok Shop / eBay / 独立站 / 其他。"),
    ImportField("国家/市场", "country", "country", False, "US", "两位国家代码，默认 US。"),
    ImportField("产品链接", "product_url", "text", False, "", "竞品或产品参考链接，可留空。"),
    ImportField("供应商名称", "supplier_name", "text", False, "", "供应商简称，可留空。"),
    ImportField("采购价(USD)*", "purchase_price", "money", True, help="单件采购成本，美元，≥0。"),
    ImportField("MOQ", "moq", "int", False, 1, "最小起订量，正整数，默认 1。"),
    ImportField("重量(kg)", "weight_kg", "money", False, 0, "单件包装重量，kg；建议如实填写以复核物流。"),
    ImportField("包装长(cm)", "package_length_cm", "money", False, 0, "单件包装长度，cm。"),
    ImportField("包装宽(cm)", "package_width_cm", "money", False, 0, "单件包装宽度，cm。"),
    ImportField("包装高(cm)", "package_height_cm", "money", False, 0, "单件包装高度，cm。"),
    ImportField("预计售价(USD)*", "estimated_sell_price", "money", True, help="预计成交价，美元，必须大于 0。"),
    ImportField("头程运费(USD)*", "first_leg_shipping_cost", "money", True, help="工厂到海外仓/头程单件分摊，美元，≥0。"),
    ImportField("尾程运费(USD)*", "last_leg_shipping_cost", "money", True, help="尾程配送/平台履约单件费用，美元，≥0。"),
    ImportField("平台佣金率(%)*", "platform_fee_rate", "percent", True, help="按百分比填写，例如 15 表示 15%。范围 0–100。"),
    ImportField("广告费(USD/件)*", "advertising_cost", "money", True, help="单件预计广告费，美元，≥0。"),
    ImportField("仓储费(USD/件)*", "storage_cost", "money", True, help="单件仓储与操作费，美元，≥0。"),
    ImportField("退货率(%)*", "return_rate", "percent", True, help="按百分比填写，例如 6 表示 6%。范围 0–100。"),
    ImportField("退货处理费(USD/件)", "return_handling_cost", "money", False, 0, "退货单件处理/重发成本，用于计算退货摊销，默认 0。"),
    ImportField("质保/售后费(USD/件)", "warranty_cost", "money", False, 0, "单件质保/售后预提，默认 0。"),
    ImportField("税费率(%)", "tax_rate", "percent", False, 0, "按百分比填写，默认 0。"),
    ImportField("汇损率(%)", "exchange_loss_rate", "percent", False, 0, "按百分比填写，例如 0.6 表示 0.6%，默认 0。"),
    ImportField("需求评分(1-5)*", "demand_rating", "rating", True, help="1=很弱，5=很强；需真实验证，至少 3 分且需求已验证才通过门槛。"),
    ImportField("需求已验证(是/否)*", "demand_verified", "bool", True, help="是否已有真实搜索量、销量或广告测试等需求证据。"),
    ImportField("竞争机会评分(1-5)*", "competition_rating", "rating", True, help="1=极度红海/不可进入，5=竞争机会很好；至少 3 分通过门槛。"),
    ImportField("供应链评分(1-5)*", "supply_chain_rating", "rating", True, help="1=极不稳定，5=非常稳定；至少 3 分通过门槛。"),
    ImportField("物流评分(1-5)*", "logistics_rating", "rating", True, help="1=极不适配，5=非常适配；至少 3 分通过门槛。"),
    ImportField("合规安全评分(1-5)*", "compliance_rating", "rating", True, help="1=高风险，5=低风险；至少 3 分通过门槛。汽配需特别关注认证/专利/商标。"),
    ImportField("售后可控评分(1-5)*", "after_sales_rating", "rating", True, help="1=售后不可控，5=可控；至少 3 分通过门槛。"),
    ImportField("增长潜力评分(1-5)*", "growth_rating", "rating", True, help="1=很低，5=很高。"),
    ImportField("平台模式匹配(是/否)*", "platform_matched", "bool", True, help="产品与平台、履约模式和店铺定位是否匹配。"),
    ImportField("备注", "notes", "text", False, "", "补充说明，可留空。"),
)

FIELD_BY_NAME: dict[str, ImportField] = {spec.field: spec for spec in IMPORT_FIELDS}


def _norm_header(value: Any) -> str:
    text = "" if value is None else str(value)
    text = text.strip().replace("\n", "").replace("\r", "").replace(" ", "")
    text = text.replace("（", "(").replace("）", ")").replace("％", "%")
    while text.endswith("*"):
        text = text[:-1]
    return text.upper()


HEADER_TO_FIELD: dict[str, ImportField] = {}
for _spec in IMPORT_FIELDS:
    HEADER_TO_FIELD[_norm_header(_spec.header)] = _spec

__all__ = [
    "IMPORT_FIELDS",
    "HEADER_TO_FIELD",
    "SAMPLE_PRODUCT_ROWS",
    "ImportService",
    "TemplateData",
]


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


class FieldError(Exception):
    pass


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _parse_text(raw: Any, spec: ImportField) -> Any:
    text = _cell_text(raw)
    if text == "":
        if spec.required:
            raise FieldError("为必填项，不能为空")
        return spec.default
    return text


def _parse_sku(raw: Any) -> str:
    text = _cell_text(raw)
    if not text:
        raise FieldError("为必填项，不能为空")
    if any(ch.isspace() for ch in text):
        raise FieldError("不能包含空白字符")
    return text.upper()


def _parse_money(raw: Any, spec: ImportField) -> Decimal:
    if _is_blank(raw):
        if spec.required:
            raise FieldError("为必填项，不能为空")
        return Decimal(str(spec.default)).quantize(Decimal("0.01"))
    if isinstance(raw, bool):
        raise FieldError("必须为数字金额")
    if isinstance(raw, (int, float, Decimal)):
        try:
            value = Decimal(str(raw))
        except InvalidOperation as exc:
            raise FieldError("必须为数字金额") from exc
    else:
        text = str(raw).strip().replace(",", "").replace("$", "").replace("USD", "").replace("usd", "").strip()
        if text == "":
            raise FieldError("必须为数字金额")
        try:
            value = Decimal(text)
        except InvalidOperation as exc:
            raise FieldError(f"必须为数字金额，当前值：{raw}") from exc
    if not value.is_finite():
        raise FieldError("必须为有限数字")
    if value < 0:
        raise FieldError("不能为负数")
    try:
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise FieldError("金额数值过大") from exc


def _parse_percent(raw: Any, spec: ImportField) -> Decimal:
    if _is_blank(raw):
        if spec.required:
            raise FieldError("为必填项，不能为空")
        value = Decimal(str(spec.default))
    elif isinstance(raw, bool):
        raise FieldError("必须为 0–100 的百分比数字")
    elif isinstance(raw, (int, float, Decimal)):
        value = Decimal(str(raw))
    else:
        text = str(raw).strip().replace("%", "").replace("％", "").replace(",", "").strip()
        try:
            value = Decimal(text)
        except InvalidOperation as exc:
            raise FieldError(f"必须为 0–100 的百分比数字，当前值：{raw}") from exc
    if not value.is_finite() or value < 0 or value > 100:
        raise FieldError("必须在 0–100 之间（按百分比填写，例如 15 表示 15%）")
    return (value / Decimal("100")).quantize(Decimal("0.000001"))


def _parse_rating(raw: Any, spec: ImportField) -> int:
    if _is_blank(raw):
        raise FieldError("为必填项，不能为空")
    if isinstance(raw, bool):
        raise FieldError("必须为 1–5 的整数")
    try:
        value = Decimal(str(raw).strip())
    except InvalidOperation as exc:
        raise FieldError(f"必须为 1–5 的整数，当前值：{raw}") from exc
    if not value.is_finite() or value != value.to_integral_value():
        raise FieldError("必须为 1–5 的整数")
    number = int(value)
    if not 1 <= number <= 5:
        raise FieldError("必须在 1–5 之间")
    return number


def _parse_bool(raw: Any, spec: ImportField) -> bool:
    if _is_blank(raw):
        raise FieldError("为必填项，请填写 是 或 否")
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float, Decimal)) and not isinstance(raw, bool):
        if Decimal(str(raw)) == 1:
            return True
        if Decimal(str(raw)) == 0:
            return False
        raise FieldError("请填写 是 或 否")
    text = str(raw).strip().lower()
    if text in {"是", "yes", "y", "true", "1", "已验证", "通过"}:
        return True
    if text in {"否", "no", "n", "false", "0", "未验证", "未通过"}:
        return False
    raise FieldError(f"请填写 是 或 否，当前值：{raw}")


def _parse_int(raw: Any, spec: ImportField) -> int:
    if _is_blank(raw):
        return int(spec.default)
    if isinstance(raw, bool):
        raise FieldError("必须为正整数")
    try:
        value = Decimal(str(raw).strip())
    except InvalidOperation as exc:
        raise FieldError(f"必须为正整数，当前值：{raw}") from exc
    if not value.is_finite() or value != value.to_integral_value() or value < 1:
        raise FieldError("必须为大于等于 1 的整数")
    if value > 1_000_000:
        raise FieldError("MOQ 不能超过 1,000,000")
    return int(value)


def _parse_marketplace(raw: Any) -> str:
    text = _cell_text(raw)
    if not text:
        raise FieldError("为必填项，可选：Amazon、TikTok Shop、eBay、独立站、其他")
    key = " ".join(text.lower().split())
    code = MARKETPLACE_ALIASES.get(key)
    if code is None:
        code = MARKETPLACE_ALIASES.get(text)
    if code is None:
        raise FieldError(f"不支持的平台“{text}”，可选：Amazon、TikTok Shop、eBay、独立站、其他")
    return code


def _parse_country(raw: Any, spec: ImportField) -> str:
    text = _cell_text(raw).upper()
    if text == "":
        return "US"
    if len(text) != 2 or not text.isalpha():
        raise FieldError("请填写两位字母代码，例如 US、CA、UK、DE")
    return text


def _parse_value(spec: ImportField, raw: Any) -> Any:
    if spec.kind == "text":
        return _parse_text(raw, spec)
    if spec.kind == "sku":
        return _parse_sku(raw)
    if spec.kind == "money":
        return _parse_money(raw, spec)
    if spec.kind == "percent":
        return _parse_percent(raw, spec)
    if spec.kind == "rating":
        return _parse_rating(raw, spec)
    if spec.kind == "bool":
        return _parse_bool(raw, spec)
    if spec.kind == "int":
        return _parse_int(raw, spec)
    if spec.kind == "marketplace":
        return _parse_marketplace(raw)
    if spec.kind == "country":
        return _parse_country(raw, spec)
    raise FieldError("未知字段类型")


# 示例数据：覆盖“重点开发 / 小批量测试 / 观察 / 淘汰（门槛未通过）”四种结论。
# 百分数字段按百分比数值填写（15 表示 15%），布尔字段用“是/否”。
SAMPLE_PRODUCT_ROWS: tuple[dict[str, Any], ...] = (
    {
        "sku": "PT-FENDER-001",
        "name": "Dodge Ram 1500 2019-2024 货箱侧踏板 5.5ft 床 重型钢制",
        "category": "皮卡外部改装件",
        "marketplace": "Amazon",
        "country": "US",
        "product_url": "https://example.com/competitor/ram-1500-step",
        "supplier_name": "宁波某汽配厂",
        "purchase_price": 58.0,
        "moq": 20,
        "weight_kg": 12.5,
        "package_length_cm": 120,
        "package_width_cm": 30,
        "package_height_cm": 18,
        "estimated_sell_price": 169.99,
        "first_leg_shipping_cost": 9.5,
        "last_leg_shipping_cost": 18.0,
        "platform_fee_rate": 15,
        "advertising_cost": 14.0,
        "storage_cost": 2.2,
        "return_rate": 5.5,
        "return_handling_cost": 6.0,
        "warranty_cost": 2.0,
        "tax_rate": 0,
        "exchange_loss_rate": 0.6,
        "demand_rating": 5,
        "demand_verified": "是",
        "competition_rating": 4,
        "supply_chain_rating": 4,
        "logistics_rating": 3,
        "compliance_rating": 4,
        "after_sales_rating": 4,
        "growth_rating": 4,
        "platform_matched": "是",
        "notes": "示例：四项门槛均通过，评分进入重点开发区间。",
    },
    {
        "sku": "PT-BUMPER-002",
        "name": "Ford F-150 2015-2020 前保险杠护杠 越野防撞杠 黑色粉末涂层",
        "category": "皮卡外部改装件",
        "marketplace": "Amazon",
        "country": "US",
        "product_url": "",
        "supplier_name": "常州某金属厂",
        "purchase_price": 82.0,
        "moq": 10,
        "weight_kg": 22.0,
        "package_length_cm": 190,
        "package_width_cm": 45,
        "package_height_cm": 35,
        "estimated_sell_price": 229.99,
        "first_leg_shipping_cost": 18.0,
        "last_leg_shipping_cost": 32.0,
        "platform_fee_rate": 15,
        "advertising_cost": 22.0,
        "storage_cost": 4.5,
        "return_rate": 7.0,
        "return_handling_cost": 10.0,
        "warranty_cost": 3.0,
        "tax_rate": 0,
        "exchange_loss_rate": 0.6,
        "demand_rating": 4,
        "demand_verified": "是",
        "competition_rating": 3,
        "supply_chain_rating": 4,
        "logistics_rating": 2,
        "compliance_rating": 3,
        "after_sales_rating": 3,
        "growth_rating": 3,
        "platform_matched": "是",
        "notes": "示例：物流评分 2/5，门槛未通过，直接淘汰（大件尾程与破损风险）。",
    },
    {
        "sku": "PT-MIRROR-003",
        "name": "RAM 2500/3500 拖车后视镜 加热 LED 转向灯 一对装",
        "category": "皮卡外部改装件",
        "marketplace": "Amazon",
        "country": "US",
        "product_url": "",
        "supplier_name": "广州某电子厂",
        "purchase_price": 46.0,
        "moq": 30,
        "weight_kg": 6.8,
        "package_length_cm": 55,
        "package_width_cm": 35,
        "package_height_cm": 24,
        "estimated_sell_price": 139.99,
        "first_leg_shipping_cost": 7.0,
        "last_leg_shipping_cost": 14.0,
        "platform_fee_rate": 15,
        "advertising_cost": 16.0,
        "storage_cost": 1.8,
        "return_rate": 9.0,
        "return_handling_cost": 5.0,
        "warranty_cost": 2.5,
        "tax_rate": 0,
        "exchange_loss_rate": 0.6,
        "demand_rating": 4,
        "demand_verified": "是",
        "competition_rating": 3,
        "supply_chain_rating": 4,
        "logistics_rating": 4,
        "compliance_rating": 2,
        "after_sales_rating": 3,
        "growth_rating": 3,
        "platform_matched": "是",
        "notes": "示例：合规安全评分 2/5，涉及灯光/道路法规与车型适配，门槛未通过直接淘汰。",
    },
    {
        "sku": "PT-RACK-004",
        "name": "Toyota Tacoma 2005-2023 货箱龙门架 可调高度 碳钢 承重 300kg",
        "category": "皮卡外部改装件",
        "marketplace": "Amazon",
        "country": "US",
        "product_url": "",
        "supplier_name": "宁波某汽配厂",
        "purchase_price": 62.0,
        "moq": 15,
        "weight_kg": 18.0,
        "package_length_cm": 140,
        "package_width_cm": 40,
        "package_height_cm": 12,
        "estimated_sell_price": 194.99,
        "first_leg_shipping_cost": 12.0,
        "last_leg_shipping_cost": 24.0,
        "platform_fee_rate": 15,
        "advertising_cost": 18.0,
        "storage_cost": 3.0,
        "return_rate": 4.0,
        "return_handling_cost": 8.0,
        "warranty_cost": 2.0,
        "tax_rate": 0,
        "exchange_loss_rate": 0.5,
        "demand_rating": 4,
        "demand_verified": "是",
        "competition_rating": 4,
        "supply_chain_rating": 3,
        "logistics_rating": 3,
        "compliance_rating": 4,
        "after_sales_rating": 4,
        "growth_rating": 4,
        "platform_matched": "是",
        "notes": "示例：全部门槛通过，综合得分处于小批量测试区间。",
    },
    {
        "sku": "PT-LIGHT-005",
        "name": "Chevrolet Silverado 1500 2019-2024 LED 尾灯总成 熏黑 一对",
        "category": "皮卡外部改装件",
        "marketplace": "eBay",
        "country": "US",
        "product_url": "",
        "supplier_name": "广州某电子厂",
        "purchase_price": 52.0,
        "moq": 10,
        "weight_kg": 5.2,
        "package_length_cm": 60,
        "package_width_cm": 30,
        "package_height_cm": 22,
        "estimated_sell_price": 159.99,
        "first_leg_shipping_cost": 8.0,
        "last_leg_shipping_cost": 15.0,
        "platform_fee_rate": 12,
        "advertising_cost": 16.0,
        "storage_cost": 1.5,
        "return_rate": 8.0,
        "return_handling_cost": 6.0,
        "warranty_cost": 2.0,
        "tax_rate": 0,
        "exchange_loss_rate": 0.6,
        "demand_rating": 5,
        "demand_verified": "否",
        "competition_rating": 4,
        "supply_chain_rating": 4,
        "logistics_rating": 4,
        "compliance_rating": 3,
        "after_sales_rating": 3,
        "growth_rating": 4,
        "platform_matched": "是",
        "notes": "示例：总分高但需求未验证，门槛未通过直接淘汰；补齐真实需求证据后可复算。",
    },
    {
        "sku": "PT-MUD-006",
        "name": "通用皮卡挡泥板 4 件套 橡胶 防溅挡板",
        "category": "皮卡外部改装件",
        "marketplace": "eBay",
        "country": "US",
        "product_url": "",
        "supplier_name": "台州某橡塑厂",
        "purchase_price": 11.0,
        "moq": 50,
        "weight_kg": 2.4,
        "package_length_cm": 45,
        "package_width_cm": 30,
        "package_height_cm": 12,
        "estimated_sell_price": 34.99,
        "first_leg_shipping_cost": 3.0,
        "last_leg_shipping_cost": 5.0,
        "platform_fee_rate": 12,
        "advertising_cost": 2.2,
        "storage_cost": 0.5,
        "return_rate": 5.0,
        "return_handling_cost": 2.0,
        "warranty_cost": 0.5,
        "tax_rate": 0,
        "exchange_loss_rate": 0.5,
        "demand_rating": 3,
        "demand_verified": "是",
        "competition_rating": 3,
        "supply_chain_rating": 3,
        "logistics_rating": 3,
        "compliance_rating": 3,
        "after_sales_rating": 3,
        "growth_rating": 3,
        "platform_matched": "是",
        "notes": "示例：门槛全部通过，但综合得分处于观察区间，利润缓冲偏薄。",
    },
)

# openpyxl 模板需要按字段名取值
SAMPLE_ROWS_BY_FIELD: tuple[dict[str, Any], ...] = tuple(SAMPLE_PRODUCT_ROWS)


def read_table(filename: str, content: bytes) -> tuple[list[str], list[tuple[int, list[Any]]]]:
    suffix = Path(filename).suffix.lower()
    if suffix in {".xlsx", ".xlsm"}:
        try:
            workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as exc:  # openpyxl 会抛出多种压缩/XML异常
            raise ValidationError(f"无法读取 Excel 文件，请确认文件未损坏且为 .xlsx 格式：{exc}") from exc
        try:
            sheet = workbook.active
            raw_rows = [(idx, list(row)) for idx, row in enumerate(sheet.iter_rows(values_only=True), start=1)]
        finally:
            workbook.close()
    elif suffix == ".csv":
        text: str | None = None
        for encoding in ("utf-8-sig", "gb18030"):
            try:
                text = content.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValidationError("CSV 编码无法识别，请使用 UTF-8 或 GBK 编码保存")
        raw_rows = [(idx, row) for idx, row in enumerate(csv.reader(io.StringIO(text)), start=1)]
    elif suffix == ".xls":
        raise ValidationError("暂不支持旧版 .xls，请在 Excel/WPS 中另存为 .xlsx 或 .csv 后再导入")
    else:
        raise ValidationError("仅支持 .xlsx、.xlsm 或 .csv 文件")

    # 跳过开头的空行，第一行非空行作为表头
    header_pos = None
    for pos, (_row_num, row) in enumerate(raw_rows):
        if any(not _is_blank(cell) for cell in row):
            header_pos = pos
            break
    if header_pos is None:
        raise ValidationError("文件为空，未找到表头")
    headers = [("" if cell is None else str(cell)).strip() for cell in raw_rows[header_pos][1]]
    rows: list[tuple[int, list[Any]]] = []
    for row_num, row in raw_rows[header_pos + 1 :]:
        if not any(not _is_blank(cell) for cell in row):
            continue
        rows.append((row_num, list(row)))
    if len(rows) > MAX_DATA_ROWS:
        raise ValidationError(f"单次最多导入 {MAX_DATA_ROWS} 行，当前 {len(rows)} 行，请拆分文件")
    return headers, rows


def _serialize_errors(errors: list[dict[str, Any]]) -> str:
    return json.dumps(errors, ensure_ascii=False)


class ImportService:
    def __init__(self, db, product_repo, score_repo, import_repo, scoring_service: ScoringService):
        self.db = db
        self.products = product_repo
        self.scores = score_repo
        self.imports = import_repo
        self.scoring = scoring_service

    def process(self, filename: str, content: bytes, *, dry_run: bool) -> ImportResult:
        safe_name = Path(filename or "upload").name
        if len(content) > MAX_FILE_BYTES:
            raise ValidationError("文件超过 8MB 限制，请拆分后上传")
        if not content:
            raise ValidationError("上传的文件内容为空")
        headers, rows = read_table(safe_name, content)
        if not rows:
            raise ValidationError("文件中没有可导入的数据行")

        # 表头映射
        field_to_col: dict[str, int] = {}
        for idx, header in enumerate(headers):
            spec = HEADER_TO_FIELD.get(_norm_header(header))
            if spec is not None and spec.field not in field_to_col:
                field_to_col[spec.field] = idx
        missing_headers = [
            spec.header for spec in IMPORT_FIELDS if spec.required and spec.field not in field_to_col
        ]
        if missing_headers:
            raise ValidationError("缺少必填列：" + "、".join(missing_headers))

        errors: list[dict[str, Any]] = []
        valid: list[dict[str, Any]] = []
        invalid_rows: set[int] = set()
        first_seen: dict[str, int] = {}

        for row_num, cells in rows:
            row_errors: list[tuple[ImportField, str]] = []
            data: dict[str, Any] = {}
            sku_ok = True
            for spec in IMPORT_FIELDS:
                col = field_to_col.get(spec.field)
                raw = cells[col] if col is not None and col < len(cells) else None
                try:
                    data[spec.field] = _parse_value(spec, raw)
                except FieldError as exc:
                    row_errors.append((spec, str(exc)))
                    if spec.field == "sku":
                        sku_ok = False

            sku_text = _cell_text(cells[field_to_col["sku"]]) if "sku" in field_to_col and field_to_col["sku"] < len(cells) else ""
            sku = data.get("sku") if sku_ok else ""
            if sku_ok and sku:
                if sku in first_seen:
                    row_errors.append((FIELD_BY_NAME["sku"], f"文件内 SKU 重复（首次出现在第 {first_seen[sku]} 行）"))
                else:
                    first_seen[sku] = row_num
                    if self.products.get_by_sku(sku):
                        row_errors.append((FIELD_BY_NAME["sku"], f"SKU 已存在于产品库：{sku}"))

            payload: ProductCreate | None = None
            if not row_errors:
                try:
                    payload = ProductCreate(**data)
                except PydanticValidationError as exc:
                    for err in exc.errors():
                        loc = err.get("loc", ())
                        field_name = str(loc[0]) if loc else ""
                        spec = FIELD_BY_NAME.get(field_name)
                        message = err.get("msg", "字段校验失败")
                        # 去掉 Pydantic 的英文前缀，保留可读信息
                        message = message.replace("Value error, ", "")
                        row_errors.append((spec or ImportField(field_name, field_name, "text", False), message))

            if row_errors:
                invalid_rows.add(row_num)
                for spec, message in row_errors:
                    errors.append(
                        {
                            "row": row_num,
                            "sku": sku or sku_text,
                            "field": spec.header.rstrip("*"),
                            "message": message,
                        }
                    )
                continue

            valid.append({"row": row_num, "payload": payload, "data": payload.model_dump()})

        error_rows = len(invalid_rows)
        total_rows = len(rows)
        valid_rows = len(valid)
        errors.sort(key=lambda e: (e["row"], e["field"]))

        if dry_run:
            return ImportResult(
                batch_id=None,
                filename=safe_name,
                file_type=Path(safe_name).suffix.lower().lstrip("."),
                dry_run=True,
                total_rows=total_rows,
                valid_rows=valid_rows,
                imported_rows=0,
                error_rows=error_rows,
                errors=errors,
                preview=[self._build_preview(item) for item in valid[:20]],
                status="preview",
            )

        imported_rows = 0
        batch_id: int | None = None
        if valid:
            with connection(self.db) as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    for item in valid:
                        data = item["data"]
                        # 在事务内再次确认 SKU 未被并发写入
                        exists = conn.execute("SELECT 1 FROM products WHERE sku = ?", (data["sku"],)).fetchone()
                        if exists:
                            raise ValidationError(f"导入过程中发现 SKU 已存在：{data['sku']}，请刷新后重试")
                        result = self.scoring.score(data)
                        product_id = self.products.insert(conn, data)
                        self.scores.insert(conn, self.scoring.build_snapshot(product_id, result))
                        imported_rows += 1
                    status = "completed" if error_rows == 0 else "partial"
                    batch_id = self.imports.insert(
                        conn,
                        {
                            "filename": safe_name,
                            "file_type": Path(safe_name).suffix.lower().lstrip("."),
                            "total_rows": total_rows,
                            "valid_rows": valid_rows,
                            "imported_rows": imported_rows,
                            "error_rows": error_rows,
                            "status": status,
                            "errors_json": _serialize_errors(errors),
                            "created_at": now_iso(),
                        },
                    )
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
        else:
            with connection(self.db) as conn:
                conn.execute("BEGIN IMMEDIATE")
                batch_id = self.imports.insert(
                    conn,
                    {
                        "filename": safe_name,
                        "file_type": Path(safe_name).suffix.lower().lstrip("."),
                        "total_rows": total_rows,
                        "valid_rows": 0,
                        "imported_rows": 0,
                        "error_rows": error_rows,
                        "status": "failed",
                        "errors_json": _serialize_errors(errors),
                        "created_at": now_iso(),
                    },
                )
                conn.commit()

        return ImportResult(
            batch_id=batch_id,
            filename=safe_name,
            file_type=Path(safe_name).suffix.lower().lstrip("."),
            dry_run=False,
            total_rows=total_rows,
            valid_rows=valid_rows,
            imported_rows=imported_rows,
            error_rows=error_rows,
            errors=errors,
            preview=[],
            status="completed" if error_rows == 0 and imported_rows > 0 else ("partial" if imported_rows > 0 else "failed"),
        )

    def _build_preview(self, item: dict[str, Any]) -> ImportPreviewRow:
        payload: ProductCreate = item["payload"]
        result = self.scoring.score(item["data"])
        profit = result.profit
        return ImportPreviewRow(
            row=item["row"],
            sku=payload.sku,
            name=payload.name,
            category=payload.category,
            marketplace=payload.marketplace,
            marketplace_label=MARKETPLACES.get(payload.marketplace, payload.marketplace),
            estimated_sell_price=f"{profit.sell_price:.2f}",
            net_profit=f"{profit.gross_profit:.2f}",
            net_margin=f"{profit.net_margin:.4f}",
            breakeven_acos=f"{profit.breakeven_acos:.4f}",
            total_score=f"{result.total_score:.2f}",
            decision=result.decision,
            decision_label=result.decision_label,
            hard_gate_passed=result.hard_gate_passed,
        )

    def list_batches(self, limit: int = 20) -> list[dict[str, Any]]:
        return self.imports.list(limit=limit)
