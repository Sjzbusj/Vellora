"""Excel / CSV 导入校验、批次落库与 Excel 导出测试。"""
from __future__ import annotations

import io
import json
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from backend.app.errors import ValidationError
from backend.app.services.import_service import HEADER_TO_FIELD, IMPORT_FIELDS, SAMPLE_PRODUCT_ROWS, _norm_header
from backend.tests.helpers import build_csv, build_xlsx, rows_as_values, sample_rows


def sheet_names(content: bytes) -> list[str]:
    workbook = load_workbook(io.BytesIO(content), read_only=True)
    try:
        return list(workbook.sheetnames)
    finally:
        workbook.close()


def test_template_workbook_structure_and_headers(container):
    content = container.export_service.build_import_template()
    workbook = load_workbook(io.BytesIO(content))
    try:
        assert workbook.sheetnames[0] == "导入数据"
        assert "填写说明" in workbook.sheetnames
        sheet = workbook["导入数据"]
        headers = [cell.value for cell in sheet[1]]
        assert headers == [spec.header for spec in IMPORT_FIELDS]
        assert len(headers) == 34
        # 模板内置 6 行示例数据
        values = list(sheet.iter_rows(min_row=2, values_only=True))
        assert len([row for row in values if row and row[0]]) == len(SAMPLE_PRODUCT_ROWS)
    finally:
        workbook.close()

    # 表头映射全部覆盖（含去星号/空白归一化）
    for spec in IMPORT_FIELDS:
        assert HEADER_TO_FIELD[_norm_header(spec.header)] is spec


def test_template_preview_reports_six_valid_rows(container):
    content = container.export_service.build_import_template()
    result = container.import_service.process("模板.xlsx", content, dry_run=True)

    assert result.dry_run is True
    assert result.status == "preview"
    assert result.total_rows == 6
    assert result.valid_rows == 6
    assert result.error_rows == 0
    assert result.errors == []
    assert result.batch_id is None
    assert len(result.preview) == 6

    first = result.preview[0]
    assert first.sku == SAMPLE_PRODUCT_ROWS[0]["sku"].upper()
    assert first.marketplace == "amazon"
    assert first.marketplace_label == "Amazon"
    assert first.decision_label in {"重点开发", "小批量测试", "观察", "淘汰"}
    assert Decimal(first.total_score) >= 0

    # 预览不写库
    items, total = container.product_repo.list()
    assert total == 0 and items == []


def test_row_level_validation_reports_row_field_and_reason(container):
    good = sample_rows(1)[0]
    rows = [good]
    # 第 3 行（Excel 行号）：必填列为空 + 评分越界
    bad1 = list(good)
    bad1[0] = "T-BAD-001"
    bad1[1] = ""            # 产品名称必填
    bad1[PURCHASE_COL] = "abc"   # 采购价非数字
    rows.append(bad1)
    # 第 4 行：比率填了 15（应为 15 表示 15%？→ 百分比列允许 15；改用负数/越界测试）
    bad2 = list(good)
    bad2[0] = "T-BAD-002"
    bad2[RETURN_RATE_COL] = "150"     # 退货率 150% > 100%
    bad2[DEMAND_VERIFIED_COL] = "也许"  # 是/否 无法识别
    rows.append(bad2)
    # 第 5 行：平台不存在 + 评分非整数
    bad3 = list(good)
    bad3[0] = "T-BAD-003"
    bad3[MARKETPLACE_COL] = "拼多多海外版"
    bad3[COMPLIANCE_COL] = "4.5"
    rows.append(bad3)
    # 第 6 行：与第 2 行 SKU 重复（大小写不敏感）
    bad4 = list(good)
    bad4[0] = str(good[0]).lower()
    rows.append(bad4)

    content = build_xlsx(rows, title="错误行")
    result = container.import_service.process("errors.xlsx", content, dry_run=True)

    assert result.total_rows == 5
    assert result.valid_rows == 1
    assert result.error_rows == 4
    assert result.imported_rows == 0

    errors = result.errors
    by_row: dict[int, list] = {}
    for err in errors:
        by_row.setdefault(err.row, []).append(err)

    # 表头在第 1 行，数据从第 2 行开始
    assert 2 not in by_row
    row3 = {e.field: e.message for e in by_row[3]}
    assert "不能为空" in row3["产品名称"]
    assert "必须为数字金额" in row3["采购价(USD)"]

    row4 = {e.field: e.message for e in by_row[4]}
    assert "0–100" in row4["退货率(%)"]
    assert "请填写 是 或 否" in row4["需求已验证(是/否)"]

    row5 = {e.field: e.message for e in by_row[5]}
    assert "不支持的平台" in row5["平台"]
    assert "必须为 1–5 的整数" in row5["合规安全评分(1-5)"]

    row6 = {e.field: e.message for e in by_row[6]}
    assert "文件内 SKU 重复" in row6["SKU"]
    assert "首次出现在第 2 行" in row6["SKU"]

    for err in errors:
        assert err.sku  # 错误行尽量带上 SKU 便于定位


# 列索引常量：与 IMPORT_FIELDS 顺序一致
def _col(field: str) -> int:
    return [spec.field for spec in IMPORT_FIELDS].index(field)


PURCHASE_COL = _col("purchase_price")
MARKETPLACE_COL = _col("marketplace")
RETURN_RATE_COL = _col("return_rate")
DEMAND_VERIFIED_COL = _col("demand_verified")
COMPLIANCE_COL = _col("compliance_rating")


def test_optional_columns_can_be_missing_as_long_as_required_headers_exist(container):
    required_only = [spec.header for spec in IMPORT_FIELDS if spec.required]
    field_by_header = {spec.header: spec.field for spec in IMPORT_FIELDS}
    sample = SAMPLE_PRODUCT_ROWS[0]
    row = [sample.get(field_by_header[h]) for h in required_only]
    content = build_xlsx([row], headers=required_only)

    result = container.import_service.process("minimal.xlsx", content, dry_run=True)
    assert result.error_rows == 0, result.errors
    assert result.valid_rows == 1
    assert result.preview[0].marketplace == "amazon"
    assert result.preview[0].sku == str(sample["sku"]).upper()

    # 缺少必填列 → 直接拒绝整个文件
    with pytest.raises(ValidationError) as exc:
        container.import_service.process("missing.xlsx", build_xlsx([row], headers=required_only[:-1]), dry_run=True)
    assert "缺少必填列" in exc.value.message


def test_unknown_headers_are_ignored_and_header_whitespace_normalized(container):
    headers = [spec.header for spec in IMPORT_FIELDS] + ["自定义备注列", "  SKU*  "]
    # 第一列 SKU 与最后的副本：以先出现的列（原 SKU 列）为准；额外未知列不参与校验
    row = rows_as_values(SAMPLE_PRODUCT_ROWS[:1])[0] + ["随便写点什么", "IGNORED-SKU"]
    content = build_xlsx([row], headers=headers)
    result = container.import_service.process("extra.xlsx", content, dry_run=True)
    assert result.valid_rows == 1
    assert result.preview[0].sku == SAMPLE_PRODUCT_ROWS[0]["sku"].upper()


def test_commit_imports_only_valid_rows_and_records_batch(container):
    rows = sample_rows(2)
    bad = list(rows[0])
    bad[0] = "T-BAD-ROW"
    bad[PURCHASE_COL] = "-5"     # 负数采购价
    rows.insert(1, bad)

    content = build_xlsx(rows)
    result = container.import_service.process("mixed.xlsx", content, dry_run=False)

    assert result.dry_run is False
    assert result.total_rows == 3
    assert result.valid_rows == 2
    assert result.imported_rows == 2
    assert result.error_rows == 1
    assert result.status == "partial"
    assert result.batch_id is not None

    items, total = container.product_repo.list()
    assert total == 2
    skus = {item["sku"] for item in items}
    assert "T-BAD-ROW" not in skus

    # 每个导入产品都写入了首条评分快照
    for item in items:
        detail = container.product_service.get_detail(item["id"])
        assert detail["latest_score"] is not None
        assert Decimal(str(detail["latest_score"]["total_score"])) > 0
        assert len(detail["score_history"]) == 1

    batches = container.import_service.list_batches()
    assert len(batches) == 1
    batch = batches[0]
    assert batch["filename"] == "mixed.xlsx"
    assert batch["status"] == "partial"
    assert (batch["total_rows"], batch["valid_rows"], batch["imported_rows"], batch["error_rows"]) == (3, 2, 2, 1)
    errors = batch["errors"] if isinstance(batch["errors"], list) else json.loads(batch["errors"])
    assert errors and errors[0]["field"] == "采购价(USD)"


def test_reimport_reports_duplicate_sku_and_writes_nothing(container):
    content = build_xlsx(sample_rows(1))
    first = container.import_service.process("first.xlsx", content, dry_run=False)
    assert first.status == "completed" and first.imported_rows == 1

    second = container.import_service.process("again.xlsx", content, dry_run=False)
    assert second.imported_rows == 0
    assert second.valid_rows == 0
    assert second.error_rows == 1
    assert second.status == "failed"
    assert second.batch_id is not None
    assert "已存在于产品库" in second.errors[0].message
    assert container.product_repo.list()[1] == 1


def test_csv_utf8_and_gb18030_import(container):
    rows = sample_rows(1, sku="T-CSV-001")
    for encoding, filename in (("utf-8-sig", "goods.csv"), ("gb18030", "goods_gbk.csv")):
        content = build_csv(rows, encoding=encoding)
        result = container.import_service.process(filename, content, dry_run=True)
        assert result.file_type == "csv"
        assert result.valid_rows == 1, result.errors
        assert result.preview[0].sku == "T-CSV-001"


def test_percent_columns_accept_percent_numbers_and_reject_out_of_range(container):
    rows = sample_rows(1, sku="T-PCT-001")
    rows[0][_col("platform_fee_rate")] = 150    # 150% > 100%
    rows[0][_col("tax_rate")] = "abc"
    content = build_xlsx(rows)
    result = container.import_service.process("pct.xlsx", content, dry_run=True)
    fields = {e.field for e in result.errors}
    assert "平台佣金率(%)" in fields
    assert "税费率(%)" in fields
    assert result.valid_rows == 0


def test_unsupported_and_corrupted_files_raise_validation_error(container):
    with pytest.raises(ValidationError) as exc:
        container.import_service.process("notes.txt", b"hello", dry_run=True)
    assert "仅支持" in exc.value.message

    with pytest.raises(ValidationError):
        container.import_service.process("broken.xlsx", b"not a zip file", dry_run=True)

    with pytest.raises(ValidationError) as exc:
        container.import_service.process("empty.xlsx", b"", dry_run=True)
    assert "为空" in exc.value.message

    with pytest.raises(ValidationError) as exc:
        container.import_service.process("legacy.xls", b"whatever", dry_run=True)
    assert "xls" in exc.value.message


def test_header_only_sheet_has_no_rows(container):
    content = build_xlsx([])
    with pytest.raises(ValidationError) as exc:
        container.import_service.process("header_only.xlsx", content, dry_run=True)
    assert "没有可导入的数据行" in exc.value.message


def test_export_scores_summary_and_scorecard_are_readable(container):
    container.import_service.process("seed.xlsx", build_xlsx(sample_rows(2)), dry_run=False)

    summary = container.export_service.export_scores_summary()
    assert sheet_names(summary) == ["选品评分表", "规则与说明"]
    workbook = load_workbook(io.BytesIO(summary))
    try:
        sheet = workbook["选品评分表"]
        rows = [r for r in sheet.iter_rows(values_only=True) if r and r[0]]
        assert len(rows) == 3   # 表头 + 2 个产品
        header_text = " ".join(str(c) for c in rows[0] if c)
        for keyword in ("SKU", "综合得分", "硬性门槛", "决策", "单件毛利(USD)", "净利率", "保本ACOS"):
            assert keyword in header_text
    finally:
        workbook.close()

    items, _ = container.product_repo.list()
    detail = container.product_service.get_detail(items[0]["id"])
    scorecard = container.export_service.export_product_scorecard(detail)
    assert sheet_names(scorecard) == ["选品评分卡", "利润测算"]
    workbook = load_workbook(io.BytesIO(scorecard))
    try:
        card = workbook["选品评分卡"]
        text = " ".join(str(c.value) for row in card.iter_rows() for c in row if c.value is not None)
        assert detail["sku"] in text
        assert "硬性门槛" in text
        assert "八维" in text or "加权" in text
    finally:
        workbook.close()
