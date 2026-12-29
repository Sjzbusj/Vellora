-- 001_init.sql — 初始数据结构
-- 金额、比率统一存为 TEXT 十进制字符串，由应用层使用 Decimal 解析，避免 SQLite 浮点误差。

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    marketplace TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'US',
    product_url TEXT NOT NULL DEFAULT '',
    supplier_name TEXT NOT NULL DEFAULT '',
    purchase_price TEXT NOT NULL,
    moq INTEGER NOT NULL DEFAULT 1 CHECK (moq >= 1),
    weight_kg TEXT NOT NULL DEFAULT '0',
    package_length_cm TEXT NOT NULL DEFAULT '0',
    package_width_cm TEXT NOT NULL DEFAULT '0',
    package_height_cm TEXT NOT NULL DEFAULT '0',
    estimated_sell_price TEXT NOT NULL,
    first_leg_shipping_cost TEXT NOT NULL DEFAULT '0',
    last_leg_shipping_cost TEXT NOT NULL DEFAULT '0',
    platform_fee_rate TEXT NOT NULL DEFAULT '0',
    advertising_cost TEXT NOT NULL DEFAULT '0',
    storage_cost TEXT NOT NULL DEFAULT '0',
    return_rate TEXT NOT NULL DEFAULT '0',
    return_handling_cost TEXT NOT NULL DEFAULT '0',
    warranty_cost TEXT NOT NULL DEFAULT '0',
    tax_rate TEXT NOT NULL DEFAULT '0',
    exchange_loss_rate TEXT NOT NULL DEFAULT '0',
    demand_rating INTEGER NOT NULL CHECK (demand_rating BETWEEN 1 AND 5),
    demand_verified INTEGER NOT NULL DEFAULT 0,
    competition_rating INTEGER NOT NULL CHECK (competition_rating BETWEEN 1 AND 5),
    supply_chain_rating INTEGER NOT NULL CHECK (supply_chain_rating BETWEEN 1 AND 5),
    logistics_rating INTEGER NOT NULL CHECK (logistics_rating BETWEEN 1 AND 5),
    compliance_rating INTEGER NOT NULL CHECK (compliance_rating BETWEEN 1 AND 5),
    after_sales_rating INTEGER NOT NULL CHECK (after_sales_rating BETWEEN 1 AND 5),
    growth_rating INTEGER NOT NULL CHECK (growth_rating BETWEEN 1 AND 5),
    platform_matched INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'archived')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
CREATE INDEX IF NOT EXISTS idx_products_marketplace ON products(marketplace);
CREATE INDEX IF NOT EXISTS idx_products_updated_at ON products(updated_at);

CREATE TABLE IF NOT EXISTS product_scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    demand_score TEXT NOT NULL,
    competition_score TEXT NOT NULL,
    profit_score TEXT NOT NULL,
    supply_chain_score TEXT NOT NULL,
    logistics_score TEXT NOT NULL,
    compliance_score TEXT NOT NULL,
    after_sales_score TEXT NOT NULL,
    growth_score TEXT NOT NULL,
    total_score TEXT NOT NULL,
    hard_gate_passed INTEGER NOT NULL,
    hard_gates_json TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('reject', 'watch', 'small_batch_test', 'key_development')),
    decision_label TEXT NOT NULL,
    reasons_json TEXT NOT NULL,
    net_profit TEXT NOT NULL,
    net_margin TEXT NOT NULL,
    breakeven_acos TEXT NOT NULL,
    profit_json TEXT NOT NULL,
    calculation_json TEXT NOT NULL,
    rules_version TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_scores_product ON product_scores(product_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_scores_decision ON product_scores(decision);

CREATE TABLE IF NOT EXISTS ai_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    score_id INTEGER REFERENCES product_scores(id) ON DELETE SET NULL,
    provider TEXT NOT NULL,
    model_name TEXT NOT NULL DEFAULT '',
    prompt_version TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('success', 'failed')),
    report_markdown TEXT NOT NULL DEFAULT '',
    structured_result_json TEXT NOT NULL DEFAULT '{}',
    raw_response TEXT NOT NULL DEFAULT '',
    error_message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_reports_product ON ai_reports(product_id, id DESC);

CREATE TABLE IF NOT EXISTS import_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL,
    total_rows INTEGER NOT NULL DEFAULT 0,
    valid_rows INTEGER NOT NULL DEFAULT 0,
    imported_rows INTEGER NOT NULL DEFAULT 0,
    error_rows INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('completed', 'partial', 'failed')),
    errors_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
