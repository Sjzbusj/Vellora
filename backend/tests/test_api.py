"""REST API 冒烟测试：产品 CRUD、筛选、报告、导入导出与错误格式。"""
from __future__ import annotations

import io
from decimal import Decimal

from openpyxl import load_workbook

from backend.tests.helpers import build_xlsx, product_payload, sample_rows

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def test_health_meta_rules_and_empty_dashboard(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["rules_version"] == "1.0.0"
    assert body["default_provider"] == "mock"
    providers = {p["name"]: p for p in body["providers"]}
    assert providers["mock"]["available"] is True

    meta = client.get("/api/meta").json()
    assert {"code": "amazon", "label": "Amazon"} in meta["marketplaces"]
    assert len(meta["decisions"]) == 4
    assert len(meta["dimensions"]) == 8
    assert meta["currency"] == "USD"

    rules = client.get("/api/rules").json()
    assert rules["version"] == "1.0.0"
    assert len(rules["hard_gates"]) == 8
    assert rules["decision_thresholds"] == {"key_development": 80, "small_batch_test": 65, "watch": 50}

    dashboard = client.get("/api/dashboard").json()
    assert dashboard["total_products"] == 0
    assert dashboard["by_decision"] == {"key_development": 0, "small_batch_test": 0, "watch": 0, "reject": 0}


def test_index_and_static_assets_are_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "Vellora" in page.text
    assert "选品工作台" in page.text
    assert "/static/brand/vellora-logo-light.png" in page.text
    assert "/static/app.js" in page.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/favicon.png").status_code == 200
    assert client.get("/static/brand/vellora-logo-light.png").status_code == 200
    favicon = client.get("/favicon.ico")
    assert favicon.status_code == 200
    assert favicon.headers["content-type"].startswith("image/png")

    # PWA：manifest / service worker / 主屏幕图标（iPhone 与 Android 添加主屏幕使用）
    manifest_resp = client.get("/manifest.webmanifest")
    assert manifest_resp.status_code == 200
    assert "manifest" in manifest_resp.headers["content-type"]
    manifest = manifest_resp.json()
    assert manifest["short_name"] == "Vellora" and manifest["display"] == "standalone"
    assert manifest["start_url"] == "/#/dashboard" and manifest["scope"] == "/"
    assert {icon["sizes"] for icon in manifest["icons"]} == {"192x192", "512x512"}
    assert any(icon.get("purpose") == "maskable" for icon in manifest["icons"])
    for icon in manifest["icons"]:
        assert client.get(icon["src"]).status_code == 200

    sw = client.get("/sw.js")
    assert sw.status_code == 200
    assert "javascript" in sw.headers["content-type"]
    assert "Service-Worker-Allowed" in sw.headers and "/api/" in sw.text
    for asset in ("/static/icons/icon-192.png", "/static/icons/icon-512.png", "/static/icons/icon-maskable-512.png", "/static/icons/apple-touch-icon.png"):
        assert client.get(asset).status_code == 200
    for tag in ('rel="manifest"', 'rel="apple-touch-icon"', "viewport-fit=cover", "apple-mobile-web-app-capable"):
        assert tag in page.text


def test_product_lifecycle(client):
    created = client.post("/api/products", json=product_payload())
    assert created.status_code == 201
    product = created.json()
    product_id = product["id"]
    assert product["sku"] == "T-PRODUCT-001"
    score = product["latest_score"]
    assert score["total_score"] == "80.22"
    assert score["decision"] == "key_development"
    assert score["decision_label"] == "重点开发"
    assert score["hard_gate_passed"] is True
    assert len(score["hard_gates"]) == 8
    assert len(score["score_history"] if "score_history" in score else product["score_history"]) == 1
    assert Decimal(str(score["net_profit"])) == Decimal("20.30")
    assert Decimal(str(score["net_margin"])) == Decimal("0.2030")

    # 列表与详情
    listing = client.get("/api/products").json()
    assert listing["total"] == 1
    row = listing["items"][0]
    assert row["sku"] == "T-PRODUCT-001"
    assert row["decision"] == "key_development"
    assert row["marketplace_label"] == "Amazon"
    assert row["total_score"] == "80.22"
    assert listing["categories"] == ["皮卡外部改装件"]

    detail = client.get(f"/api/products/{product_id}")
    assert detail.status_code == 200
    assert detail.json()["latest_score"]["id"] == score["id"]

    # 更新：广告费 8 → 12，净利率 20.30% → 16.30%，总分 77.34 → 小批量测试，并新增快照
    updated = client.put(f"/api/products/{product_id}", json=product_payload(advertising_cost="12.00", name="更新后的名称"))
    assert updated.status_code == 200
    body = updated.json()
    assert body["name"] == "更新后的名称"
    assert body["latest_score"]["total_score"] == "77.34"
    assert body["latest_score"]["decision"] == "small_batch_test"
    assert [s["id"] for s in body["score_history"]] == sorted([s["id"] for s in body["score_history"]], reverse=True)
    assert len(body["score_history"]) == 2
    assert body["score_history"][1]["total_score"] == "80.22"   # 历史快照不被覆盖

    # 重新计算：再新增一条快照，结果一致
    recalculated = client.post(f"/api/products/{product_id}/recalculate")
    assert recalculated.status_code == 200
    assert len(recalculated.json()["score_history"]) == 3
    assert recalculated.json()["latest_score"]["total_score"] == "77.34"

    # 总览统计同步
    dash = client.get("/api/dashboard").json()
    assert dash["total_products"] == 1
    assert dash["by_decision"]["small_batch_test"] == 1
    assert dash["by_decision"]["key_development"] == 0
    assert len(dash["recent"]) == 1

    # 删除
    assert client.delete(f"/api/products/{product_id}").status_code == 204
    assert client.get(f"/api/products/{product_id}").status_code == 404
    assert client.get(f"/api/products/{product_id}").json()["code"] == "not_found"
    assert client.delete(f"/api/products/{product_id}").status_code == 404
    assert client.post(f"/api/products/{product_id}/recalculate").status_code == 404
    assert client.get("/api/products").json()["total"] == 0


def test_product_validation_errors_are_localized(client):
    bad = product_payload(marketplace="walmart")
    resp = client.post("/api/products", json=bad)
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "validation_error"
    assert body["detail"] == "输入校验失败"
    errors = {e["field"]: e["message"] for e in body["errors"]}
    assert "marketplace" in errors
    assert "平台必须是以下编码之一" in errors["marketplace"]

    resp = client.post("/api/products", json=product_payload(sku="  ", demand_rating=9, estimated_sell_price="0", unknown_field=1))
    assert resp.status_code == 422
    fields = [e["field"] for e in resp.json()["errors"]]
    assert "sku" in fields and "demand_rating" in fields and "estimated_sell_price" in fields

    resp = client.post("/api/products", json=product_payload(demand_rating=9))
    errors = {e["field"]: e["message"] for e in resp.json()["errors"]}
    assert "1" in errors["demand_rating"] or "5" in errors["demand_rating"] or "值" in errors["demand_rating"]

    resp = client.post("/api/products", json=product_payload(platform_fee_rate="1.5"))
    errors = {e["field"]: e["message"] for e in resp.json()["errors"]}
    assert "platform_fee_rate" in errors

    resp = client.post("/api/products", json={"sku": "ONLY-SKU"})
    assert resp.status_code == 422
    missing = {e["field"] for e in resp.json()["errors"]}
    assert {"name", "category", "marketplace", "purchase_price"} <= missing


def test_duplicate_sku_returns_conflict(client):
    assert client.post("/api/products", json=product_payload()).status_code == 201
    dup = client.post("/api/products", json=product_payload(sku="t-product-001"))
    assert dup.status_code == 409
    body = dup.json()
    assert body["code"] == "conflict"
    assert "SKU 已存在" in body["detail"]

    # 更新成另一个已存在的 SKU 也冲突
    assert client.post("/api/products", json=product_payload(sku="T-OTHER-002")).status_code == 201
    first_id = client.get("/api/products?search=T-PRODUCT-001").json()["items"][0]["id"]
    resp = client.put(f"/api/products/{first_id}", json=product_payload(sku="T-OTHER-002"))
    assert resp.status_code == 409
    assert resp.json()["errors"]["field"] == "sku"

    # 保持自身 SKU 不变则可以更新
    assert client.put(f"/api/products/{first_id}", json=product_payload(sku="T-PRODUCT-001")).status_code == 200


def test_list_filters_search_and_pagination(client):
    client.post("/api/products", json=product_payload(sku="T-KD-001", name="皮卡货箱侧踏板"))
    client.post("/api/products", json=product_payload(sku="T-REJ-002", name="重卡挡泥板", demand_verified=False))
    watch_ratings = {f"{dim}_rating": 3 for dim in (
        "demand", "competition", "supply_chain", "logistics", "compliance", "after_sales", "growth")}
    client.post("/api/products", json=product_payload(
        sku="T-WATCH-003", name="皮卡后视镜盖", marketplace="ebay", category="重卡外部改装件", **watch_ratings))

    all_items = client.get("/api/products").json()
    assert all_items["total"] == 3
    assert len(all_items["marketplaces"]) == 2

    assert [i["sku"] for i in client.get("/api/products?decision=reject").json()["items"]] == ["T-REJ-002"]
    assert client.get("/api/products?decision=watch").json()["total"] == 1
    assert [i["sku"] for i in client.get("/api/products?marketplace=ebay").json()["items"]] == ["T-WATCH-003"]
    assert [i["sku"] for i in client.get("/api/products?category=重卡外部改装件").json()["items"]] == ["T-WATCH-003"]
    assert client.get("/api/products?search=后视镜").json()["total"] == 1
    assert client.get("/api/products?search=t-rej").json()["items"][0]["sku"] == "T-REJ-002"

    page1 = client.get("/api/products?limit=2&offset=0").json()
    page2 = client.get("/api/products?limit=2&offset=2").json()
    assert len(page1["items"]) == 2 and len(page2["items"]) == 1
    assert {i["sku"] for i in page1["items"]} | {i["sku"] for i in page2["items"]} == {"T-KD-001", "T-REJ-002", "T-WATCH-003"}

    bad = client.get("/api/products?decision=unknown")
    assert bad.status_code == 422
    assert bad.json()["code"] == "validation_error"


def test_ai_report_endpoints(client):
    created = client.post("/api/products", json=product_payload()).json()
    product_id = created["id"]

    providers = client.get("/api/ai/providers").json()
    assert {p["name"] for p in providers} == {"mock", "openai_compatible", "opencode"}

    generated = client.post(f"/api/products/{product_id}/reports", json={"provider": "mock"})
    assert generated.status_code == 201
    report = generated.json()
    assert report["status"] == "success"
    assert report["provider"] == "mock"
    assert "## 1. 最终结论" in report["report_markdown"]
    assert report["structured_result"]["final_decision_code"] == "key_development"
    assert report["structured_result"]["profit_summary"]["gross_profit"] == "20.30"

    listed = client.get(f"/api/products/{product_id}/reports").json()
    assert [r["id"] for r in listed] == [report["id"]]
    assert "report_markdown" not in listed[0]

    fetched = client.get(f"/api/reports/{report['id']}").json()
    assert fetched["report_markdown"] == report["report_markdown"]

    md = client.get(f"/api/reports/{report['id']}/export/markdown")
    assert md.status_code == 200
    assert md.headers["content-type"].startswith("text/markdown")
    assert "attachment" in md.headers["content-disposition"]
    assert "## 9. 缺失数据和待验证项" in md.text

    assert client.get("/api/reports/999999").status_code == 404
    assert client.get(f"/api/products/999999/reports").status_code == 404
    bad_provider = client.post(f"/api/products/{product_id}/reports", json={"provider": "nope"})
    assert bad_provider.status_code == 422

    # 不传 body 时使用默认 Provider（mock）
    again = client.post(f"/api/products/{product_id}/reports")
    assert again.status_code == 201
    assert again.json()["provider"] == "mock"


def test_import_export_endpoints(client):
    template = client.get("/api/import/template")
    assert template.status_code == 200
    assert template.headers["content-type"].startswith(XLSX_MIME)
    template_bytes = template.content

    preview = client.post(
        "/api/import/preview",
        files={"file": ("产品导入模板.xlsx", template_bytes, XLSX_MIME)},
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["dry_run"] is True
    assert body["valid_rows"] == 6 and body["error_rows"] == 0
    assert len(body["preview"]) == 6
    assert body["batch_id"] is None
    assert client.get("/api/products").json()["total"] == 0    # 预览不落库

    commit = client.post(
        "/api/import/commit",
        files={"file": ("产品导入模板.xlsx", template_bytes, XLSX_MIME)},
    )
    assert commit.status_code == 201
    result = commit.json()
    assert result["imported_rows"] == 6
    assert result["status"] == "completed"
    assert result["batch_id"] == 1
    assert client.get("/api/products").json()["total"] == 6

    # 再次提交同一文件：全部为 SKU 已存在错误，不新增产品
    again = client.post(
        "/api/import/commit",
        files={"file": ("产品导入模板.xlsx", template_bytes, XLSX_MIME)},
    )
    assert again.status_code == 201
    assert again.json()["imported_rows"] == 0
    assert again.json()["status"] == "failed"
    assert again.json()["error_rows"] == 6
    assert client.get("/api/products").json()["total"] == 6

    batches = client.get("/api/import/batches").json()
    assert len(batches) == 2
    assert batches[0]["id"] == 2 and batches[0]["status"] == "failed"
    assert batches[1]["status"] == "completed"
    assert batches[1]["imported_rows"] == 6
    assert len(batches[0]["errors"]) == 6

    # 非法文件
    bad = client.post("/api/import/preview", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert bad.status_code == 422
    assert bad.json()["code"] == "validation_error"
    assert "仅支持" in bad.json()["detail"]

    # 缺列
    missing_cols = build_xlsx(sample_rows(1), headers=["SKU*", "产品名称*"])
    bad2 = client.post("/api/import/preview", files={"file": ("mini.xlsx", missing_cols, XLSX_MIME)})
    assert bad2.status_code == 422
    assert "缺少必填列" in bad2.json()["detail"]

    # 汇总评分表导出
    summary = client.get("/api/export/scores.xlsx")
    assert summary.status_code == 200
    assert summary.headers["content-type"].startswith(XLSX_MIME)
    workbook = load_workbook(io.BytesIO(summary.content), read_only=True)
    try:
        assert workbook.sheetnames == ["选品评分表", "规则与说明"]
        sheet = workbook["选品评分表"]
        rows = list(sheet.iter_rows(values_only=True))
        assert len(rows) == 7    # 表头 + 6 个产品
    finally:
        workbook.close()

    # 单产品评分卡导出
    first = client.get("/api/products").json()["items"][0]
    card = client.get(f"/api/products/{first['id']}/export/excel")
    assert card.status_code == 200
    assert card.headers["content-type"].startswith(XLSX_MIME)
    workbook = load_workbook(io.BytesIO(card.content), read_only=True)
    try:
        assert workbook.sheetnames == ["选品评分卡", "利润测算"]
    finally:
        workbook.close()

    assert client.get("/api/products/99999/export/excel").status_code == 404


def test_openapi_docs_available(client):
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    paths = schema.json()["paths"]
    for path in ("/api/health", "/api/products", "/api/products/{product_id}", "/api/import/preview", "/api/export/scores.xlsx"):
        assert path in paths
