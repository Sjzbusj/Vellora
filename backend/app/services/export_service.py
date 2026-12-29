"""导出服务：导入模板、Excel 评分表、单产品评分卡。"""
from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from ..constants import DECISION_LABELS, MARKETPLACES
from ..errors import ValidationError
from ..repositories.product_repository import ProductRepository
from ..utils import now_iso
from .import_service import IMPORT_FIELDS, SAMPLE_ROWS_BY_FIELD
from .rules_service import RulesService

NAVY = "1F3A5F"
TEAL = "0F766E"
SLATE = "475569"
LIGHT_BG = "F1F5F9"
WHITE = "FFFFFF"
THIN = Side(style="thin", color="CBD5E1")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEADER_FILL = PatternFill("solid", fgColor=NAVY)
SECTION_FILL = PatternFill("solid", fgColor="E2E8F0")
TITLE_FONT = Font(name="Microsoft YaHei", size=15, bold=True, color=WHITE)
SECTION_FONT = Font(name="Microsoft YaHei", size=11, bold=True, color=NAVY)
HEADER_FONT = Font(name="Microsoft YaHei", size=10, bold=True, color=WHITE)
BODY_FONT = Font(name="Microsoft YaHei", size=10, color="0F172A")
MUTED_FONT = Font(name="Microsoft YaHei", size=9, color=SLATE)
TITLE_FILL = PatternFill("solid", fgColor=NAVY)

DECISION_FILLS = {
    "key_development": PatternFill("solid", fgColor="DCFCE7"),
    "small_batch_test": PatternFill("solid", fgColor="DBEAFE"),
    "watch": PatternFill("solid", fgColor="FEF3C7"),
    "reject": PatternFill("solid", fgColor="FEE2E2"),
}
DECISION_FONTS = {
    "key_development": Font(name="Microsoft YaHei", size=10, bold=True, color="166534"),
    "small_batch_test": Font(name="Microsoft YaHei", size=10, bold=True, color="1D4ED8"),
    "watch": Font(name="Microsoft YaHei", size=10, bold=True, color="92400E"),
    "reject": Font(name="Microsoft YaHei", size=10, bold=True, color="B91C1C"),
}


def _f(value: Any, default: float | None = None) -> float | None:
    if value is None or value == "":
        return default
    try:
        return float(Decimal(str(value)))
    except Exception:
        return default


def _style_header_row(ws, row: int, ncols: int, height: int = 30) -> None:
    for col in range(1, ncols + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER
    ws.row_dimensions[row].height = height


def _style_data_cell(cell, *, wrap: bool = False, align: str = "left", fmt: str | None = None) -> None:
    cell.font = BODY_FONT
    cell.border = BORDER
    cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=wrap)
    if fmt:
        cell.number_format = fmt


def _style_section(ws, row: int, ncols: int, title: str) -> None:
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=ncols)
    cell = ws.cell(row=row, column=1, value=title)
    cell.font = SECTION_FONT
    cell.fill = SECTION_FILL
    cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[row].height = 24
    for col in range(1, ncols + 1):
        ws.cell(row=row, column=col).border = BORDER
        ws.cell(row=row, column=col).fill = SECTION_FILL


class ExportService:
    def __init__(self, products: ProductRepository, rules: RulesService):
        self.products = products
        self.rules = rules

    # ------------------------------------------------------------------ 导入模板
    def build_import_template(self) -> bytes:
        wb = Workbook()
        ws = wb.active
        ws.title = "导入数据"
        headers = [spec.header for spec in IMPORT_FIELDS]
        ws.append(headers)
        _style_header_row(ws, 1, len(headers), height=34)

        for sample in SAMPLE_ROWS_BY_FIELD:
            ws.append([sample.get(spec.field) for spec in IMPORT_FIELDS])

        last_row = 1 + len(SAMPLE_ROWS_BY_FIELD)
        for row in range(2, last_row + 1):
            for col_idx, spec in enumerate(IMPORT_FIELDS, start=1):
                cell = ws.cell(row=row, column=col_idx)
                fmt = None
                align = "left"
                if spec.kind == "money":
                    fmt = "#,##0.00"
                    align = "right"
                elif spec.kind == "percent":
                    fmt = "0.00"
                    align = "right"
                elif spec.kind in {"rating", "bool", "int", "country"}:
                    align = "center"
                _style_data_cell(cell, align=align, fmt=fmt)

        widths = {
            "name": 42,
            "category": 20,
            "product_url": 30,
            "supplier_name": 18,
            "notes": 40,
            "sku": 18,
            "marketplace": 16,
        }
        for idx, spec in enumerate(IMPORT_FIELDS, start=1):
            ws.column_dimensions[get_column_letter(idx)].width = widths.get(spec.field, max(15, min(21, len(spec.header) * 2 + 3)))
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{last_row}"

        # 下拉选项 + 提示，覆盖 500 行，方便直接填写
        validation_last_row = 500
        field_col = {spec.field: idx for idx, spec in enumerate(IMPORT_FIELDS, start=1)}

        def add_validation(field: str, formula: str, title: str, prompt: str) -> None:
            col = field_col[field]
            dv = DataValidation(type="list", formula1=formula, allow_blank=False, showDropDown=False)
            dv.errorTitle = "输入无效"
            dv.error = prompt
            dv.promptTitle = title
            dv.prompt = prompt
            dv.showErrorMessage = True
            dv.showInputMessage = True
            ws.add_data_validation(dv)
            letter = get_column_letter(col)
            dv.add(f"{letter}2:{letter}{validation_last_row}")

        add_validation("marketplace", '"Amazon,TikTok Shop,eBay,独立站,其他"', "平台", "请选择：Amazon、TikTok Shop、eBay、独立站、其他")
        for field in ("demand_verified", "platform_matched"):
            add_validation(field, '"是,否"', "是否", "请选择：是 或 否")
        for field in (
            "demand_rating",
            "competition_rating",
            "supply_chain_rating",
            "logistics_rating",
            "compliance_rating",
            "after_sales_rating",
            "growth_rating",
        ):
            add_validation(field, '"1,2,3,4,5"', "评分", "请选择 1–5 的整数：1=最低，5=最高")

        # 填写说明
        guide = wb.create_sheet("填写说明")
        guide.merge_cells("A1:C1")
        title = guide["A1"]
        title.value = "Vellora · Excel/CSV 导入说明"
        title.font = TITLE_FONT
        title.fill = TITLE_FILL
        title.alignment = Alignment(horizontal="left", vertical="center")
        guide.row_dimensions[1].height = 30

        notes = [
            "1. 请在“导入数据”工作表填写数据，不要修改表头名称；“填写说明”工作表不会被导入。",
            "2. 带 * 的列为必填列；其余列可留空并使用默认值。单次最多导入 1000 行，文件不超过 8MB。",
            "3. 比率类列（平台佣金率、退货率、税费率、汇损率）按“百分比数值”填写：15 表示 15%，0.6 表示 0.6%。",
            "4. 评分列只能填写 1–5 的整数；是/否列只能填写“是”或“否”。",
            "5. SKU 不区分大小写且必须唯一；与产品库已有 SKU 重复、或文件内重复都会被标记为错误行。",
            "6. 导入会先做校验预览，确认后仅导入有效行；错误行会给出 Excel 行号、字段和原因，不会写入产品库。",
            "7. 当前文件第 2–7 行是 6 条示例数据，可直接用于体验导入，也可删除后填写自己的产品。",
            "8. 硬性门槛：需求已验证且需求评分≥3、竞争≥3、净利率≥最低要求、供应链≥3、物流≥3、合规≥3、售后≥3、平台匹配；任一未通过直接淘汰。",
        ]
        row = 3
        for note in notes:
            guide.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
            cell = guide.cell(row=row, column=1, value=note)
            cell.font = BODY_FONT
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            guide.row_dimensions[row].height = 30
            row += 1

        row += 1
        guide.cell(row=row, column=1, value="列名")
        guide.cell(row=row, column=2, value="是否必填")
        guide.cell(row=row, column=3, value="填写说明")
        for col in range(1, 4):
            cell = guide.cell(row=row, column=col)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = BORDER
        guide.row_dimensions[row].height = 24
        for spec in IMPORT_FIELDS:
            row += 1
            values = [spec.header.rstrip("*"), "必填" if spec.required else "选填", spec.help]
            for col, value in enumerate(values, start=1):
                cell = guide.cell(row=row, column=col, value=value)
                _style_data_cell(cell, wrap=True, align="center" if col == 2 else "left")
            guide.row_dimensions[row].height = 28
        guide.column_dimensions["A"].width = 28
        guide.column_dimensions["B"].width = 12
        guide.column_dimensions["C"].width = 90

        wb.properties.title = "Vellora 跨境选品工作台 · 导入模板"
        wb.properties.creator = "Product Selector MVP"
        buffer = io.BytesIO()
        wb.save(buffer)
        return buffer.getvalue()

    # ------------------------------------------------------------------ 汇总评分表
    def export_scores_summary(self) -> bytes:
        rules = self.rules.load()
        items, _total = self.products.list(limit=10000, offset=0)
        wb = Workbook()
        ws = wb.active
        ws.title = "选品评分表"

        headers = [
            "序号", "SKU", "产品名称", "品类", "平台", "国家/市场", "供应商",
            "采购价(USD)", "预计售价(USD)",
            "需求得分", "竞争得分", "利润得分", "供应链得分", "物流得分", "合规得分", "售后得分", "增长得分",
            "综合得分", "硬性门槛", "决策", "单件毛利(USD)", "净利率", "保本ACOS",
            "需求已验证", "平台匹配", "更新时间",
        ]
        ws.append(headers)
        _style_header_row(ws, 1, len(headers), height=36)

        for idx, item in enumerate(items, start=1):
            gate = item.get("hard_gate_passed")
            row = [
                idx,
                item["sku"],
                item["name"],
                item["category"],
                item.get("marketplace_label", item["marketplace"]),
                item["country"],
                item.get("supplier_name", ""),
                _f(item["purchase_price"]),
                _f(item["estimated_sell_price"]),
                _f(item.get("demand_score")),
                _f(item.get("competition_score")),
                _f(item.get("profit_score")),
                _f(item.get("supply_chain_score")),
                _f(item.get("logistics_score")),
                _f(item.get("compliance_score")),
                _f(item.get("after_sales_score")),
                _f(item.get("growth_score")),
                _f(item.get("total_score")),
                ("通过" if gate else "未通过") if gate is not None else "",
                item.get("decision_label") or "",
                _f(item.get("net_profit")),
                _f(item.get("net_margin")),
                _f(item.get("breakeven_acos")),
                "是" if item["demand_verified"] in (1, True) else "否",
                "是" if item["platform_matched"] in (1, True) else "否",
                item["updated_at"],
            ]
            ws.append(row)
            r = ws.max_row
            decision = item.get("decision")
            for col_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=r, column=col_idx)
                align = "left"
                fmt = None
                if col_idx in (1, 6, 19, 20, 24, 25, 26):
                    align = "center"
                elif col_idx in (8, 9, 21):
                    align = "right"
                    fmt = "#,##0.00"
                elif col_idx in (22, 23):
                    align = "right"
                    fmt = "0.00%"
                elif 10 <= col_idx <= 18:
                    align = "right"
                    fmt = "0.00"
                _style_data_cell(cell, wrap=col_idx == 3, align=align, fmt=fmt)
                if col_idx == 20 and decision in DECISION_FILLS:
                    cell.fill = DECISION_FILLS[decision]
                    cell.font = DECISION_FONTS[decision]
            ws.row_dimensions[r].height = 22

        widths = [6, 17, 40, 18, 13, 10, 16, 12, 12, 9, 9, 9, 10, 9, 9, 9, 9, 10, 10, 12, 13, 10, 11, 10, 9, 20]
        for idx, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(idx)].width = width
        ws.freeze_panes = "C2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, ws.max_row)}"

        # 规则与说明 sheet
        info = wb.create_sheet("规则与说明")
        info.column_dimensions["A"].width = 26
        info.column_dimensions["B"].width = 20
        info.column_dimensions["C"].width = 78
        info.merge_cells("A1:C1")
        info["A1"] = "选品评分表 · 规则与口径"
        info["A1"].font = TITLE_FONT
        info["A1"].fill = TITLE_FILL
        info["A1"].alignment = Alignment(vertical="center")
        info.row_dimensions[1].height = 30
        info["A2"] = f"导出时间：{now_iso()} ｜ 产品数量：{len(items)} ｜ 规则版本：{rules.get('version', '')}"
        info["A2"].font = MUTED_FONT
        info.merge_cells("A2:C2")

        row = 4
        _style_section(info, row, 3, "一、八维评分权重")
        row += 1
        for col, val in enumerate(["维度", "权重", "说明"], start=1):
            cell = info.cell(row=row, column=col, value=val)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center")
            cell.border = BORDER
        labels = {
            "demand": "需求强度", "competition": "竞争机会", "profit": "利润质量", "supply_chain": "供应链",
            "logistics": "物流仓储", "compliance": "合规安全", "after_sales": "售后风险", "growth": "增长潜力",
        }
        for key, weight in rules["weights"].items():
            row += 1
            info.cell(row=row, column=1, value=labels[key])
            wcell = info.cell(row=row, column=2, value=_f(weight))
            wcell.number_format = "0%"
            note = "需求/竞争/供应链/物流/合规/售后/增长：评分 × 20；利润：净利率 ÷ 目标净利率 × 100（0–100 截断）。"
            info.cell(row=row, column=3, value=note)
            for col in range(1, 4):
                _style_data_cell(info.cell(row=row, column=col), wrap=True, align="center" if col == 2 else "left")

        row += 2
        _style_section(info, row, 3, "二、决策阈值（硬性门槛优先于一票否决）")
        row += 1
        thresholds = rules["decision_thresholds"]
        rows_info = [
            ("重点开发", f"总分 ≥ {thresholds['key_development']}，且全部硬性门槛通过"),
            ("小批量测试", f"{thresholds['small_batch_test']} ≤ 总分 < {thresholds['key_development']}，且全部门槛通过"),
            ("观察", f"{thresholds['watch']} ≤ 总分 < {thresholds['small_batch_test']}，且全部门槛通过"),
            ("淘汰", f"任一硬性门槛未通过，或总分 < {thresholds['watch']}"),
        ]
        for name, rule in rows_info:
            info.cell(row=row, column=1, value=name)
            info.merge_cells(start_row=row, start_column=2, end_row=row, end_column=3)
            info.cell(row=row, column=2, value=rule)
            for col in range(1, 4):
                _style_data_cell(info.cell(row=row, column=col))
            row += 1

        row += 1
        _style_section(info, row, 3, "三、硬性门槛（任一未通过即淘汰）")
        row += 1
        for gate in rules["hard_gates"]:
            info.cell(row=row, column=1, value=gate["name"])
            info.merge_cells(start_row=row, start_column=2, end_row=row, end_column=3)
            info.cell(row=row, column=2, value=gate["description"])
            for col in range(1, 4):
                _style_data_cell(info.cell(row=row, column=col), wrap=True)
            row += 1

        row += 1
        _style_section(info, row, 3, "四、利润测算口径")
        row += 1
        profit = rules["profit"]
        formulas = [
            ("最低净利率", f"{_f(profit['minimum_net_margin']) * 100:.2f}%"),
            ("目标净利率", f"{_f(profit['target_net_margin']) * 100:.2f}%"),
            ("单件毛利", "预计售价 − 采购成本 − 头程 − 尾程 − 平台佣金 − 广告费 − 仓储 − 退货摊销 − 质保售后 − 税费 − 汇损"),
            ("退货摊销", "退货率 ×（采购成本 + 头程 + 尾程 + 退货处理费）"),
            ("净利率", "单件毛利 ÷ 预计售价"),
            ("保本 ACOS", "（预计售价 − 非广告成本 − 预计售价 × 目标净利率）÷ 预计售价"),
        ]
        for name, rule in formulas:
            info.cell(row=row, column=1, value=name)
            info.merge_cells(start_row=row, start_column=2, end_row=row, end_column=3)
            info.cell(row=row, column=2, value=rule)
            for col in range(1, 4):
                _style_data_cell(info.cell(row=row, column=col), wrap=True)
            row += 1

        wb.properties.title = "选品评分表"
        wb.properties.creator = "Product Selector MVP"
        buffer = io.BytesIO()
        wb.save(buffer)
        return buffer.getvalue()

    # ------------------------------------------------------------------ 单产品评分卡
    def export_product_scorecard(self, detail: dict[str, Any]) -> bytes:
        score = detail.get("latest_score")
        if not score:
            raise ValidationError("该产品尚无评分记录，请先重新计算评分")
        rules = self.rules.load()
        product = detail
        profit = score["profit"]
        wb = Workbook()
        ws = wb.active
        ws.title = "选品评分卡"
        ws.sheet_view.showGridLines = False
        widths = [22, 16, 14, 12, 14, 62]
        for idx, width in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(idx)].width = width

        ws.merge_cells("A1:F1")
        title = ws["A1"]
        title.value = f"{product['name']} · 选品评分卡"
        title.font = TITLE_FONT
        title.fill = TITLE_FILL
        title.alignment = Alignment(vertical="center")
        ws.row_dimensions[1].height = 32
        market_label = MARKETPLACES.get(product["marketplace"], product["marketplace"])
        ws.merge_cells("A2:F2")
        ws["A2"] = (
            f"SKU：{product['sku']} ｜ 品类：{product['category']} ｜ 平台：{market_label} ｜ "
            f"市场：{product['country']} ｜ 生成时间：{now_iso()}"
        )
        ws["A2"].font = MUTED_FONT
        ws.row_dimensions[2].height = 20

        row = 4
        _style_section(ws, row, 6, "一、最终结论")
        row += 1
        ws.cell(row=row, column=1, value="决策结论").font = MUTED_FONT
        decision_cell = ws.cell(row=row, column=2, value=score["decision_label"])
        decision_cell.font = DECISION_FONTS.get(score["decision"], SECTION_FONT)
        decision_cell.fill = DECISION_FILLS.get(score["decision"], SECTION_FILL)
        decision_cell.alignment = Alignment(horizontal="center", vertical="center")
        decision_cell.border = BORDER
        ws.cell(row=row, column=3, value="综合得分").font = MUTED_FONT
        s_cell = ws.cell(row=row, column=4, value=_f(score["total_score"]))
        s_cell.number_format = "0.00"
        s_cell.font = Font(name="Microsoft YaHei", size=12, bold=True, color=NAVY)
        s_cell.alignment = Alignment(horizontal="center")
        ws.cell(row=row, column=5, value="硬性门槛").font = MUTED_FONT
        gate_cell = ws.cell(row=row, column=6, value="全部通过" if score["hard_gate_passed"] else "未通过（一票否决）")
        gate_cell.font = DECISION_FONTS["key_development"] if score["hard_gate_passed"] else DECISION_FONTS["reject"]
        ws.row_dimensions[row].height = 24

        row += 1
        ws.cell(row=row, column=1, value="判定说明").font = MUTED_FONT
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=6)
        reason_cell = ws.cell(row=row, column=2, value="；".join(score.get("reasons", [])))
        reason_cell.font = BODY_FONT
        reason_cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.row_dimensions[row].height = 34

        row += 1
        kpis = [
            ("预计售价", _f(profit["sell_price"]), "#,##0.00"),
            ("单件毛利", _f(profit["gross_profit"]), "#,##0.00"),
            ("净利率", _f(profit["net_margin"]), "0.00%"),
            ("保本 ACOS", _f(profit["breakeven_acos"]), "0.00%"),
        ]
        ws.cell(row=row, column=1, value="核心指标").font = MUTED_FONT
        for offset, (label, value, fmt) in enumerate(kpis):
            col = 2 + offset
            cell = ws.cell(row=row, column=col, value=value)
            cell.number_format = fmt
            cell.font = Font(name="Microsoft YaHei", size=10, bold=True, color=NAVY)
            cell.fill = PatternFill("solid", fgColor=LIGHT_BG)
            cell.border = BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center")
            ws.cell(row=row + 1, column=col, value=label).font = MUTED_FONT
            ws.cell(row=row + 1, column=col).alignment = Alignment(horizontal="center")
        ws.row_dimensions[row].height = 22

        row += 3
        _style_section(ws, row, 6, "二、八维加权评分")
        row += 1
        for col, val in enumerate(["维度", "专家评分", "维度得分", "权重", "加权得分", "计算说明"], start=1):
            c = ws.cell(row=row, column=col, value=val)
            c.fill = HEADER_FILL
            c.font = HEADER_FONT
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border = BORDER
        ws.row_dimensions[row].height = 24
        for dim in score.get("calculation", {}).get("dimensions", []):
            row += 1
            ws.cell(row=row, column=1, value=dim["name"])
            ws.cell(row=row, column=2, value=dim.get("rating") if dim.get("rating") is not None else "自动")
            ws.cell(row=row, column=3, value=_f(dim["raw_score"])).number_format = "0.00"
            ws.cell(row=row, column=4, value=_f(dim["weight"])).number_format = "0%"
            ws.cell(row=row, column=5, value=_f(dim["weighted_score"])).number_format = "0.00"
            ws.cell(row=row, column=6, value=dim.get("explanation", ""))
            for col in range(1, 7):
                cell = ws.cell(row=row, column=col)
                _style_data_cell(cell, wrap=col == 6, align="center" if col in (2, 4) else ("left" if col in (1, 6) else "right"), fmt=cell.number_format if col in (3, 4, 5) else None)
            ws.row_dimensions[row].height = 30
        row += 1
        ws.cell(row=row, column=1, value="合计").font = HEADER_FONT
        ws.cell(row=row, column=1).fill = HEADER_FILL
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=4)
        ws.cell(row=row, column=2, value="权重合计 100%").font = HEADER_FONT
        ws.cell(row=row, column=2).fill = HEADER_FILL
        ws.cell(row=row, column=2).alignment = Alignment(horizontal="right")
        total_cell = ws.cell(row=row, column=5, value=_f(score["total_score"]))
        total_cell.number_format = "0.00"
        total_cell.font = HEADER_FONT
        total_cell.fill = HEADER_FILL
        total_cell.alignment = Alignment(horizontal="right")
        ws.cell(row=row, column=6, value="").fill = HEADER_FILL
        for col in range(1, 7):
            ws.cell(row=row, column=col).border = BORDER
            ws.cell(row=row, column=col).fill = HEADER_FILL
        ws.row_dimensions[row].height = 22

        row += 2
        _style_section(ws, row, 6, "三、硬性门槛检查")
        row += 1
        for col, val in enumerate(["硬性门槛", "结果", "判定依据"], start=1):
            c = ws.cell(row=row, column=col, value=val)
            c.fill = HEADER_FILL
            c.font = HEADER_FONT
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border = BORDER
        ws.merge_cells(start_row=row, start_column=3, end_row=row, end_column=6)
        for col in range(3, 7):
            ws.cell(row=row, column=col).border = BORDER
            ws.cell(row=row, column=col).fill = HEADER_FILL
        for gate in score.get("hard_gates", []):
            row += 1
            ws.cell(row=row, column=1, value=gate["name"])
            status = ws.cell(row=row, column=2, value="通过" if gate["passed"] else "未通过")
            status.font = DECISION_FONTS["key_development"] if gate["passed"] else DECISION_FONTS["reject"]
            ws.cell(row=row, column=3, value=gate["reason"])
            ws.merge_cells(start_row=row, start_column=3, end_row=row, end_column=6)
            for col in range(1, 7):
                cell = ws.cell(row=row, column=col)
                _style_data_cell(cell, wrap=col >= 3, align="center" if col == 2 else "left")
                if col == 2:
                    cell.font = DECISION_FONTS["key_development"] if gate["passed"] else DECISION_FONTS["reject"]
            ws.row_dimensions[row].height = 24

        row += 2
        _style_section(ws, row, 6, "四、评分历史（最近 8 次）")
        row += 1
        for col, val in enumerate(["快照 ID", "时间", "综合得分", "决策", "净利率", "保本 ACOS"], start=1):
            c = ws.cell(row=row, column=col, value=val)
            c.fill = HEADER_FILL
            c.font = HEADER_FONT
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border = BORDER
        for snap in (detail.get("score_history") or [])[:8]:
            row += 1
            values = [
                snap["id"], snap["created_at"], _f(snap["total_score"]), snap["decision_label"],
                _f(snap["net_margin"]), _f(snap["breakeven_acos"]),
            ]
            for col, val in enumerate(values, start=1):
                cell = ws.cell(row=row, column=col, value=val)
                fmt = "0.00" if col == 3 else ("0.00%" if col in (5, 6) else None)
                _style_data_cell(cell, align="center" if col != 1 else "left", fmt=fmt)

        # 利润明细 sheet
        ps = wb.create_sheet("利润测算")
        ps.sheet_view.showGridLines = False
        for idx, width in enumerate([30, 18, 70], start=1):
            ps.column_dimensions[get_column_letter(idx)].width = width
        ps.merge_cells("A1:C1")
        ps["A1"] = f"{product['name']} · 利润测算明细"
        ps["A1"].font = TITLE_FONT
        ps["A1"].fill = TITLE_FILL
        ps["A1"].alignment = Alignment(vertical="center")
        ps.row_dimensions[1].height = 30
        for col, val in enumerate(["项目", "金额 / 比例", "口径说明"], start=1):
            c = ps.cell(row=3, column=col, value=val)
            c.fill = HEADER_FILL
            c.font = HEADER_FONT
            c.alignment = Alignment(horizontal="center", vertical="center")
            c.border = BORDER
        currency = profit.get("currency", "USD")
        detail_rows: list[tuple[str, Any, str, str]] = [
            ("预计售价", profit["sell_price"], "money", "录入的预计成交价"),
            ("采购成本", profit["purchase_price"], "money", "单件采购价"),
            ("头程运费", profit["first_leg_shipping_cost"], "money", "头程单件分摊"),
            ("尾程运费", profit["last_leg_shipping_cost"], "money", "尾程/履约单件费用"),
            ("平台佣金", profit["platform_fee"], "money", f"预计售价 × {_f(profit['platform_fee_rate']) * 100:.2f}%"),
            ("广告费", profit["advertising_cost"], "money", f"当前广告费率 {_f(profit['advertising_rate']) * 100:.2f}%"),
            ("仓储费", profit["storage_cost"], "money", "单件仓储与操作费"),
            ("退货摊销", profit["return_amortization"], "money", f"退货率 {_f(profit['return_rate']) * 100:.2f}% ×（采购 + 头程 + 尾程 + 退货处理费 {_f(profit['return_handling_cost']):.2f}）"),
            ("质保/售后费", profit["warranty_cost"], "money", "单件质保/售后预提"),
            ("税费", profit["tax"], "money", f"预计售价 × {_f(profit['tax_rate']) * 100:.2f}%"),
            ("汇损", profit["exchange_loss"], "money", f"预计售价 × {_f(profit['exchange_loss_rate']) * 100:.2f}%"),
            ("非广告成本合计", profit["total_cost_before_ads"], "money", "以上成本项合计（不含广告费）"),
            ("总成本（含广告）", profit["total_cost_with_ads"], "money", "非广告成本 + 广告费"),
            ("单件毛利", profit["gross_profit"], "money", "预计售价 − 总成本（含广告）"),
            ("净利率", profit["net_margin"], "percent", "单件毛利 ÷ 预计售价；硬性门槛最低要求 " + f"{_f(profit['minimum_net_margin']) * 100:.2f}%"),
            ("目标净利率", profit["target_net_margin"], "percent", "规则配置值"),
            ("目标利润", profit["target_profit"], "money", "预计售价 × 目标净利率"),
            ("可承受广告成本", profit["affordable_ad_cost"], "money", "预计售价 − 非广告成本 − 目标利润"),
            ("保本 ACOS", profit["breakeven_acos"], "percent", "可承受广告成本 ÷ 预计售价（已扣目标利润）"),
        ]
        row = 3
        for label, value, kind, note in detail_rows:
            row += 1
            ps.cell(row=row, column=1, value=label)
            cell = ps.cell(row=row, column=2, value=_f(value))
            cell.number_format = "0.00%" if kind == "percent" else "#,##0.00"
            ps.cell(row=row, column=3, value=note)
            bold = label in {"单件毛利", "净利率", "保本 ACOS"}
            for col in range(1, 4):
                c = ps.cell(row=row, column=col)
                _style_data_cell(c, wrap=col == 3, align="right" if col == 2 else "left", fmt=c.number_format if col == 2 else None)
                if bold:
                    c.font = Font(name="Microsoft YaHei", size=10, bold=True, color=NAVY)
                    c.fill = PatternFill("solid", fgColor=LIGHT_BG)
            ps.row_dimensions[row].height = 22
        ps.cell(row=row + 2, column=1, value=f"币种：{currency}；所有金额由 Decimal 计算并四舍五入到分。").font = MUTED_FONT

        wb.properties.title = f"{product['sku']} 选品评分卡"
        wb.properties.creator = "Product Selector MVP"
        buffer = io.BytesIO()
        wb.save(buffer)
        return buffer.getvalue()
