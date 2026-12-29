(function () {
  'use strict';

  /* ============================================================
     核心：常量、状态、API、格式化、图标
     ============================================================ */

  const DECISIONS = [
    { code: 'key_development', label: '重点开发', short: '重点开发' },
    { code: 'small_batch_test', label: '小批量测试', short: '小批量' },
    { code: 'watch', label: '观察', short: '观察' },
    { code: 'reject', label: '淘汰', short: '淘汰' }
  ];
  const DECISION_ORDER = DECISIONS.map((d) => d.code);
  const DIMENSIONS = [
    { key: 'demand', label: '需求强度', short: '需求' },
    { key: 'competition', label: '竞争机会', short: '竞争' },
    { key: 'profit', label: '利润质量', short: '利润' },
    { key: 'supply_chain', label: '供应链', short: '供应链' },
    { key: 'logistics', label: '物流仓储', short: '物流' },
    { key: 'compliance', label: '合规安全', short: '合规' },
    { key: 'after_sales', label: '售后风险', short: '售后' },
    { key: 'growth', label: '增长潜力', short: '增长' }
  ];
  const RATING_FIELDS = [
    { name: 'demand_rating', label: '需求评分' },
    { name: 'competition_rating', label: '竞争机会评分' },
    { name: 'supply_chain_rating', label: '供应链评分' },
    { name: 'logistics_rating', label: '物流评分' },
    { name: 'compliance_rating', label: '合规安全评分' },
    { name: 'after_sales_rating', label: '售后可控评分' },
    { name: 'growth_rating', label: '增长潜力评分' }
  ];
  const RATE_FIELDS = ['platform_fee_rate', 'return_rate', 'tax_rate', 'exchange_loss_rate'];
  const MONEY_FIELDS = [
    'purchase_price', 'estimated_sell_price', 'first_leg_shipping_cost', 'last_leg_shipping_cost',
    'advertising_cost', 'storage_cost', 'return_handling_cost', 'warranty_cost',
    'weight_kg', 'package_length_cm', 'package_width_cm', 'package_height_cm'
  ];
  const RATE_DEFAULTS = {
    platform_fee_rate: '0.15',
    return_rate: '0',
    tax_rate: '0',
    exchange_loss_rate: '0.005'
  };
  const DEFAULT_FILTERS = { search: '', decision: '', marketplace: '', category: '', limit: 20, offset: 0 };
  const PROVIDER_FALLBACK_LABELS = {
    mock: 'Mock 离线报告',
    opencode: 'OpenCode CLI',
    openai_compatible: 'OpenAI 兼容接口'
  };
  const PRODUCT_DEFAULTS = {
    sku: '', name: '', category: '', marketplace: 'amazon', country: 'US', product_url: '', supplier_name: '',
    purchase_price: '', moq: 1, weight_kg: '', package_length_cm: '', package_width_cm: '', package_height_cm: '',
    estimated_sell_price: '', first_leg_shipping_cost: '', last_leg_shipping_cost: '',
    platform_fee_rate: '0.15', advertising_cost: '', storage_cost: '', return_rate: '0',
    return_handling_cost: '', warranty_cost: '', tax_rate: '0', exchange_loss_rate: '0.005',
    demand_rating: '', demand_verified: false, competition_rating: '', supply_chain_rating: '',
    logistics_rating: '', compliance_rating: '', after_sales_rating: '', growth_rating: '',
    platform_matched: false, notes: '', status: 'active'
  };

  const state = {
    meta: null,
    rules: null,
    providers: [],
    health: null,
    categories: [],
    currentRuleVersion: '',
    routeSeq: 0,
    route: { path: '/dashboard', query: new URLSearchParams() },
    productFilters: { ...DEFAULT_FILTERS },
    productsData: null,
    detail: null,
    detailSelection: null,
    importState: null,
    version: '',
    updateInfo: null,
    updateResult: null,
    updateCheckedAt: 0,
    updateChecking: false,
    updateDownload: null,
    updateApplying: false,
    updateApplyTarget: '',
    updateError: '',
    updatePollTimer: null,
    updateToastShown: false
  };

  const ICONS = {
    grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    box: '<path d="M21 8 12 3 3 8v8l9 5 9-5V8Z"/><path d="m3 8 9 5 9-5"/><path d="M12 13v8"/>',
    upload: '<path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/>',
    uploadCloud: '<path d="M12 13v8"/><path d="m8 17 4-4 4 4"/><path d="M20 16.5A4.5 4.5 0 0 0 17.5 8h-1.1A7 7 0 1 0 4 14.9"/>',
    sliders: '<path d="M4 6h10M18 6h2M4 12h2M10 12h10M4 18h8M16 18h4"/><circle cx="16" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="14" cy="18" r="2"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    minus: '<path d="M5 12h14"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    download: '<path d="M12 4v12"/><path d="m7 11 5 5 5-5"/><path d="M4 20h16"/>',
    edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4Z"/>',
    trash: '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="m6 7 1 13h10l1-13"/><path d="M10 11v5M14 11v5"/>',
    arrowRight: '<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>',
    arrowLeft: '<path d="M19 12H5"/><path d="m11 18-6-6 6-6"/>',
    check: '<path d="m5 12 4.5 4.5L19 7"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    alertTriangle: '<path d="M12 3 2.8 19.5h18.4Z"/><path d="M12 9v4.5"/><circle cx="12" cy="16.5" r="0.9" fill="currentColor" stroke="none"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5"/><circle cx="12" cy="7.6" r="0.9" fill="currentColor" stroke="none"/>',
    sparkles: '<path d="m12 3 1.7 4.8L18.5 9.5l-4.8 1.7L12 16l-1.7-4.8L5.5 9.5l4.8-1.7Z"/><path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8Z"/><path d="m5 3 .6 1.7L7.3 5.3 5.6 6 5 7.7 4.4 6 2.7 5.3l1.7-.6Z"/>',
    refresh: '<path d="M20 11a8 8 0 0 0-14.3-4.2L4 9"/><path d="M4 4v5h5"/><path d="M4 13a8 8 0 0 0 14.3 4.2L20 15"/><path d="M20 20v-5h-5"/>',
    fileText: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h6M9 9h1"/>',
    fileSpreadsheet: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z"/><path d="M14 3v5h5"/><path d="M9 12h6M9 16h6M12 12v6"/>',
    checkCircle: '<circle cx="12" cy="12" r="9"/><path d="m8.3 12.2 2.5 2.5 4.9-5.2"/>',
    xCircle: '<circle cx="12" cy="12" r="9"/><path d="m9 9 6 6M15 9l-6 6"/>',
    alertCircle: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5V13"/><circle cx="12" cy="16.3" r="0.9" fill="currentColor" stroke="none"/>',
    target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.3" fill="currentColor" stroke="none"/>',
    percent: '<path d="m19 5-14 14"/><circle cx="7.5" cy="7.5" r="2.5"/><circle cx="16.5" cy="16.5" r="2.5"/>',
    shield: '<path d="M12 3 4.5 6v5.4c0 4.4 3 8.2 7.5 9.6 4.5-1.4 7.5-5.2 7.5-9.6V6Z"/><path d="m8.7 12 2.2 2.2 4.4-4.6"/>',
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.2 2"/>',
    scan: '<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3"/><path d="M7 12h10"/>',
    layers: '<path d="m12 3 9 5-9 5-9-5Z"/><path d="m3 13 9 5 9-5"/><path d="m3 17 9 5 9-5"/>',
    wallet: '<path d="M4 7a2 2 0 0 1 2-2h12v4"/><rect x="4" y="7" width="17" height="13" rx="2"/><path d="M16 13.5h3"/>',
    chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
    filter: '<path d="M3 5h18l-7 8v5l-4 2v-7Z"/>',
    external: '<path d="M14 4h6v6"/><path d="M20 4 10 14"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>'
  };

  function icon(name, size = 18, cls = '') {
    const body = ICONS[name] || ICONS.info;
    return `<svg${cls ? ` class="${cls}"` : ''} width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
  }

  function esc(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  const usdFmt = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const numFmt = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  function money(value) {
    if (value === null || value === undefined || value === '') return '—';
    const n = Number(value);
    if (!Number.isFinite(n)) return '—';
    return usdFmt.format(n);
  }
  function pct(value, digits = 2) {
    if (value === null || value === undefined || value === '') return '—';
    const n = Number(value);
    if (!Number.isFinite(n)) return '—';
    return (n * 100).toFixed(digits) + '%';
  }
  function scoreText(value) {
    if (value === null || value === undefined || value === '') return '—';
    const n = Number(value);
    return Number.isFinite(n) ? n.toFixed(2) : '—';
  }
  function pad2(n) { return String(n).padStart(2, '0'); }
  function fmtDateTime(iso) {
    if (!iso) return '—';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return String(iso);
    return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())} ${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
  }
  function decisionMeta(code) {
    return DECISIONS.find((d) => d.code === code) || { code: code || '', label: code || '未评分', short: '未评分' };
  }
  function decisionBadge(code, label) {
    if (!code) return '<span class="badge badge-neutral">未评分</span>';
    return `<span class="badge badge-${esc(code)}"><i class="b-dot"></i>${esc(label || decisionMeta(code).label)}</span>`;
  }
  function providerLabel(name, providers) {
    const list = providers || state.providers || [];
    const found = list.find((p) => p.name === name);
    return found ? found.label : (PROVIDER_FALLBACK_LABELS[name] || name || 'AI 引擎');
  }
  function countryLabel(code) {
    const list = (state.meta && state.meta.countries) || [];
    const found = list.find((c) => c.code === code);
    return found ? found.label : code;
  }
  function rateToInput(value) {
    if (value === null || value === undefined || value === '') return '';
    const n = Number(value) * 100;
    return Number.isFinite(n) ? String(Number(n.toFixed(4))) : '';
  }
  function plainToInput(value) {
    if (value === null || value === undefined) return '';
    return String(value);
  }
  function productInitials(name) {
    const clean = String(name || '品').replace(/[\s\-_/（）()]+/g, '');
    return clean.slice(0, 2).toUpperCase();
  }
  function avatarTone(text) {
    let hash = 0;
    for (let i = 0; i < String(text || '').length; i++) hash = (hash * 31 + String(text).charCodeAt(i)) % 9973;
    return ['', 'teal', 'blue', 'rose'][hash % 4];
  }
  function countryOptions(selected) {
    const list = ((state.meta && state.meta.countries) || [{ code: 'US', label: '美国' }]).slice();
    if (selected && !list.some((c) => c.code === selected)) list.push({ code: selected, label: selected });
    return list.map((c) => `<option value="${esc(c.code)}" ${c.code === selected ? 'selected' : ''}>${esc(c.label)} (${esc(c.code)})</option>`).join('');
  }
  class ApiError extends Error {
    constructor(message, status = 0, code = '', details = null) {
      super(message);
      this.name = 'ApiError';
      this.status = status;
      this.code = code;
      this.details = details;
    }
  }

  async function api(path, options = {}) {
    const opts = { method: options.method || 'GET', headers: {} };
    if (options.body !== undefined) {
      if (options.body instanceof FormData) {
        opts.body = options.body;
      } else {
        opts.headers['Content-Type'] = 'application/json';
        opts.body = JSON.stringify(options.body);
      }
    }
    let res;
    try {
      res = await fetch(path, opts);
    } catch (err) {
      throw new ApiError('无法连接服务，请确认后端已启动后重试。', 0, 'network_error');
    }
    if (!res.ok) {
      let data = null;
      try { data = await res.json(); } catch (err) { data = null; }
      const detail = data && typeof data.detail === 'string' ? data.detail : '';
      let message = detail || `请求失败（HTTP ${res.status}）`;
      if (!detail && data && Array.isArray(data.detail)) {
        message = data.detail.map((d) => d.msg || String(d)).join('；');
      }
      throw new ApiError(message, res.status, (data && data.code) || '', data ? data.errors : null);
    }
    const ct = res.headers.get('content-type') || '';
    if (ct.includes('application/json')) return res.json();
    return res;
  }

  async function ensureMeta() {
    if (!state.meta) state.meta = await api('/api/meta');
    return state.meta;
  }
  async function ensureRules() {
    if (!state.rules) {
      state.rules = await api('/api/rules');
      state.currentRuleVersion = state.rules.version || '';
    }
    return state.rules;
  }

  /* ---------- Toast / Modal ---------- */
  function toast(message, type = 'success', duration = 3600) {
    const root = document.getElementById('toast-root');
    if (!root) return;
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    const ic = type === 'error' ? 'alertCircle' : (type === 'info' ? 'info' : 'checkCircle');
    el.innerHTML = `<span class="toast-icon">${icon(ic, 18)}</span><span class="toast-msg">${esc(message)}</span><button class="toast-close" type="button" aria-label="关闭提示">${icon('x', 14)}</button>`;
    root.appendChild(el);
    const remove = () => { if (!el.isConnected) return; el.classList.add('leaving'); setTimeout(() => el.remove(), 210); };
    el.querySelector('.toast-close').addEventListener('click', remove);
    setTimeout(remove, duration);
  }
  function openModal(innerHtml) {
    const root = document.getElementById('modal-root');
    root.innerHTML = `<div class="modal-overlay">${innerHtml}</div>`;
    document.body.style.overflow = 'hidden';
  }
  function closeModal() {
    const root = document.getElementById('modal-root');
    root.innerHTML = '';
    document.body.style.overflow = '';
    if (state.updatePollTimer) { clearInterval(state.updatePollTimer); state.updatePollTimer = null; }
  }
  function showModalError(boxId, err) {
    const box = document.getElementById(boxId);
    if (!box) return;
    let extra = '';
    if (Array.isArray(err.details) && err.details.length) {
      extra = '<ul>' + err.details.slice(0, 6).map((d) => `<li>${esc(d.field ? `${d.field}：` : '')}${esc(d.message || '')}</li>`).join('') + '</ul>';
    }
    box.hidden = false;
    box.innerHTML = `<strong>${esc(err.message || '操作失败')}</strong>${extra}`;
    box.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  /* ---------- 侧边栏壳数据 ---------- */
  function updateShell(productCount) {
    const countEl = document.getElementById('nav-product-count');
    if (countEl && productCount !== undefined && productCount !== null) countEl.textContent = String(productCount);
    const dot = document.getElementById('shell-ai-dot');
    const tag = document.getElementById('shell-ai-tag');
    const text = document.getElementById('shell-ai-text');
    const version = document.getElementById('shell-rules-version');
    if (version) version.textContent = state.health && state.health.rules_version ? `v${state.health.rules_version}` : (state.currentRuleVersion ? `v${state.currentRuleVersion}` : '—');
    updateShellUpdateButton();
    if (!dot || !tag || !text) return;
    const providers = state.providers || [];
    const def = providers.find((p) => p.is_default) || providers[0];
    const available = providers.filter((p) => p.available);
    let active = def && def.available ? def : available[0];
    if (active) {
      dot.className = 'dot';
      tag.textContent = active.label;
      text.textContent = active.message || '引擎可用';
    } else if (def) {
      dot.className = 'dot offline';
      tag.textContent = def.label;
      text.textContent = `默认引擎不可用：${def.message || '请检查环境变量配置'}`;
    } else {
      dot.className = 'dot offline';
      tag.textContent = '未连接';
      text.textContent = '无法读取 AI 引擎状态，请确认后端已启动。';
    }
  }
  async function refreshShell() {
    try {
      const [health, products] = await Promise.all([api('/api/health'), api('/api/products?limit=1')]);
      state.health = health;
      state.version = health.version || state.version;
      state.providers = health.providers || [];
      updateShell(products.total);
      return true;
    } catch (err) {
      updateShell();
      return false;
    }
  }

  /* ============================================================
     路由
     ============================================================ */
  function parseHash() {
    const raw = location.hash.replace(/^#/, '') || '/dashboard';
    const idx = raw.indexOf('?');
    return {
      path: idx >= 0 ? raw.slice(0, idx) || '/dashboard' : raw,
      query: new URLSearchParams(idx >= 0 ? raw.slice(idx + 1) : '')
    };
  }
  function setActiveNav(path) {
    let active = '';
    if (path === '/dashboard') active = 'dashboard';
    else if (path === '/products' || /^\/products\/\d+$/.test(path)) active = 'products';
    else if (path === '/import') active = 'import';
    else if (path === '/rules') active = 'rules';
    else if (path === '/ai-settings') active = 'ai-settings';
    document.querySelectorAll('.nav-item').forEach((el) => el.classList.toggle('active', el.dataset.nav === active));
  }
  function navigate(hash) {
    if (location.hash === hash) route();
    else location.hash = hash;
  }
  function pageSkeleton() {
    return `<div class="loading-page"><div class="skeleton" style="width:140px;height:12px"></div><div class="skeleton" style="width:280px;height:32px;margin-top:12px"></div><div class="kpi-grid" style="margin-top:24px">${'<div class="skeleton" style="height:122px;border-radius:14px"></div>'.repeat(4)}</div><div class="skeleton" style="height:300px;margin-top:18px;border-radius:14px"></div></div>`;
  }
  async function route() {
    const seq = ++state.routeSeq;
    const view = document.getElementById('view');
    const parsed = parseHash();
    state.route = parsed;
    setActiveNav(parsed.path);
    view.onclick = view.onchange = view.oninput = view.ondragover = view.ondragenter = view.ondragleave = view.ondrop = view.onkeydown = null;
    view.innerHTML = pageSkeleton();
    try {
      if (parsed.path === '/dashboard') await renderDashboard(view, seq);
      else if (parsed.path === '/products') await renderProducts(view, seq);
      else if (/^\/products\/\d+$/.test(parsed.path)) await renderDetail(view, seq, Number(parsed.path.split('/')[2]));
      else if (parsed.path === '/import') await renderImport(view, seq);
      else if (parsed.path === '/rules') await renderRules(view, seq);
      else if (parsed.path === '/ai-settings') await renderAISettings(view, seq);
      else if (parsed.path === '/' || parsed.path === '') { location.hash = '#/dashboard'; return; }
      else { renderRouteError(view, new ApiError('页面不存在', 404)); return; }
      if (seq === state.routeSeq) window.scrollTo({ top: 0, behavior: 'auto' });
    } catch (err) {
      if (seq === state.routeSeq) renderRouteError(view, err);
    }
  }
  function renderRouteError(view, err) {
    const notFound = err && err.status === 404;
    view.innerHTML = `${pageHead({ eyebrow: 'OOPS', title: notFound ? '没有找到这个页面' : '页面加载失败', sub: esc(err && err.message ? err.message : '发生未知错误，请稍后重试。') })}
      <div class="card"><div class="empty-state"><div class="empty-icon">${icon(notFound ? 'search' : 'alertTriangle', 24)}</div><div class="empty-title">${notFound ? '内容不存在或已被删除' : '无法读取数据'}</div><div class="empty-text">${esc(err && err.message ? err.message : '请确认后端服务正在运行，然后重试。')}</div><div class="empty-actions"><button class="btn btn-primary" data-action="retry-route">${icon('refresh', 15)}重新加载</button><a class="btn" href="#/dashboard">返回总览</a></div></div></div>`;
    view.onclick = (e) => {
      if (e.target.closest('[data-action="retry-route"]')) route();
    };
  }

  function pageHead({ eyebrow, title, sub, actions }) {
    return `<div class="page-head"><div class="page-head-main"><div class="eyebrow">${esc(eyebrow)}</div><h1 class="page-title">${esc(title)}</h1>${sub ? `<p class="page-sub">${sub}</p>` : ''}</div>${actions ? `<div class="page-actions">${actions}</div>` : ''}</div>`;
  }

  /* ============================================================
     总览 Dashboard
     ============================================================ */
  async function renderDashboard(view, seq) {
    const [data, rules] = await Promise.all([api('/api/dashboard'), ensureRules()]);
    if (seq !== state.routeSeq) return;
    const actions = `<a class="btn" href="#/import">${icon('upload', 16)}导入 Excel</a><button class="btn btn-primary" data-action="new-product">${icon('plus', 16)}新增产品</button>`;
    const head = pageHead({
      eyebrow: 'OVERVIEW',
      title: '选品总览',
      sub: '把产品判断变成可复算的数字：先过硬性门槛，再做八维加权评分，利润先算后解释。',
      actions
    });
    if (!data.total_products) {
      view.innerHTML = head + onboardingHtml();
    } else {
      const total = data.total_products;
      const kd = data.by_decision.key_development || 0;
      const pctOf = (n) => total ? Math.round((n / total) * 100) : 0;
      const avgMargin = Number(data.avg_net_margin);
      const minMargin = Number(rules.profit.minimum_net_margin);
      const kdThreshold = Number(rules.decision_thresholds.key_development);
      const sbThreshold = Number(rules.decision_thresholds.small_batch_test);
      const watchThreshold = Number(rules.decision_thresholds.watch);
      const decisionTiles = DECISIONS.map((d) => {
        const count = data.by_decision[d.code] || 0;
        const share = pctOf(count);
        return `<div class="decision-tile ${d.code}">
          <div class="decision-name">${d.label}</div>
          <div class="decision-count">${count}<small>个</small></div>
          <div class="decision-bar"><div class="decision-bar-fill" style="width:${share}%"></div></div>
          <div class="decision-share">占比 ${share}%</div>
        </div>`;
      }).join('');
      let callout;
      if (kd > 0) {
        callout = `<strong>${kd} 个产品进入重点开发区间。</strong>先核对缺失的市场与合规数据，再安排小批量测款；当前共 ${data.gate_passed} 个产品通过全部硬性门槛。`;
      } else if ((data.by_decision.small_batch_test || 0) > 0) {
        callout = `<strong>${data.by_decision.small_batch_test} 个产品可进入小批量测试。</strong>暂无产品达到重点开发阈值，可先用最小起订量验证广告效率与退货率。`;
      } else if ((data.by_decision.watch || 0) > 0) {
        callout = `暂无产品达到小批量测试阈值，<strong>${data.by_decision.watch} 个产品处于观察区</strong>，建议先补齐需求或利润证据。`;
      } else {
        callout = '当前没有产品达到小批量测试及以上区间，建议优先复核采购、物流、售价与差异化定位。';
      }
      const cats = data.by_category || [];
      const maxCat = Math.max(1, ...cats.map((c) => c.c));
      const catHtml = cats.length ? `<div class="category-list">${cats.map((c) => {
        const avg = Number(c.avg_score || 0);
        return `<div class="category-row"><div class="category-meta"><span class="category-name">${esc(c.category)}</span><span class="category-val"><strong>${c.c}</strong> 个 · 均分 ${avg.toFixed(1)}</span></div><div class="category-bar"><div class="category-bar-fill" style="width:${Math.max(4, Math.round((c.c / maxCat) * 100))}%"></div></div></div>`;
      }).join('')}</div>` : '<div class="empty-state" style="padding:24px 0"><div class="empty-text">暂无品类数据</div></div>';
      const recentRows = (data.recent || []).map(productRowHtml).join('');
      view.innerHTML = `${head}
        <div class="kpi-grid fade-in">
          <div class="kpi-card is-feature">
            <div class="kpi-top"><span class="kpi-label">产品总数</span><span class="kpi-icon">${icon('box', 17)}</span></div>
            <div class="kpi-value">${total}<span class="kpi-unit">个</span></div>
            <div class="kpi-foot">全部产品均已生成至少一次评分快照</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-top"><span class="kpi-label">平均综合得分</span><span class="kpi-icon">${icon('target', 17)}</span></div>
            <div class="kpi-value">${Number(data.avg_score || 0).toFixed(2)}<span class="kpi-unit">/ 100</span></div>
            <div class="kpi-foot">重点开发 ${kd} 个 · 通过全部门槛 ${data.gate_passed} 个</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-top"><span class="kpi-label">平均净利率</span><span class="kpi-icon sand">${icon('percent', 17)}</span></div>
            <div class="kpi-value">${pct(data.avg_net_margin)}</div>
            <div class="kpi-foot">最低净利率要求 ${pct(minMargin)}${Number.isFinite(avgMargin) && avgMargin < minMargin ? ' · <span class="text-danger">当前均值低于底线</span>' : ''}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-top"><span class="kpi-label">通过全部硬性门槛</span><span class="kpi-icon green">${icon('shield', 17)}</span></div>
            <div class="kpi-value">${data.gate_passed}<span class="kpi-unit">/ ${total} 个</span></div>
            <div class="kpi-foot">任一硬性门槛未通过，无论总分多少均直接淘汰</div>
          </div>
        </div>
        <div class="dashboard-grid section-gap fade-in">
          <div class="card">
            <div class="card-head">
              <div><div class="card-title">决策分布</div><div class="card-sub">按每个产品最新一次评分快照统计 · 阈值 ${watchThreshold} / ${sbThreshold} / ${kdThreshold}</div></div>
              <span class="meta-chip">${icon('sparkles', 13)} 已生成 ${data.report_count} 份 AI 报告</span>
            </div>
            <div class="card-body">
              <div class="decision-grid">${decisionTiles}</div>
              <div class="decision-callout">${icon('info', 16)}<div>${callout}</div></div>
            </div>
          </div>
          <div class="card">
            <div class="card-head">
              <div><div class="card-title">品类结构</div><div class="card-sub">按产品数量排序，附最新平均得分</div></div>
            </div>
            <div class="card-body">
              ${catHtml}
              <div class="dash-note">评分只是决策辅助：硬性门槛决定“能不能做”，加权得分决定“先做哪个”。AI 报告仅解释规则引擎结果，不替代真实市场调研。</div>
            </div>
          </div>
        </div>
        <div class="card section-gap fade-in">
          <div class="card-head">
            <div><div class="card-title">最近更新</div><div class="card-sub">点击任意一行查看评分详情、利润明细与 AI 报告</div></div>
            <a class="link-arrow" href="#/products">查看全部产品 ${icon('arrowRight', 14)}</a>
          </div>
          <div class="card-body flush">
            <div class="table-wrap">
              <table class="data-table">
                <thead><tr><th>产品</th><th>综合得分</th><th>结论</th><th class="align-right">单件毛利</th><th class="align-right">净利率</th><th>更新时间</th><th></th></tr></thead>
                <tbody>${recentRows}</tbody>
              </table>
            </div>
          </div>
        </div>`;
    }
    view.onclick = (e) => {
      if (e.target.closest('[data-action="new-product"]')) { openProductModal(null); return; }
      const editBtn = e.target.closest('[data-edit-id]');
      if (editBtn) { e.stopPropagation(); openProductModal(Number(editBtn.dataset.editId)); return; }
      const viewBtn = e.target.closest('[data-view-id]');
      if (viewBtn) { navigate(`#/products/${viewBtn.dataset.viewId}`); return; }
      const row = e.target.closest('[data-product-id]');
      if (row) navigate(`#/products/${row.dataset.productId}`);
    };
  }

  function onboardingHtml() {
    const templateHref = '/api/import/template';
    return `<div class="card onboarding fade-in">
      <div class="eyebrow" style="justify-content:center">GET STARTED</div>
      <h2>先建立第一批选品基线</h2>
      <p>不需要先做爬虫或接入平台 API。先用模板录入成本、售价与专家评分，系统会自动算利润、判定硬性门槛并生成可复算的评分与 AI 报告。</p>
      <div class="onboarding-grid">
        <div class="step-card"><span class="step-num">01</span><h3>下载并填写模板</h3><p>模板含 6 条示例数据，覆盖重点开发、小批量测试、观察与淘汰四种结论，可直接体验。</p><a class="btn btn-sm" href="${templateHref}">${icon('download', 14)}下载导入模板</a></div>
        <div class="step-card"><span class="step-num">02</span><h3>上传 Excel / CSV</h3><p>系统逐行校验必填字段、数值、比率与枚举；错误行返回行号、字段和原因，确认后只导入有效行。</p><a class="link-arrow" href="#/import">前往 Excel 导入 ${icon('arrowRight', 14)}</a></div>
        <div class="step-card"><span class="step-num">03</span><h3>查看评分并生成报告</h3><p>每个产品自动生成利润测算、门槛检查与八维评分；一键生成 AI 解释报告并可导出评分卡。</p><a class="link-arrow" href="#/rules">查看评分规则 ${icon('arrowRight', 14)}</a></div>
      </div>
      <div class="onboarding-actions">
        <a class="btn btn-primary" href="#/import">${icon('upload', 16)}导入示例 Excel</a>
        <button class="btn" data-action="new-product">${icon('plus', 16)}手动新增产品</button>
      </div>
    </div>`;
  }

  function scoreCell(score, decision) {
    if (score === null || score === undefined || score === '') return '<span class="muted">—</span>';
    const n = Number(score);
    const cls = n >= 80 ? 'high' : (n >= 65 ? 'mid' : 'low');
    return `<div class="score-cell"><span class="score-big">${scoreText(score)}</span><span class="score-bar"><span class="score-bar-fill ${cls}" style="width:${Math.max(0, Math.min(100, n))}%"></span></span></div>`;
  }

  function productRowHtml(item) {
    const label = item.decision_label || (item.decision ? decisionMeta(item.decision).label : '');
    return `<tr class="clickable" data-product-id="${item.id}">
      <td><div class="product-cell"><div class="product-avatar ${avatarTone(item.category || item.name)}">${esc(productInitials(item.name))}</div><div style="min-width:0"><div class="product-name">${esc(item.name)}</div><div class="product-meta"><span>${esc(item.sku)}</span><span class="sep">·</span><span>${esc(item.category)}</span><span class="sep">·</span><span>${esc(item.marketplace_label || item.marketplace)}</span></div></div></div></td>
      <td>${scoreCell(item.total_score, item.decision)}</td>
      <td>${decisionBadge(item.decision, label)}${item.hard_gate_passed === false ? '<span class="cell-sub text-danger">门槛未通过</span>' : ''}</td>
      <td class="align-right"><span class="money-main">${money(item.net_profit)}</span></td>
      <td class="align-right"><span class="money-main">${pct(item.net_margin)}</span></td>
      <td><span class="cell-sub" style="margin-top:0">${fmtDateTime(item.updated_at)}</span></td>
      <td><div class="row-actions"><button type="button" class="btn btn-ghost btn-icon btn-sm" data-edit-id="${item.id}" title="编辑产品" aria-label="编辑产品">${icon('edit', 15)}</button><button type="button" class="btn btn-ghost btn-icon btn-sm" data-view-id="${item.id}" title="查看详情" aria-label="查看详情">${icon('arrowRight', 15)}</button></div></td>
    </tr>`;
  }

  /* ============================================================
     产品库
     ============================================================ */
  let productsSeq = 0;
  let productSearchTimer = null;

  function buildProductQuery() {
    const f = state.productFilters;
    const params = new URLSearchParams();
    if (f.search) params.set('search', f.search);
    if (f.decision) params.set('decision', f.decision);
    if (f.marketplace) params.set('marketplace', f.marketplace);
    if (f.category) params.set('category', f.category);
    params.set('limit', String(f.limit || 20));
    params.set('offset', String(f.offset || 0));
    return params.toString();
  }

  function filterBarHtml() {
    const f = state.productFilters;
    const meta = state.meta || { marketplaces: [] };
    const cats = state.productsData ? state.productsData.categories : (state.categories || []);
    return `<div class="card filter-bar">
      <div class="filter-row">
        <div class="search-box">${icon('search', 17)}<input id="product-search" class="input" type="search" placeholder="搜索产品名称、SKU、品类或供应商…" value="${esc(f.search)}" autocomplete="off" aria-label="搜索产品"></div>
        <select id="filter-category" class="select select-sm" aria-label="按品类筛选"><option value="">全部品类</option>${cats.map((c) => `<option value="${esc(c)}" ${c === f.category ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>
        <select id="filter-marketplace" class="select select-sm" aria-label="按平台筛选"><option value="">全部平台</option>${meta.marketplaces.map((m) => `<option value="${esc(m.code)}" ${m.code === f.marketplace ? 'selected' : ''}>${esc(m.label)}</option>`).join('')}</select>
        <button type="button" class="btn btn-ghost btn-sm" data-action="reset-filters">${icon('refresh', 14)}重置</button>
      </div>
      <div class="filter-row">
        <div class="segmented" role="tablist" aria-label="按决策筛选">
          <button type="button" class="seg-btn ${f.decision === '' ? 'active' : ''}" data-decision="">全部</button>
          ${DECISIONS.map((d) => `<button type="button" class="seg-btn ${f.decision === d.code ? 'active' : ''}" data-decision="${d.code}"><span>${d.label}</span></button>`).join('')}
        </div>
      </div>
    </div>`;
  }

  function paginationHtml(total) {
    const f = state.productFilters;
    const limit = f.limit || 20;
    const from = total === 0 ? 0 : f.offset + 1;
    const to = Math.min(total, f.offset + limit);
    const prevDisabled = f.offset <= 0;
    const nextDisabled = f.offset + limit >= total;
    return `<div class="pagination"><span class="pagination-info">显示第 ${from}–${to} 条，共 ${total} 条</span><div class="pagination-btns"><button type="button" class="btn btn-sm" data-page="prev" ${prevDisabled ? 'disabled' : ''}>${icon('arrowLeft', 14)}上一页</button><button type="button" class="btn btn-sm" data-page="next" ${nextDisabled ? 'disabled' : ''}>下一页${icon('arrowRight', 14)}</button></div></div>`;
  }

  function productResultsHtml(data) {
    const f = state.productFilters;
    const filtered = !!(f.search || f.decision || f.marketplace || f.category);
    if (!data.items.length) {
      return `<div class="filter-meta"><span>共 <strong>${data.total}</strong> 个产品${filtered ? '（已筛选）' : ''}</span><span>按最近更新排序</span></div>
        <div class="card"><div class="empty-state"><div class="empty-icon">${icon(filtered ? 'filter' : 'box', 24)}</div><div class="empty-title">${filtered ? '没有符合筛选条件的产品' : '产品库还是空的'}</div><div class="empty-text">${filtered ? '试着调整关键词或清空筛选条件，再查看一次。' : '可以下载导入模板批量导入，也可以手动新增第一个产品。'}</div><div class="empty-actions">${filtered ? `<button type="button" class="btn btn-primary" data-action="reset-filters">清空筛选</button>` : `<button type="button" class="btn btn-primary" data-action="new-product">${icon('plus', 15)}新增产品</button><a class="btn" href="#/import">导入 Excel</a>`}</div></div></div>`;
    }
    return `<div class="filter-meta"><span>共 <strong>${data.total}</strong> 个产品${filtered ? '（已筛选）' : ''}</span><span>按最近更新排序</span></div>
      <div class="card" style="overflow:hidden">
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>产品</th><th>综合得分</th><th>结论</th><th class="align-right">单件毛利</th><th class="align-right">净利率</th><th class="align-right">保本 ACOS</th><th>更新时间</th><th></th></tr></thead>
            <tbody>${data.items.map(productRowHtml).join('')}</tbody>
          </table>
        </div>
        ${paginationHtml(data.total)}
      </div>`;
  }

  async function loadProducts() {
    const area = document.getElementById('products-area');
    if (!area) return;
    const seq = ++productsSeq;
    area.innerHTML = `<div class="filter-meta"><span class="muted">正在加载产品…</span></div><div class="card">${'<div class="skeleton" style="height:54px;margin:12px 22px;border-radius:8px"></div>'.repeat(5)}</div>`;
    try {
      const data = await api('/api/products?' + buildProductQuery());
      if (seq !== productsSeq) return;
      const currentArea = document.getElementById('products-area');
      if (!currentArea) return;
      state.productsData = data;
      state.categories = data.categories || [];
      currentArea.innerHTML = productResultsHtml(data);
      const catSel = document.getElementById('filter-category');
      if (catSel) {
        const cats = data.categories || [];
        const cur = state.productFilters.category;
        catSel.innerHTML = '<option value="">全部品类</option>' + cats.map((c) => `<option value="${esc(c)}" ${c === cur ? 'selected' : ''}>${esc(c)}</option>`).join('');
        if (cur && !cats.includes(cur)) catSel.value = '';
      }
    } catch (err) {
      if (seq !== productsSeq) return;
      const currentArea = document.getElementById('products-area');
      if (!currentArea) return;
      currentArea.innerHTML = `<div class="card"><div class="empty-state"><div class="empty-icon">${icon('alertTriangle', 24)}</div><div class="empty-title">无法加载产品列表</div><div class="empty-text">${esc(err.message || '请稍后重试')}</div><div class="empty-actions"><button type="button" class="btn btn-primary" data-action="retry-products">${icon('refresh', 15)}重试</button></div></div></div>`;
    }
  }

  async function resetProductFilters() {
    state.productFilters = { ...DEFAULT_FILTERS };
    const target = '#/products';
    if (location.hash === target) await route();
    else location.hash = target;
  }

  async function renderProducts(view, seq) {
    await ensureMeta();
    const q = state.route.query;
    const qd = q.get('decision');
    if (qd && DECISION_ORDER.includes(qd)) {
      state.productFilters.decision = qd;
      state.productFilters.offset = 0;
    }
    const data = await api('/api/products?' + buildProductQuery());
    if (seq !== state.routeSeq) return;
    state.productsData = data;
    state.categories = data.categories || [];
    const rulesVer = (state.rules && state.rules.version) || state.currentRuleVersion || '';
    view.innerHTML = pageHead({
      eyebrow: 'PRODUCT LIBRARY',
      title: '产品库',
      sub: `共 ${data.total} 个产品${rulesVer ? ` · 评分规则 v${esc(rulesVer)}` : ''} · 每次编辑都会生成新的评分快照，历史记录不会被覆盖。`,
      actions: `<a class="btn" href="/api/export/scores.xlsx">${icon('download', 16)}导出评分表</a><button type="button" class="btn btn-primary" data-action="new-product">${icon('plus', 16)}新增产品</button>`
    }) + filterBarHtml() + '<div id="products-area" class="fade-in">' + productResultsHtml(data) + '</div>';

    view.onclick = (e) => {
      const newBtn = e.target.closest('[data-action="new-product"]');
      if (newBtn) { openProductModal(null); return; }
      const resetBtn = e.target.closest('[data-action="reset-filters"]');
      if (resetBtn) { resetProductFilters(); return; }
      const retryBtn = e.target.closest('[data-action="retry-products"]');
      if (retryBtn) { loadProducts(); return; }
      const editBtn = e.target.closest('[data-edit-id]');
      if (editBtn) { e.stopPropagation(); openProductModal(Number(editBtn.dataset.editId)); return; }
      const seg = e.target.closest('.seg-btn');
      if (seg) {
        state.productFilters.decision = seg.dataset.decision || '';
        state.productFilters.offset = 0;
        view.querySelectorAll('.seg-btn').forEach((b) => b.classList.toggle('active', b === seg));
        loadProducts();
        return;
      }
      const pageBtn = e.target.closest('[data-page]');
      if (pageBtn && !pageBtn.disabled) {
        const limit = state.productFilters.limit || 20;
        if (pageBtn.dataset.page === 'prev') state.productFilters.offset = Math.max(0, state.productFilters.offset - limit);
        else state.productFilters.offset += limit;
        loadProducts();
        return;
      }
      const viewBtn = e.target.closest('[data-view-id]');
      if (viewBtn) { navigate(`#/products/${viewBtn.dataset.viewId}`); return; }
      const row = e.target.closest('tr[data-product-id]');
      if (row) { navigate(`#/products/${row.dataset.productId}`); }
    };
    view.onchange = (e) => {
      if (e.target.id === 'filter-category') { state.productFilters.category = e.target.value; state.productFilters.offset = 0; loadProducts(); }
      else if (e.target.id === 'filter-marketplace') { state.productFilters.marketplace = e.target.value; state.productFilters.offset = 0; loadProducts(); }
    };
    view.oninput = (e) => {
      if (e.target.id === 'product-search') {
        state.productFilters.search = e.target.value;
        state.productFilters.offset = 0;
        clearTimeout(productSearchTimer);
        productSearchTimer = setTimeout(loadProducts, 280);
      }
    };
    view.onkeydown = (e) => {
      if (e.target.id === 'product-search' && e.key === 'Enter') {
        clearTimeout(productSearchTimer);
        state.productFilters.search = e.target.value;
        state.productFilters.offset = 0;
        loadProducts();
      }
    };
  }

  /* ============================================================
     产品表单弹窗
     ============================================================ */
  function fieldLabel(label, required) {
    return `<label class="field-label" for="f-__NAME__">${esc(label)}${required ? ' <span class="req">*</span>' : ''}</label>`;
  }
  function textField(opts) {
    const { label, name, value = '', required = false, type = 'text', placeholder = '', span = '', affix = '', hint = '', list = '', min = null, max = null, step = null, minlength = null, maxlength = null, extra = '' } = opts;
    const attrs = [`type="${type}"`, `id="f-${name}"`, `name="${name}"`, `class="input"`, `value="${esc(value)}"`, `autocomplete="off"`];
    if (required) attrs.push('required');
    if (placeholder) attrs.push(`placeholder="${esc(placeholder)}"`);
    if (min !== null) attrs.push(`min="${min}"`);
    if (max !== null) attrs.push(`max="${max}"`);
    if (step !== null) attrs.push(`step="${step}"`);
    if (minlength !== null) attrs.push(`minlength="${minlength}"`);
    if (maxlength !== null) attrs.push(`maxlength="${maxlength}"`);
    if (list) attrs.push(`list="${list}"`);
    if (extra) attrs.push(extra);
    const input = `<input ${attrs.join(' ')}>`;
    const control = affix ? `<div class="affix-wrap">${input}<span class="affix">${esc(affix)}</span></div>` : input;
    return `<div class="field ${span}">${fieldLabel(label, required).replace('__NAME__', name)}${control}${hint ? `<div class="field-hint">${esc(hint)}</div>` : ''}</div>`;
  }
  function selectField(opts) {
    const { label, name, value = '', options = [], required = false, span = '', placeholder = '', hint = '' } = opts;
    const ph = placeholder ? `<option value="" disabled ${String(value) === '' ? 'selected' : ''}>${esc(placeholder)}</option>` : '';
    const optsHtml = options.map((o) => `<option value="${esc(o.value)}" ${String(o.value) === String(value) ? 'selected' : ''} ${o.disabled ? 'disabled' : ''}>${esc(o.label)}</option>`).join('');
    return `<div class="field ${span}">${fieldLabel(label, required).replace('__NAME__', name)}<select id="f-${name}" name="${name}" class="select" ${required ? 'required' : ''}>${ph}${optsHtml}</select>${hint ? `<div class="field-hint">${esc(hint)}</div>` : ''}</div>`;
  }
  function moneyField(name, label, required, value, opts = {}) {
    return textField({ label, name, value: plainToInput(value), required, type: 'number', min: '0', step: '0.01', affix: '$', placeholder: '0.00', ...opts });
  }
  function rateField(name, label, required, value, opts = {}) {
    return textField({ label, name, value: rateToInput(value), required, type: 'number', min: '0', max: '100', step: '0.01', affix: '%', placeholder: '0', ...opts });
  }
  function ratingHint(n) {
    const hints = (state.meta && state.meta.rating_hints) || {};
    return hints[String(n)] || '';
  }
  function ratingField(name, label, value) {
    const options = [1, 2, 3, 4, 5].map((n) => ({ value: String(n), label: `${n} 分 · ${ratingHint(n)}` }));
    const current = value === null || value === undefined ? '' : String(value);
    const placeholder = `<option value="" disabled ${current === '' ? 'selected' : ''}>请选择 1–5 分</option>`;
    const opts = options.map((o) => `<option value="${o.value}" ${o.value === current ? 'selected' : ''}>${esc(o.label)}</option>`).join('');
    return `<div class="field" data-rating-field="${name}"><label class="field-label" for="f-${name}">${esc(label)} <span class="req">*</span></label><select id="f-${name}" name="${name}" class="select" required>${placeholder}${opts}</select></div>`;
  }

  function productFormHtml(product) {
    const isEdit = !!product;
    const d = isEdit ? product : PRODUCT_DEFAULTS;
    const cats = Array.from(new Set([...(state.categories || []), '皮卡外部改装件', '重卡外部改装件'].filter(Boolean)));
    const hintText = isEdit ? '保存后会重新测算利润、硬性门槛与八维评分，并新增一条评分快照；历史评分与 AI 报告不会被覆盖。' : '保存后系统将自动测算利润、判定硬性门槛、计算八维加权总分，并生成首条评分快照。';
    return `<div class="modal" role="dialog" aria-modal="true" aria-labelledby="product-modal-title">
      <div class="modal-header">
        <div><div class="modal-eyebrow">${isEdit ? `编辑产品 · ${esc(d.sku)}` : '新建产品'}</div><div class="modal-title" id="product-modal-title">${isEdit ? '编辑产品资料' : '录入产品资料'}</div><div class="modal-sub">带 <span class="req" style="color:var(--red)">*</span> 为必填项；金额单位为 USD，比率按百分比填写。</div></div>
        <button type="button" class="modal-close" data-close-modal aria-label="关闭">${icon('x', 18)}</button>
      </div>
      <div class="modal-body">
        <div class="form-tip">${icon('sparkles', 16)}<div>${esc(hintText)}</div></div>
        <form id="product-form" autocomplete="off">
          <div id="product-form-error" class="form-error-box" hidden></div>
          <input type="hidden" name="status" value="${esc(d.status || 'active')}">
          <section class="form-section">
            <div class="form-section-head"><span class="sec-index">01</span><div><div class="sec-title">基础信息</div><div class="sec-desc">产品标识、平台与品类。SKU 会自动转为大写，且在产品库内唯一。</div></div></div>
            <div class="form-grid">
              ${textField({ label: 'SKU', name: 'sku', value: d.sku, required: true, placeholder: '例如 PT-FENDER-001', maxlength: 64 })}
              ${textField({ label: '产品名称', name: 'name', value: d.name, required: true, placeholder: '车型 + 年款 + 部位 + 材质/规格', span: 'span-2', maxlength: 200 })}
              ${textField({ label: '品类', name: 'category', value: d.category, required: true, placeholder: '例如 皮卡外部改装件', list: 'category-options', maxlength: 100 })}
              ${selectField({ label: '平台', name: 'marketplace', value: d.marketplace, required: true, options: ((state.meta && state.meta.marketplaces) || []).map((m) => ({ value: m.code, label: m.label })) })}
              <div class="field"><label class="field-label" for="f-country">国家/市场 <span class="req">*</span></label><select id="f-country" name="country" class="select" required>${countryOptions(d.country || 'US')}</select></div>
              ${textField({ label: '供应商名称', name: 'supplier_name', value: d.supplier_name, placeholder: '供应商简称', maxlength: 200 })}
              ${textField({ label: 'MOQ', name: 'moq', value: d.moq, required: true, type: 'number', min: '1', step: '1', placeholder: '1' })}
              ${textField({ label: '产品 / 竞品链接', name: 'product_url', value: d.product_url, placeholder: 'https://…（选填）', span: 'span-2', maxlength: 1000 })}
              ${textField({ label: '备注', name: 'notes', value: d.notes, placeholder: '竞品观察、供应商情况、待验证项（选填）', span: 'span-2', maxlength: 4000 })}
            </div>
            <datalist id="category-options">${cats.map((c) => `<option value="${esc(c)}"></option>`).join('')}</datalist>
          </section>

          <section class="form-section">
            <div class="form-section-head"><span class="sec-index">02</span><div><div class="sec-title">成本、定价与物流参数</div><div class="sec-desc">金额单位 USD，比率按百分比填写（15 表示 15%）。退货摊销 = 退货率 ×（采购 + 头程 + 尾程 + 退货处理费）。</div></div></div>
            <div class="form-grid">
              ${moneyField('purchase_price', '采购价', true, d.purchase_price)}
              ${moneyField('estimated_sell_price', '预计售价', true, d.estimated_sell_price)}
              ${moneyField('first_leg_shipping_cost', '头程运费', true, d.first_leg_shipping_cost)}
              ${moneyField('last_leg_shipping_cost', '尾程运费', true, d.last_leg_shipping_cost)}
              ${rateField('platform_fee_rate', '平台佣金率', true, d.platform_fee_rate)}
              ${moneyField('advertising_cost', '广告费 / 件', true, d.advertising_cost)}
              ${moneyField('storage_cost', '仓储费 / 件', true, d.storage_cost)}
              ${rateField('return_rate', '退货率', true, d.return_rate)}
              ${moneyField('return_handling_cost', '退货处理费 / 件', false, d.return_handling_cost, { hint: '用于退货摊销，留空按 0 计' })}
              ${moneyField('warranty_cost', '质保 / 售后费 / 件', false, d.warranty_cost, { hint: '留空按 0 计' })}
              ${rateField('tax_rate', '税费率', false, d.tax_rate, { hint: '按售价计提，留空按 0 计' })}
              ${rateField('exchange_loss_rate', '汇损率', false, d.exchange_loss_rate, { hint: '按售价计提，留空按 0 计' })}
              ${moneyField('weight_kg', '单件重量', false, d.weight_kg, { affix: 'kg', placeholder: '0.00', hint: '仅用于档案与物流复核，不参与自动计费' })}
              ${moneyField('package_length_cm', '包装长', false, d.package_length_cm, { affix: 'cm', placeholder: '0', hint: '长 × 宽 × 高，单位 cm' })}
              ${moneyField('package_width_cm', '包装宽', false, d.package_width_cm, { affix: 'cm', placeholder: '0' })}
              ${moneyField('package_height_cm', '包装高', false, d.package_height_cm, { affix: 'cm', placeholder: '0' })}
            </div>
          </section>

          <section class="form-section">
            <div class="form-section-head"><span class="sec-index">03</span><div><div class="sec-title">专家评分与门槛判定</div><div class="sec-desc">评分 1–5 分：1 = 很弱/高风险，3 = 及格，5 = 很强/明显优势。门槛要求：需求已验证且需求 ≥ 3 分；竞争、供应链、物流、合规、售后均 ≥ 3 分，并确认平台匹配。</div></div></div>
            <div class="form-grid">
              ${ratingField('demand_rating', '需求评分', d.demand_rating)}
              ${ratingField('competition_rating', '竞争机会评分', d.competition_rating)}
              ${ratingField('supply_chain_rating', '供应链评分', d.supply_chain_rating)}
              ${ratingField('logistics_rating', '物流评分', d.logistics_rating)}
              ${ratingField('compliance_rating', '合规安全评分', d.compliance_rating)}
              ${ratingField('after_sales_rating', '售后可控评分', d.after_sales_rating)}
              ${ratingField('growth_rating', '增长潜力评分', d.growth_rating)}
              <div class="field"><label class="field-label">需求证据状态</label><div class="field-hint" style="padding-top:10px">需求未验证时，无论需求评分多高，硬性门槛都不通过。</div></div>
              <div class="span-4 check-grid">
                <label class="check-card"><input type="checkbox" name="demand_verified" ${d.demand_verified ? 'checked' : ''}><span><span class="check-title">需求已验证（硬性门槛）</span><span class="check-desc">已有真实搜索量、销量趋势、竞品评论或广告测试等可核验的需求证据，而不只是主观判断。</span></span></label>
                <label class="check-card"><input type="checkbox" name="platform_matched" ${d.platform_matched ? 'checked' : ''}><span><span class="check-title">平台与模式匹配（硬性门槛）</span><span class="check-desc">已确认产品与目标平台、履约模式（海外仓 / 直发）及店铺定位匹配。</span></span></label>
              </div>
            </div>
          </section>
        </form>
      </div>
      <div class="modal-footer">
        <div class="modal-foot-info">${icon('shield', 15)}<span>所有金额在后端使用 Decimal 计算并保留到分</span></div>
        <div class="modal-foot-actions"><button type="button" class="btn" data-close-modal>取消</button><button type="submit" form="product-form" id="product-submit-btn" class="btn btn-primary">${isEdit ? '保存修改并重新评分' : '保存并计算评分'}</button></div>
      </div>
    </div>`;
  }

  function normalizeRateInput(raw) {
    if (raw === null || raw === undefined || String(raw).trim() === '') return '0';
    const n = Number(String(raw).trim());
    if (!Number.isFinite(n)) return String(raw).trim();
    return (n / 100).toFixed(6).replace(/0+$/, '').replace(/\.$/, '') || '0';
  }
  function collectProductPayload(form) {
    const fd = new FormData(form);
    const payload = {};
    ['sku', 'name', 'category', 'product_url', 'supplier_name', 'notes'].forEach((name) => {
      payload[name] = String(fd.get(name) || '').trim();
    });
    payload.marketplace = String(fd.get('marketplace') || '');
    payload.country = String(fd.get('country') || 'US');
    payload.status = String(fd.get('status') || 'active');
    MONEY_FIELDS.forEach((name) => {
      const raw = fd.get(name);
      payload[name] = (raw === null || String(raw).trim() === '') ? '0' : String(raw).trim().replace(/,/g, '');
    });
    RATE_FIELDS.forEach((name) => {
      payload[name] = normalizeRateInput(fd.get(name));
    });
    const moqRaw = fd.get('moq');
    payload.moq = moqRaw === null || String(moqRaw).trim() === '' ? 0 : parseInt(String(moqRaw), 10);
    RATING_FIELDS.forEach(({ name }) => {
      const raw = fd.get(name);
      payload[name] = raw === null || String(raw) === '' ? 0 : parseInt(String(raw), 10);
    });
    payload.demand_verified = !!(form.querySelector('[name="demand_verified"]') || {}).checked;
    payload.platform_matched = !!(form.querySelector('[name="platform_matched"]') || {}).checked;
    return payload;
  }

  async function openProductModal(productId) {
    let product = null;
    if (productId) {
      try { product = await api(`/api/products/${productId}`); } catch (err) { toast(err.message || '无法读取产品资料', 'error'); return; }
    }
    await ensureMeta();
    openModal(productFormHtml(product));
    const form = document.getElementById('product-form');
    const errorBox = document.getElementById('product-form-error');
    const submitBtn = document.getElementById('product-submit-btn');
    setTimeout(() => { const first = form.querySelector('input:not([type="hidden"]), select'); if (first) first.focus({ preventScroll: true }); }, 30);
    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      errorBox.hidden = true;
      if (!form.checkValidity()) { form.reportValidity(); return; }
      const payload = collectProductPayload(form);
      const original = submitBtn.innerHTML;
      submitBtn.disabled = true;
      submitBtn.innerHTML = '<span class="spinner light"></span>保存中…';
      try {
        let saved;
        if (product) saved = await api(`/api/products/${product.id}`, { method: 'PUT', body: payload });
        else saved = await api('/api/products', { method: 'POST', body: payload });
        closeModal();
        toast(product ? '产品已更新，并生成新的评分快照' : '产品已创建，并生成首条评分快照');
        await refreshShell();
        const path = state.route.path;
        if (!product) { navigate(`#/products/${saved.id}`); return; }
        if (/^\/products\/\d+$/.test(path)) await route();
        else if (path === '/products') await loadProducts();
        else await route();
      } catch (err) {
        submitBtn.disabled = false;
        submitBtn.innerHTML = original;
        showModalError('product-form-error', err);
      }
    });
  }

  /* ============================================================
     产品详情 + AI 报告
     ============================================================ */
  function gateCondition(code, rules) {
    const gateMin = rules && rules.ratings ? rules.ratings.gate_min : 3;
    const minMargin = rules && rules.profit ? rules.profit.minimum_net_margin : 0.15;
    const map = {
      stable_demand: `需求已验证 = 是，且需求评分 ≥ ${gateMin}`,
      competition_enterable: `竞争机会评分 ≥ ${gateMin}`,
      profit_meets_minimum: `净利率 ≥ ${pct(minMargin)}`,
      supply_chain_stable: `供应链评分 ≥ ${gateMin}`,
      logistics_suitable: `物流评分 ≥ ${gateMin}`,
      compliance_low_risk: `合规安全评分 ≥ ${gateMin}`,
      after_sales_manageable: `售后可控评分 ≥ ${gateMin}`,
      platform_matched: '平台与模式匹配 = 是'
    };
    return map[code] || '';
  }

  function pickDefaultProvider(providers) {
    const list = providers || [];
    return list.find((p) => p.is_default && p.available) || list.find((p) => p.available) || null;
  }

  function providerHintHtml(selectedName, providers) {
    const list = providers || [];
    if (!list.length) return '未读取到 AI 引擎配置。';
    const p = list.find((x) => x.name === selectedName);
    if (!p) return '请选择一个可用的 AI 引擎。 <a class="link-arrow" href="#/ai-settings" style="font-size:inherit">去配置 AI 引擎 ' + icon('arrowRight', 12) + '</a>';
    const settingsLink = ' <a class="link-arrow" href="#/ai-settings" style="font-size:inherit">去配置 AI 引擎 ' + icon('arrowRight', 12) + '</a>';
    if (p.available) {
      const def = list.find((x) => x.is_default);
      const fallback = def && !def.available && selectedName !== def.name
        ? ` <span class="text-warning">（默认引擎「${esc(def.label)}」当前不可用，已临时使用可用引擎）</span>`
        : '';
      return `<span class="text-success" style="font-weight:600">${esc(p.label)} 可用</span> · ${esc(p.message)}${fallback}${p.name === 'mock' ? settingsLink : ''}`;
    }
    return `<span class="text-danger" style="font-weight:600">${esc(p.label)} 不可用</span> · ${esc(p.message)}${settingsLink}`;
  }

  function engineRowsHtml(engines) {
    const list = engines || [];
    if (!list.length) return '<div class="empty-text">未读取到 AI 引擎状态。</div>';
    return list.map((p) => `<div class="provider-row">
      <span class="dot ${p.available ? '' : 'offline'}"></span>
      <div class="provider-info"><div class="provider-name">${esc(p.label)}${p.is_default ? '<span class="badge badge-info" style="height:20px;font-size:10.5px">默认</span>' : ''}${p.available ? '<span class="badge badge-success" style="height:20px;font-size:10.5px">可用</span>' : '<span class="badge badge-neutral" style="height:20px;font-size:10.5px">未配置</span>'}<span class="meta-chip" style="font-size:10.5px">${esc(p.model || '未指定模型')}</span></div><div class="provider-msg">${esc(p.message || '')}</div></div>
    </div>`).join('');
  }

  function reportTabsHtml(ds) {
    return `<div class="reports-sidebar-head"><span>报告历史</span><span>${ds.reports.length} 份</span></div><div class="reports-list">${ds.reports.map((r) => {
      const active = r.id === ds.selectedReportId;
      return `<button type="button" class="report-tab ${active ? 'active' : ''}" data-action="select-report" data-report-id="${r.id}">
        <span class="report-tab-top"><span class="report-tab-title">${esc(providerLabel(r.provider, ds.providers))}</span><span class="${r.status === 'success' ? 'report-status-success' : 'report-status-failed'}">${r.status === 'success' ? '成功' : '失败'}</span></span>
        <span class="report-tab-meta"><span>#${r.id} · ${fmtDateTime(r.created_at)}</span></span>
      </button>`;
    }).join('')}</div>`;
  }

  function viewerHtml(ds) {
    if (ds.generating) {
      return `<div class="generating-box"><div class="generating-icon">${icon('sparkles', 24)}</div><div class="generating-title">正在生成选品报告<span class="pulse-dots"><i></i><i></i><i></i></span></div><div class="generating-text">正在调用「${esc(providerLabel(ds.selectedProvider, ds.providers))}」分析当前评分、门槛与利润数据。<br>Mock 通常瞬间完成；OpenCode CLI 或真实模型可能需要数十秒，请保持页面打开。</div></div>`;
    }
    if (ds.reportLoading) {
      return `<div class="generating-box"><div class="generating-icon">${icon('fileText', 24)}</div><div class="generating-title">正在读取报告…</div></div>`;
    }
    const r = ds.selectedReport;
    if (!r) {
      return `<div class="report-empty"><div class="empty-icon">${icon('sparkles', 24)}</div><div class="empty-title">还没有可查看的报告</div><div class="empty-text">点击右上角「生成选品报告」，系统会输出 9 个固定章节的分析报告并保存在历史中。</div></div>`;
    }
    if (r.status !== 'success') {
      return `<div class="report-body"><div class="report-failed">
        <div class="report-failed-head">${icon('alertTriangle', 18)} 本次报告生成失败</div>
        <div class="report-failed-text">${esc(r.error_message || '未知错误')}<br>产品资料与评分数据未受影响。失败记录已保存在报告历史中，可切换引擎后重试。</div>
        <div class="report-failed-actions"><button type="button" class="btn btn-sm btn-primary" data-action="retry-report">${icon('refresh', 14)}重试生成</button></div>
        ${r.raw_response ? `<details class="raw-response"><summary>查看模型原始输出（已保存用于排查）</summary><pre>${esc(r.raw_response)}</pre></details>` : ''}
      </div></div>`;
    }
    const structured = r.structured_result || {};
    const code = structured.final_decision_code || '';
    return `<div class="report-viewer-head">
        <div><div class="report-viewer-title">${icon('fileText', 16)} 选品分析报告 ${code ? `<span class="badge badge-${esc(code)}">${esc(structured.final_decision || decisionMeta(code).label)}</span>` : ''}</div>
        <div class="report-meta-line">报告 #${r.id} · ${esc(providerLabel(r.provider, ds.providers))} / ${esc(r.model_name || '')} · ${fmtDateTime(r.created_at)} · 提示词 ${esc(r.prompt_version || '')}</div></div>
        <div class="report-actions"><a class="btn btn-sm" href="/api/reports/${r.id}/export/markdown">${icon('download', 14)}下载 Markdown</a><button type="button" class="btn btn-sm btn-ghost" data-action="copy-report">${icon('copy', 14)}复制正文</button></div>
      </div>
      <div class="report-body"><div class="markdown">${renderMarkdown(r.report_markdown || '')}</div></div>`;
  }

  function reportsSectionHtml(product, ds) {
    const reports = ds.reports || [];
    const providers = ds.providers || [];
    const available = providers.filter((p) => p.available);
    const selectedSuccess = !!(ds.selectedReport && ds.selectedReport.status === 'success');
    const selectedProvider = providers.find((p) => p.name === ds.selectedProvider) || null;
    const selectedReady = !!(selectedProvider && selectedProvider.available);
    const modelSuffix = (p) => (p.name !== 'mock' && p.model && p.model !== '未配置模型' && p.model !== 'OpenCode 默认模型' ? ` · ${p.model}` : '');
    const options = providers.map((p) => `<option value="${esc(p.name)}" ${p.name === ds.selectedProvider ? 'selected' : ''} ${p.available ? '' : 'disabled'}>${esc(p.label + modelSuffix(p))}${p.available ? '' : '（未配置）'}</option>`).join('');
    const disabledSel = (ds.generating || !available.length) ? 'disabled' : '';
    const generateDisabled = (!selectedReady || ds.generating) ? 'disabled' : '';
    const generateLabel = ds.generating ? '<span class="spinner light"></span>正在生成…' : `${icon('sparkles', 15)}${selectedSuccess ? '重新生成报告' : '生成选品报告'}`;
    const empty = reports.length === 0 && !ds.generating;
    return `<div class="card ai-section" id="reports-section">
      <div class="card-head">
        <div><div class="card-title">${icon('sparkles', 18, 'title-icon')} AI 选品报告</div><div class="card-sub">确定性计算在前，AI 解释在后。AI 不会改动分数、门槛与利润数字；缺失的真实市场数据统一标记为待验证。</div></div>
        <div class="ai-head-actions">
          <select id="report-provider-select" class="select provider-select" aria-label="选择 AI 引擎" ${disabledSel}>${options}</select>
          <button type="button" class="btn btn-primary" data-action="generate-report" ${generateDisabled ? 'disabled' : ''}>${generateLabel}</button>
        </div>
      </div>
      <div class="provider-hint" id="provider-hint" style="padding:10px 22px 0">${providerHintHtml(ds.selectedProvider, providers)}</div>
      <div class="card-body">
        ${empty ? `<div class="report-empty"><div class="empty-icon">${icon('sparkles', 24)}</div><div class="empty-title">还没有 AI 报告</div><div class="empty-text">点击右上角「生成选品报告」。系统会把当前评分、门槛、利润与规则作为结构化输入，生成 9 个固定章节的分析报告并保存到历史记录。</div></div>` : `<div class="reports-layout"><aside class="reports-sidebar">${reportTabsHtml(ds)}</aside><section class="report-viewer">${viewerHtml(ds)}</section></div>`}
      </div>
    </div>`;
  }

  function refreshReportsSection() {
    const ds = state.detail;
    const sec = document.getElementById('reports-section');
    if (!ds || !sec) return;
    const holder = document.createElement('div');
    holder.innerHTML = reportsSectionHtml(ds.product, ds);
    const fresh = holder.firstElementChild;
    if (fresh) sec.replaceWith(fresh);
  }

  function updateProviderHint() {
    const ds = state.detail;
    const hint = document.getElementById('provider-hint');
    if (ds && hint) hint.innerHTML = providerHintHtml(ds.selectedProvider, ds.providers);
  }

  async function selectReport(id) {
    const ds = state.detail;
    if (!ds || ds.generating) return;
    if (ds.selectedReportId === id && ds.selectedReport) return;
    ds.selectedReportId = id;
    ds.selectedReport = null;
    ds.reportLoading = true;
    state.detailSelection = { productId: ds.productId, reportId: id };
    refreshReportsSection();
    try {
      const full = await api(`/api/reports/${id}`);
      if (state.detail !== ds) return;
      ds.selectedReport = full;
    } catch (err) {
      if (state.detail === ds) toast(err.message || '无法加载报告', 'error');
    } finally {
      if (state.detail === ds) { ds.reportLoading = false; refreshReportsSection(); }
    }
  }

  async function generateReport() {
    const ds = state.detail;
    if (!ds || ds.generating) return;
    const provider = ds.selectedProvider;
    if (!provider) { toast('当前没有可用的 AI 引擎，请检查配置', 'error'); return; }
    ds.generating = true;
    ds.generatingProvider = provider;
    refreshReportsSection();
    const productId = ds.productId;
    let resultReport = null;
    let failure = null;
    try {
      resultReport = await api(`/api/products/${productId}/reports`, { method: 'POST', body: { provider } });
    } catch (err) {
      failure = err;
    }
    if (state.detail !== ds) return; // 用户已离开该产品页
    let reports = ds.reports;
    try { reports = await api(`/api/products/${productId}/reports`); } catch (err) { /* 保留旧列表 */ }
    if (state.detail !== ds) return;
    ds.reports = reports;
    ds.generating = false;
    if (resultReport && resultReport.id) {
      ds.selectedReportId = resultReport.id;
      ds.selectedReport = resultReport;
      state.detailSelection = { productId, reportId: resultReport.id };
      refreshReportsSection();
      toast('AI 选品报告已生成并保存', 'success');
      refreshShell();
    } else {
      const failedId = failure && failure.details && failure.details.report_id ? Number(failure.details.report_id) : null;
      if (failedId) {
        ds.selectedReportId = failedId;
        state.detailSelection = { productId, reportId: failedId };
        try { ds.selectedReport = await api(`/api/reports/${failedId}`); } catch (err) { ds.selectedReport = null; }
      }
      if (state.detail !== ds) return;
      refreshReportsSection();
      toast((failure && failure.message) || '报告生成失败，失败记录已保存', 'error', 5400);
    }
  }

  function ratingPillsHtml(product) {
    const fields = [
      ['需求', 'demand_rating'], ['竞争', 'competition_rating'], ['供应链', 'supply_chain_rating'], ['物流', 'logistics_rating'],
      ['合规', 'compliance_rating'], ['售后', 'after_sales_rating'], ['增长', 'growth_rating']
    ];
    return `<div class="rating-summary">${fields.map(([label, field]) => {
      const v = Number(product[field] || 0);
      const cls = v <= 2 ? 'low' : (v === 3 ? 'mid' : '');
      return `<div class="rating-pill ${cls}"><span>${label}</span><strong>${v}/5</strong></div>`;
    }).join('')}</div>`;
  }

  function profitTableHtml(profit) {
    const cur = profit.currency || 'USD';
    const rows = [
      ['预计售价', profit.sell_price],
      ['采购成本', profit.purchase_price],
      ['头程运费', profit.first_leg_shipping_cost],
      ['尾程运费', profit.last_leg_shipping_cost],
      [`平台佣金（${pct(profit.platform_fee_rate)}）`, profit.platform_fee],
      ['广告费', profit.advertising_cost],
      ['仓储费', profit.storage_cost],
      [`退货摊销（退货率 ${pct(profit.return_rate)}）`, profit.return_amortization],
      ['质保 / 售后费', profit.warranty_cost],
      [`税费（${pct(profit.tax_rate)}）`, profit.tax],
      [`汇损（${pct(profit.exchange_loss_rate)}）`, profit.exchange_loss]
    ];
    const body = rows.map(([label, val]) => `<tr class="sub"><td>${esc(label)}</td><td>${money(val)}</td></tr>`).join('');
    return `<div class="table-wrap"><table class="data-table profit-table">
      <thead><tr><th>项目</th><th class="align-right">金额（${cur}）</th></tr></thead>
      <tbody>
        ${body}
        <tr class="sub"><td>非广告成本合计</td><td>${money(profit.total_cost_before_ads)}</td></tr>
        <tr class="sub"><td>总成本（含广告）</td><td>${money(profit.total_cost_with_ads)}</td></tr>
        <tr class="total"><td>单件毛利（已扣广告费）</td><td>${money(profit.gross_profit)}</td></tr>
      </tbody>
    </table></div>`;
  }

  function detailPageHtml(detail, ds, rules) {
    const score = detail.latest_score;
    const marketLabel = ((state.meta && state.meta.marketplaces) || []).find((m) => m.code === detail.marketplace)?.label || detail.marketplace;
    const breadcrumb = `<div class="breadcrumb"><a href="#/products">产品库</a><span class="breadcrumb-sep">/</span><span>${esc(detail.sku)}</span></div>`;
    if (!score) {
      return `${breadcrumb}<div class="card"><div class="empty-state"><div class="empty-icon">${icon('target', 24)}</div><div class="empty-title">该产品还没有评分快照</div><div class="empty-text">点击下方按钮按当前规则计算利润、硬性门槛与八维评分。</div><div class="empty-actions"><button type="button" class="btn btn-primary" data-action="recalculate">${icon('refresh', 15)}立即计算</button></div></div></div>${reportsSectionHtml(detail, ds)}`;
    }
    const profit = score.profit || {};
    const dims = (score.calculation && score.calculation.dimensions) || [];
    const gates = score.hard_gates || [];
    const passedCount = gates.filter((g) => g.passed).length;
    const passedAll = !!score.hard_gate_passed;
    const thresholds = rules.decision_thresholds;
    const minMargin = rules.profit.minimum_net_margin;
    const targetMargin = rules.profit.target_net_margin;
    const bannerIcon = score.decision === 'reject' ? 'alertTriangle' : (score.decision === 'key_development' ? 'checkCircle' : 'info');
    const hero = `<div class="card detail-hero ${esc(score.decision)} fade-in">
      <div class="hero-top">
        <div style="min-width:0">
          <div class="hero-title-row">${decisionBadge(score.decision, score.decision_label)}<span class="badge ${passedAll ? 'badge-success' : 'badge-danger'}">${passedAll ? '硬性门槛全部通过' : '硬性门槛未通过 · 一票否决'}</span><span class="rule-version-chip">规则 v${esc(score.rules_version || rules.version || '')}</span></div>
          <h1 class="detail-title">${esc(detail.name)}</h1>
          <div class="detail-meta">
            <span class="meta-chip">SKU ${esc(detail.sku)}</span>
            <span class="meta-chip">${esc(detail.category)}</span>
            <span class="meta-chip">${esc(marketLabel)}</span>
            <span class="meta-chip">${esc(countryLabel(detail.country))} (${esc(detail.country)})</span>
            ${detail.supplier_name ? `<span class="meta-chip">${esc(detail.supplier_name)}</span>` : ''}
            <span class="meta-chip">${icon('clock', 12)} 更新于 ${fmtDateTime(detail.updated_at)}</span>
          </div>
        </div>
        <div class="hero-actions">
          <button type="button" class="btn btn-sm" data-action="recalculate">${icon('refresh', 15)}重新计算</button>
          <a class="btn btn-sm" href="/api/products/${detail.id}/export/excel">${icon('download', 15)}导出评分卡</a>
          <button type="button" class="btn btn-sm" data-action="edit-product">${icon('edit', 15)}编辑</button>
          <button type="button" class="btn btn-sm btn-danger" data-action="delete-product">${icon('trash', 15)}删除</button>
        </div>
      </div>
      <div class="decision-banner ${esc(score.decision)}">${icon(bannerIcon, 18)}<div><div class="decision-banner-title">决策：${esc(score.decision_label)} · 综合得分 ${scoreText(score.total_score)}</div><div class="decision-banner-text">${(score.reasons || []).map(esc).join(' ')}</div></div></div>
    </div>`;

    const kpis = `<div class="kpi-grid section-gap fade-in">
      <div class="kpi-card is-feature">
        <div class="kpi-top"><span class="kpi-label">综合得分</span><span class="kpi-icon">${icon('target', 17)}</span></div>
        <div class="kpi-value">${scoreText(score.total_score)}<span class="kpi-unit">/ 100</span></div>
        <div class="kpi-foot">重点开发 ≥ ${thresholds.key_development} · 小批量 ≥ ${thresholds.small_batch_test} · 观察 ≥ ${thresholds.watch}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-top"><span class="kpi-label">单件毛利</span><span class="kpi-icon">${icon('wallet', 17)}</span></div>
        <div class="kpi-value">${money(profit.gross_profit)}</div>
        <div class="kpi-foot">售价 ${money(profit.sell_price)} · 广告费 ${money(profit.advertising_cost)}/件</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-top"><span class="kpi-label">净利率</span><span class="kpi-icon sand">${icon('percent', 17)}</span></div>
        <div class="kpi-value">${pct(profit.net_margin)}</div>
        <div class="kpi-foot">最低要求 ${pct(minMargin)} · 目标 ${pct(targetMargin)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-top"><span class="kpi-label">保本 ACOS</span><span class="kpi-icon blue">${icon('shield', 17)}</span></div>
        <div class="kpi-value">${pct(profit.breakeven_acos)}</div>
        <div class="kpi-foot">扣除目标利润 ${money(profit.target_profit)} 后的可承受广告费率 · 当前 ${pct(profit.advertising_rate)}</div>
      </div>
    </div>`;

    const gatesCard = `<div class="card">
      <div class="card-head"><div><div class="card-title">${icon('shield', 17, 'title-icon')}硬性门槛检查</div><div class="card-sub">任一未通过即淘汰，总分不参与最终决策</div></div><span class="badge ${passedAll ? 'badge-success' : 'badge-danger'}">${passedCount} / ${gates.length} 通过</span></div>
      <div class="card-body"><div class="gate-list">${gates.map((g) => `<div class="gate-item ${g.passed ? '' : 'fail'}"><span class="gate-icon">${icon(g.passed ? 'check' : 'x', 14)}</span><div class="gate-copy"><div class="gate-name">${esc(g.name)}${g.passed ? '' : '<span class="badge badge-danger" style="height:20px;font-size:10.5px;padding:0 7px">一票否决</span>'}</div><div class="gate-reason">${esc(g.reason)}</div></div></div>`).join('')}</div></div>
    </div>`;

    const dimsCard = `<div class="card">
      <div class="card-head"><div><div class="card-title">${icon('chart', 17, 'title-icon')}八维加权评分</div><div class="card-sub">维度得分 0–100 · 权重合计 100%</div></div><span class="meta-chip">${dims.length} 个维度</span></div>
      <div class="card-body">
        <div class="dim-list">${dims.map((d) => {
          const n = Number(d.raw_score || 0);
          const cls = n >= 80 ? 'high' : (n >= 65 ? 'mid' : 'low');
          return `<div class="dim-row"><div class="dim-label"><span>${esc(d.name)}</span><em>${(Number(d.weight) * 100).toFixed(0)}%</em></div><div class="dim-track"><div class="dim-fill ${cls}" style="width:${Math.max(0, Math.min(100, n))}%"></div></div><div class="dim-values"><strong>${scoreText(d.raw_score)}</strong><span>加权 ${scoreText(d.weighted_score)}</span></div></div>`;
        }).join('')}</div>
        <div class="dim-total"><span class="dim-total-label">加权综合得分</span><span class="dim-total-value">${scoreText(score.total_score)}</span></div>
        <div class="dim-note">利润质量得分 = 净利率 ÷ 目标净利率 × 100（上限 100）；其余维度得分 = 专家评分 × 20。加权得分逐项四舍五入到 2 位小数后求和。</div>
      </div>
    </div>`;

    const profitCard = `<div class="card">
      <div class="card-head"><div><div class="card-title">${icon('wallet', 17, 'title-icon')}利润测算明细</div><div class="card-sub">单件经济模型 · ${esc(profit.currency || 'USD')} · 后端 Decimal 计算并保留到分</div></div><a class="link-arrow" href="/api/products/${detail.id}/export/excel">${icon('download', 14)}导出完整评分卡</a></div>
      <div class="card-body" style="padding-top:8px">
        ${profitTableHtml(profit)}
        <div class="profit-foot-note">净利率 = 单件毛利 ÷ 预计售价 = <strong>${pct(profit.net_margin)}</strong>；目标利润 = 预计售价 × ${pct(profit.target_net_margin)} = <strong>${money(profit.target_profit)}</strong>；可承受广告成本 = <strong>${money(profit.affordable_ad_cost)}</strong>；保本 ACOS = <strong>${pct(profit.breakeven_acos)}</strong>（已扣目标利润）。</div>
      </div>
    </div>`;

    const dimsSpec = `${Number(detail.package_length_cm || 0)} × ${Number(detail.package_width_cm || 0)} × ${Number(detail.package_height_cm || 0)} cm`;
    const profileCard = `<div class="card">
      <div class="card-head"><div><div class="card-title">${icon('fileText', 17, 'title-icon')}产品档案与评分输入</div><div class="card-sub">专家评分、需求证据与成本参数均来自产品档案</div></div><button type="button" class="btn btn-sm btn-ghost" data-action="edit-product">${icon('edit', 14)}编辑</button></div>
      <div class="card-body">
        <div class="profile-grid">
          <div class="profile-item"><div class="profile-label">供应商</div><div class="profile-value">${esc(detail.supplier_name || '—')}</div></div>
          <div class="profile-item"><div class="profile-label">MOQ</div><div class="profile-value">${esc(detail.moq)} 件</div></div>
          <div class="profile-item"><div class="profile-label">采购价 / 预计售价</div><div class="profile-value">${money(detail.purchase_price)} / ${money(detail.estimated_sell_price)}</div></div>
          <div class="profile-item"><div class="profile-label">重量 / 包装尺寸</div><div class="profile-value">${Number(detail.weight_kg || 0).toFixed(2)} kg · ${esc(dimsSpec)}</div></div>
          <div class="profile-item full"><div class="profile-label">参考链接</div><div class="profile-value">${detail.product_url ? `<a class="link" href="${esc(detail.product_url)}" target="_blank" rel="noopener noreferrer">${esc(detail.product_url)}</a>` : '—'}</div></div>
        </div>
        ${ratingPillsHtml(detail)}
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:12px">
          <span class="badge ${detail.demand_verified ? 'badge-success' : 'badge-danger'}" style="height:22px;font-size:11px">${detail.demand_verified ? '需求已验证' : '需求未验证'}</span>
          <span class="badge ${detail.platform_matched ? 'badge-success' : 'badge-danger'}" style="height:22px;font-size:11px">${detail.platform_matched ? '平台与模式匹配' : '平台与模式未确认'}</span>
          <span class="badge badge-neutral" style="height:22px;font-size:11px">创建于 ${fmtDateTime(detail.created_at)}</span>
        </div>
        <div class="notes-box">${detail.notes ? esc(detail.notes) : '<span class="muted">暂无备注</span>'}</div>
      </div>
    </div>`;

    const history = detail.score_history || [];
    const historyCard = `<div class="card section-gap">
      <div class="card-head"><div><div class="card-title">${icon('clock', 17, 'title-icon')}评分历史</div><div class="card-sub">每次保存或“重新计算”都会生成一条快照，历史记录不会被覆盖</div></div><span class="meta-chip">共 ${history.length} 条快照</span></div>
      <div class="card-body" style="padding-top:10px"><div class="history-list">${history.slice(0, 6).map((h, idx) => `<div class="history-item"><span class="history-id">#${h.id}</span><span class="history-time">${fmtDateTime(h.created_at)} ${idx === 0 ? '<span class="history-current-tag">当前</span>' : ''}</span><span class="history-badge">${decisionBadge(h.decision, h.decision_label)}</span><span class="history-mini">净利率 ${pct(h.net_margin)} · ACOS ${pct(h.breakeven_acos)}</span><span class="history-score">${scoreText(h.total_score)}</span></div>`).join('')}</div></div>
    </div>`;

    return `${breadcrumb}${hero}${kpis}
      <div class="two-col section-gap">${gatesCard}${dimsCard}</div>
      <div class="two-col wide-left section-gap">${profitCard}${profileCard}</div>
      ${reportsSectionHtml(detail, ds)}
      ${historyCard}`;
  }

  async function recalculateProduct(id) {
    const btn = document.querySelector('[data-action="recalculate"]');
    if (btn && btn.disabled) return;
    const original = btn ? btn.innerHTML : '';
    if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner"></span>计算中…'; }
    try {
      await api(`/api/products/${id}/recalculate`, { method: 'POST' });
      toast('已按当前规则重新计算，并生成新的评分快照', 'success');
      await route();
    } catch (err) {
      toast(err.message || '重新计算失败', 'error');
      const b = document.querySelector('[data-action="recalculate"]');
      if (b) { b.disabled = false; b.innerHTML = original; }
    }
  }

  function confirmDeleteProduct(product, ds) {
    const scoreCount = (product.score_history || []).length;
    const reportCount = (ds.reports || []).length;
    openModal(`<div class="modal modal-sm" role="dialog" aria-modal="true" aria-labelledby="delete-modal-title">
      <div class="modal-header"><div><div class="modal-eyebrow" style="color:var(--red)">危险操作</div><div class="modal-title" id="delete-modal-title">确认删除这个产品？</div></div><button type="button" class="modal-close" data-close-modal aria-label="关闭">${icon('x', 18)}</button></div>
      <div class="modal-body compact"><div class="confirm-body">删除后，该产品的 <strong>${scoreCount} 条评分快照</strong>与 <strong>${reportCount} 份 AI 报告</strong>会一并移除，且无法恢复。<div class="confirm-target">${esc(product.name)} · ${esc(product.sku)}</div><div class="confirm-warn">如果只是暂停评估，建议先保留；确认不再需要该产品及其历史记录后再删除。</div></div></div>
      <div class="modal-footer"><div class="modal-foot-info">${icon('alertTriangle', 15)}<span>此操作不可撤销</span></div><div class="modal-foot-actions"><button type="button" class="btn" data-close-modal>取消</button><button type="button" class="btn btn-danger-solid" id="confirm-delete-btn">${icon('trash', 15)}确认删除</button></div></div>
    </div>`);
    const btn = document.getElementById('confirm-delete-btn');
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner light"></span>删除中…';
      try {
        await api(`/api/products/${product.id}`, { method: 'DELETE' });
        closeModal();
        toast('产品及其评分历史、AI 报告已删除', 'success');
        await refreshShell();
        navigate('#/products');
      } catch (err) {
        btn.disabled = false;
        btn.innerHTML = `${icon('trash', 15)}确认删除`;
        toast(err.message || '删除失败', 'error');
      }
    });
  }

  async function renderDetail(view, seq, id) {
    const [rules] = await Promise.all([ensureRules(), ensureMeta()]);
    const [detail, reports, providers] = await Promise.all([
      api(`/api/products/${id}`),
      api(`/api/products/${id}/reports`),
      api('/api/ai/providers').catch(() => state.providers || [])
    ]);
    if (seq !== state.routeSeq) return;
    state.providers = providers || [];
    let selectedId = null;
    if (state.detailSelection && state.detailSelection.productId === id) {
      selectedId = state.detailSelection.reportId;
      if (!reports.some((r) => r.id === selectedId)) selectedId = null;
    }
    if (selectedId == null) {
      const firstSuccess = reports.find((r) => r.status === 'success');
      selectedId = firstSuccess ? firstSuccess.id : (reports[0] ? reports[0].id : null);
    }
    let selectedReport = null;
    if (selectedId != null) selectedReport = await api(`/api/reports/${selectedId}`).catch(() => null);
    if (seq !== state.routeSeq) return;
    const defProvider = pickDefaultProvider(providers);
    const ds = {
      productId: id,
      product: detail,
      reports,
      providers: providers || [],
      selectedReportId: selectedId,
      selectedReport,
      selectedProvider: defProvider ? defProvider.name : '',
      generating: false,
      reportLoading: false
    };
    state.detail = ds;
    state.detailSelection = selectedId != null ? { productId: id, reportId: selectedId } : null;
    view.innerHTML = detailPageHtml(detail, ds, rules);
    view.onclick = (e) => {
      const current = state.detail;
      if (!current) return;
      const actionEl = e.target.closest('[data-action]');
      if (actionEl) {
        const action = actionEl.dataset.action;
        if (action === 'edit-product') { openProductModal(current.productId); return; }
        if (action === 'delete-product') { confirmDeleteProduct(current.product, current); return; }
        if (action === 'recalculate') { recalculateProduct(current.productId); return; }
        if (action === 'generate-report' || action === 'retry-report') { generateReport(); return; }
        if (action === 'select-report') { selectReport(Number(actionEl.dataset.reportId)); return; }
        if (action === 'copy-report') {
          const md = current.selectedReport && current.selectedReport.report_markdown;
          if (!md) { toast('没有可复制的报告正文', 'error'); return; }
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(md).then(() => toast('报告正文已复制到剪贴板', 'success')).catch(() => toast('复制失败，请使用“下载 Markdown”', 'error'));
          } else { toast('当前浏览器不支持剪贴板，请使用“下载 Markdown”', 'info'); }
        }
      }
    };
    view.onchange = (e) => {
      if (e.target.id === 'report-provider-select' && state.detail) {
        state.detail.selectedProvider = e.target.value;
        // 重新渲染报告区：切换引擎后按钮可用状态、提示与选项标题一起更新
        refreshReportsSection();
      }
    };
  }

  /* ---------- Markdown 渲染（报告专用，全部转义，安全渲染） ---------- */
  function renderMarkdown(md) {
    const lines = String(md || '').replace(/\r\n?/g, '\n').split('\n');
    const out = [];
    let i = 0;
    const inline = (text) => {
      let s = esc(text);
      s = s.replace(/`([^`\n]+)`/g, '<code>$1</code>');
      s = s.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
      s = s.replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>');
      return s;
    };
    const splitRow = (line) => line.trim().replace(/^\|/, '').replace(/\|$/, '').split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, '|'));
    const isTableSep = (line) => /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$/.test(line || '');
    const alignOf = (cell) => {
      const c = cell.trim();
      if (c.startsWith(':') && c.endsWith(':')) return 'center';
      if (c.endsWith(':')) return 'right';
      return '';
    };
    const alignAttr = (a) => a ? ` style="text-align:${a}"` : '';

    while (i < lines.length) {
      const line = lines[i];
      if (/^\s*$/.test(line)) { i++; continue; }
      if (/^\s*---+\s*$/.test(line)) { out.push('<hr>'); i++; continue; }

      let m = line.match(/^(#{1,4})\s+(.*)$/);
      if (m) {
        const level = Math.min(3, m[1].length);
        out.push(`<h${level}>${inline(m[2].trim())}</h${level}>`);
        i++;
        continue;
      }

      if (line.includes('|') && i + 1 < lines.length && isTableSep(lines[i + 1])) {
        const headers = splitRow(line);
        const aligns = splitRow(lines[i + 1]).map(alignOf);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].trim() !== '' && lines[i].includes('|') && !/^\s*>/.test(lines[i])) {
          if (!isTableSep(lines[i])) rows.push(splitRow(lines[i]));
          i++;
        }
        const headHtml = headers.map((h, idx) => `<th${alignAttr(aligns[idx] || '')}>${inline(h)}</th>`).join('');
        const bodyHtml = rows.map((cells) => `<tr>${headers.map((_, idx) => `<td${alignAttr(aligns[idx] || '')}>${inline(cells[idx] || '')}</td>`).join('')}</tr>`).join('');
        out.push(`<div class="md-table-wrap"><table><thead><tr>${headHtml}</tr></thead><tbody>${bodyHtml}</tbody></table></div>`);
        continue;
      }

      if (/^\s*>/.test(line)) {
        const buf = [];
        while (i < lines.length && /^\s*>/.test(lines[i])) {
          buf.push(lines[i].replace(/^\s*>\s?/, ''));
          i++;
        }
        while (buf.length && buf[0].trim() === '') buf.shift();
        while (buf.length && buf[buf.length - 1].trim() === '') buf.pop();
        out.push(`<blockquote><p>${buf.map((l) => l.trim() === '' ? '' : inline(l.trim())).join('<br>')}</p></blockquote>`);
        continue;
      }

      if (/^\s*[-*]\s+\[[ xX]\]\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*[-*]\s+\[[ xX]\]\s+/.test(lines[i])) {
          const tm = lines[i].match(/^\s*[-*]\s+\[([ xX])\]\s+(.*)$/);
          items.push({ checked: tm[1].toLowerCase() === 'x', text: tm[2] });
          i++;
        }
        out.push(`<ul class="md-tasklist">${items.map((it) => `<li class="md-check"><span class="md-check-box ${it.checked ? 'checked' : ''}">${it.checked ? icon('check', 11) : ''}</span><span>${inline(it.text)}</span></li>`).join('')}</ul>`);
        continue;
      }

      if (/^\s*\d+\.\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*\d+\.\s+/, ''));
          i++;
        }
        out.push(`<ol>${items.map((it) => `<li>${inline(it)}</li>`).join('')}</ol>`);
        continue;
      }

      if (/^\s*[-*]\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*[-*]\s+/.test(lines[i]) && !/^\s*[-*]\s+\[[ xX]\]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*]\s+/, ''));
          i++;
        }
        out.push(`<ul>${items.map((it) => `<li>${inline(it)}</li>`).join('')}</ul>`);
        continue;
      }

      // 普通段落：收集到空行或下一个块级元素前
      const para = [];
      while (i < lines.length && lines[i].trim() !== '' && !/^(#{1,4})\s+/.test(lines[i]) && !/^\s*>/.test(lines[i]) && !/^\s*---+\s*$/.test(lines[i]) && !/^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
        if (lines[i].includes('|') && i + 1 < lines.length && isTableSep(lines[i + 1])) break;
        para.push(lines[i].trim());
        i++;
      }
      if (para.length) out.push(`<p>${inline(para.join(' '))}</p>`);
      else { // 安全兜底：避免在某行上死循环
        out.push(`<p>${inline(lines[i].trim())}</p>`);
        i++;
      }
    }
    return out.join('\n');
  }

  /* ============================================================
     Excel 导入
     ============================================================ */
  function importStepsHtml() {
    const s = state.importState || {};
    const stepCls = (idx) => {
      if (s.result) return 'done';
      if (idx === 1) return (s.file || s.preview || s.busy || s.error) ? 'done' : 'active';
      if (idx === 2) return s.busy ? 'active' : (s.preview ? 'done' : (s.error ? 'active' : ''));
      if (idx === 3) return s.preview ? 'active' : '';
      return '';
    };
    const step = (idx, label) => {
      const cls = stepCls(idx);
      return `<span class="step ${cls}"><span class="step-n">${cls === 'done' ? icon('check', 12) : idx}</span>${label}</span>`;
    };
    return `<div class="steps-row" id="import-steps">${step(1, '准备文件')}<span class="step-sep"></span>${step(2, '上传校验')}<span class="step-sep"></span>${step(3, '确认导入')}</div>`;
  }

  function dropzoneHtml() {
    const s = state.importState || {};
    let cls = 'dropzone';
    let body = '';
    if (s.busy) {
      cls += ' busy';
      body = `<div class="dz-icon"><span class="spinner" style="width:24px;height:24px"></span></div><div class="dz-title">正在校验文件…</div><div class="dz-text">正在读取「${esc(s.file ? s.file.name : '')}」，逐行检查必填项、数值、评分与重复 SKU。</div>`;
    } else if (s.preview) {
      body = `<div class="dz-icon">${icon('fileSpreadsheet', 24)}</div><div class="dz-title">${esc(s.file ? s.file.name : s.preview.filename)}</div><div class="dz-text">校验完成：可导入 ${s.preview.valid_rows} 条，错误 ${s.preview.error_rows} 条。确认导入前不会写入产品库。</div><div class="dz-actions"><button type="button" class="btn btn-sm" data-action="pick-file">${icon('upload', 14)}重新选择文件</button></div>`;
    } else if (s.error && s.file) {
      cls += ' has-file';
      body = `<div class="dz-icon" style="background:var(--red-soft);color:var(--red-ink)">${icon('alertTriangle', 24)}</div><div class="dz-title">${esc(s.file.name)}</div><div class="dz-text">文件校验未通过，请查看下方提示，或更换文件后重试。</div><div class="dz-actions"><button type="button" class="btn btn-sm" data-action="pick-file">${icon('upload', 14)}重新选择文件</button></div>`;
    } else {
      body = `<div class="dz-icon">${icon('uploadCloud', 24)}</div><div class="dz-title">拖拽 Excel / CSV 到此处，或点击选择文件</div><div class="dz-text">支持 .xlsx、.xlsm、.csv，单次最多 1000 行、文件不超过 8MB。系统会先校验并展示预览与错误行，不会直接写入。</div><div class="dz-actions"><button type="button" class="btn btn-sm btn-primary" data-action="pick-file">${icon('upload', 14)}选择文件</button></div>`;
    }
    return `<div class="${cls}" id="import-dropzone" role="button" tabindex="0" aria-label="上传导入文件"><input type="file" id="import-file-input" class="sr-only" accept=".xlsx,.xlsm,.csv">${body}</div>`;
  }

  function errorsPanelHtml(errors, errorRows) {
    if (!errors || !errors.length) return '';
    return `<div class="error-panel">
      <div class="error-panel-head"><span>${icon('alertTriangle', 14)} 错误行 ${errorRows} 条 · 共 ${errors.length} 条错误（不会写入产品库）</span><span>修正后可重新上传</span></div>
      <div class="table-wrap"><table class="data-table"><thead><tr><th>Excel 行号</th><th>SKU</th><th>字段</th><th>错误原因</th></tr></thead><tbody>${errors.map((e) => `<tr><td class="num nowrap">第 ${e.row} 行</td><td>${esc(e.sku || '—')}</td><td class="nowrap">${esc(e.field || '—')}</td><td>${esc(e.message || '')}</td></tr>`).join('')}</tbody></table></div>
    </div>`;
  }

  function previewCardHtml(preview) {
    const s = state.importState || {};
    const commitDisabled = preview.valid_rows <= 0 || s.committing;
    const commitLabel = s.committing ? `<span class="spinner light"></span>正在导入…` : `${icon('check', 16)}确认导入 ${preview.valid_rows} 条有效数据`;
    const previewRows = preview.preview || [];
    const previewTable = previewRows.length ? `<div class="table-wrap embedded-table" style="margin-top:14px;border:1px solid var(--line-soft);border-radius:10px">
      <table class="data-table"><thead><tr><th>行号</th><th>SKU / 产品</th><th>平台</th><th class="align-right">预计售价</th><th class="align-right">单件毛利</th><th class="align-right">净利率</th><th class="align-right">综合得分</th><th>结论</th></tr></thead>
      <tbody>${previewRows.map((p) => `<tr><td class="num nowrap">第 ${p.row} 行</td><td><div class="product-name" style="max-width:280px">${esc(p.name)}</div><div class="cell-sub">${esc(p.sku)} · ${esc(p.category)}</div></td><td class="nowrap">${esc(p.marketplace_label)}</td><td class="align-right money-main">${money(p.estimated_sell_price)}</td><td class="align-right money-main">${money(p.net_profit)}</td><td class="align-right money-main">${pct(p.net_margin)}</td><td class="align-right money-main">${scoreText(p.total_score)}</td><td>${decisionBadge(p.decision, p.decision_label)}${p.hard_gate_passed === false ? '<span class="cell-sub text-danger">门槛未通过</span>' : ''}</td></tr>`).join('')}</tbody></table>
    </div>${preview.valid_rows > previewRows.length ? `<div class="preview-note">仅预览前 ${previewRows.length} 条有效数据；确认后将导入全部 ${preview.valid_rows} 条有效数据。</div>` : ''}` : '';
    const alertHtml = preview.valid_rows > 0
      ? `<div class="inline-alert ${preview.error_rows > 0 ? 'warning' : 'info'}" style="margin-top:14px">${icon(preview.error_rows > 0 ? 'alertTriangle' : 'info', 16)}<div>${preview.error_rows > 0 ? `存在 ${preview.error_rows} 行错误：确认后仅导入 ${preview.valid_rows} 条有效数据，错误行不会写入产品库。也可以修正文件后重新上传。` : '全部数据行通过校验，可以确认导入；导入后会自动生成利润测算、门槛判定与八维评分。'}</div></div>`
      : `<div class="inline-alert error" style="margin-top:14px">${icon('alertTriangle', 16)}<div>没有可导入的有效数据，请按下方错误明细修正文件后重新上传。</div></div>`;
    return `<div class="card section-gap fade-in">
      <div class="card-head"><div><div class="card-title">${icon('scan', 18, 'title-icon')}校验预览</div><div class="card-sub">文件：${esc(preview.filename)} · 尚未写入产品库</div></div><span class="badge ${preview.error_rows > 0 ? 'badge-warning' : 'badge-success'}">${preview.error_rows > 0 ? '存在错误行' : '全部通过校验'}</span></div>
      <div class="card-body">
        <div class="summary-stats" style="margin-top:0">
          <div class="summary-stat"><div class="summary-label">数据总行数</div><div class="summary-num">${preview.total_rows}</div></div>
          <div class="summary-stat"><div class="summary-label">可导入有效行</div><div class="summary-num ok">${preview.valid_rows}</div></div>
          <div class="summary-stat"><div class="summary-label">错误行（跳过）</div><div class="summary-num ${preview.error_rows > 0 ? 'bad' : ''}">${preview.error_rows}</div></div>
          <div class="summary-stat"><div class="summary-label">错误明细条数</div><div class="summary-num ${(preview.errors || []).length ? 'warn' : ''}">${(preview.errors || []).length}</div></div>
        </div>
        ${alertHtml}
        <div style="display:flex;gap:9px;flex-wrap:wrap;margin-top:14px">
          <button type="button" class="btn btn-primary" data-action="commit-import" ${commitDisabled ? 'disabled' : ''}>${commitLabel}</button>
          <button type="button" class="btn" data-action="pick-file" ${s.committing ? 'disabled' : ''}>${icon('upload', 15)}重新选择文件</button>
        </div>
        ${previewTable}
        ${errorsPanelHtml(preview.errors, preview.error_rows)}
      </div>
    </div>`;
  }

  function resultCardHtml(res) {
    const cls = res.status === 'completed' ? 'success' : (res.status === 'partial' ? 'warning' : 'failed');
    const title = res.status === 'completed' ? '导入完成' : (res.status === 'partial' ? '部分导入完成' : '导入未完成');
    const badgeCls = res.status === 'completed' ? 'success' : (res.status === 'partial' ? 'warning' : 'danger');
    const badgeLabel = res.status === 'completed' ? '全部导入' : (res.status === 'partial' ? '部分导入' : '导入失败');
    const ic = res.status === 'completed' ? 'checkCircle' : (res.status === 'partial' ? 'alertCircle' : 'xCircle');
    let msg;
    if (res.status === 'completed') msg = `共 ${res.total_rows} 行有效数据已全部写入产品库，并自动生成利润测算、硬性门槛与八维评分。`;
    else if (res.status === 'partial') msg = `成功导入 ${res.imported_rows} 条有效数据，跳过 ${res.error_rows} 行错误数据；批次 #${res.batch_id} 已记录，错误明细见下方。`;
    else msg = `没有数据被导入：${res.error_rows} 行数据存在错误，请按下方错误明细修正后重新上传。`;
    return `<div class="card section-gap fade-in">
      <div class="card-head"><div><div class="card-title">${icon('fileSpreadsheet', 18, 'title-icon')}导入结果</div><div class="card-sub">文件：${esc(res.filename)} · 批次 #${res.batch_id != null ? res.batch_id : '—'}</div></div><span class="badge badge-${badgeCls}">${badgeLabel}</span></div>
      <div class="card-body">
        <div class="result-banner ${cls}">
          <div class="result-banner-icon">${icon(ic, 18)}</div>
          <div style="flex:1;min-width:0"><div class="result-banner-title">${title}</div><div class="result-banner-text">${msg}</div>
            <div class="result-banner-actions">${res.imported_rows > 0 ? `<a class="btn btn-sm btn-primary" href="#/products">查看产品库 ${icon('arrowRight', 14)}</a>` : ''}<button type="button" class="btn btn-sm" data-action="dismiss-result">${icon('upload', 14)}继续导入其他文件</button></div>
          </div>
        </div>
        <div class="summary-stats">
          <div class="summary-stat"><div class="summary-label">文件数据行</div><div class="summary-num">${res.total_rows}</div></div>
          <div class="summary-stat"><div class="summary-label">导入成功</div><div class="summary-num ok">${res.imported_rows}</div></div>
          <div class="summary-stat"><div class="summary-label">跳过错误行</div><div class="summary-num ${res.error_rows > 0 ? 'bad' : ''}">${res.error_rows}</div></div>
          <div class="summary-stat"><div class="summary-label">错误明细条数</div><div class="summary-num ${(res.errors || []).length ? 'warn' : ''}">${(res.errors || []).length}</div></div>
        </div>
        ${errorsPanelHtml(res.errors, res.error_rows)}
      </div>
    </div>`;
  }

  function importResultHtml() {
    const s = state.importState;
    if (!s) return '';
    if (s.error) {
      return `<div class="card section-gap fade-in"><div class="card-body"><div class="inline-alert error" style="margin-top:0">${icon('alertTriangle', 17)}<div><strong>无法完成校验</strong><br>${esc(s.error)}</div></div></div></div>`;
    }
    if (s.preview) return previewCardHtml(s.preview);
    if (s.result) return resultCardHtml(s.result);
    return '';
  }

  function batchesHtml() {
    const list = (state.importState && state.importState.batches) || [];
    if (!list.length) return `<div class="empty-state" style="padding:22px 10px 8px"><div class="empty-text">还没有导入记录。上传并确认第一个 Excel 后，这里会显示批次结果与错误明细。</div></div>`;
    return `<div class="batch-list">${list.map((b) => {
      const badgeCls = b.status === 'completed' ? 'success' : (b.status === 'partial' ? 'warning' : 'danger');
      const label = b.status === 'completed' ? '全部导入' : (b.status === 'partial' ? '部分导入' : '导入失败');
      const errors = b.errors || [];
      return `<div class="batch-item">
        <div class="batch-top">
          <div class="batch-file"><div class="batch-file-icon">${icon('fileSpreadsheet', 15)}</div><div style="min-width:0"><div class="batch-name">${esc(b.filename)}</div><div class="batch-meta">#${b.id} · ${fmtDateTime(b.created_at)} · ${esc(String(b.file_type || '').toUpperCase())}</div></div></div>
          <div class="batch-stats"><span class="badge badge-${badgeCls}" style="height:22px;font-size:11px">${label}</span><span>共 ${b.total_rows} 行 · 导入 ${b.imported_rows} · 错误 ${b.error_rows}</span></div>
        </div>
        ${errors.length ? `<details class="batch-details"><summary>查看 ${errors.length} 条错误明细</summary><div class="batch-errors">${errors.map((e) => `<div>第 ${e.row} 行 · ${esc(e.sku || '—')} · ${esc(e.field || '—')}：${esc(e.message || '')}</div>`).join('')}</div></details>` : ''}
      </div>`;
    }).join('')}</div>`;
  }

  function syncImportUI() {
    const s = state.importState;
    if (!s) return;
    const steps = document.getElementById('import-steps');
    if (steps) steps.outerHTML = importStepsHtml();
    const dz = document.getElementById('import-dropzone-wrap');
    if (dz) dz.innerHTML = dropzoneHtml();
    const ra = document.getElementById('import-result-area');
    if (ra) ra.innerHTML = importResultHtml();
    const rb = document.getElementById('import-batches');
    if (rb) rb.innerHTML = batchesHtml();
  }

  function importPageHtml() {
    const cats = (state.meta && state.meta.marketplaces) || [];
    void cats;
    return `${pageHead({
      eyebrow: 'DATA INTAKE',
      title: 'Excel 导入',
      sub: '从表格到选品结论：先校验、再预览、后确认。错误行会精确到 Excel 行号与字段，有效行导入后自动完成利润测算和评分。',
      actions: `<a class="btn btn-primary" href="/api/import/template">${icon('download', 16)}下载导入模板</a>`
    })}
    ${importStepsHtml()}
    <div class="import-grid fade-in">
      <div class="card">
        <div class="card-head"><div><div class="card-title">${icon('uploadCloud', 17, 'title-icon')}上传导入文件</div><div class="card-sub">先校验预览，确认后才会写入产品库</div></div><span class="rule-version-chip">.xlsx / .xlsm / .csv</span></div>
        <div class="card-body"><div id="import-dropzone-wrap">${dropzoneHtml()}</div></div>
      </div>
      <div class="card template-card">
        <div class="card-head"><div><div class="card-title">${icon('fileSpreadsheet', 17, 'title-icon')}导入模板与填写规则</div><div class="card-sub">模板包含“导入数据”和“填写说明”两个工作表</div></div></div>
        <div class="card-body" style="display:flex;flex-direction:column;flex:1">
          <div class="template-points">
            <div class="template-point">${icon('checkCircle', 15)}<span>模板内置 <strong>6 条示例数据</strong>，覆盖重点开发、小批量测试、观察、淘汰四种结论，可直接导入体验。</span></div>
            <div class="template-point">${icon('checkCircle', 15)}<span>金额列填数字；比率列按百分比数值填写（15 表示 15%，0.6 表示 0.6%）；评分列填 1–5 整数。</span></div>
            <div class="template-point">${icon('checkCircle', 15)}<span>先校验预览：展示可导入行、错误行与导入后的预计评分，确认后仅写入有效行。</span></div>
            <div class="template-point">${icon('checkCircle', 15)}<span>SKU 不区分大小写且唯一；与产品库重复、文件内重复、缺必填列都会给出明确提示。</span></div>
          </div>
          <div class="template-actions">
            <a class="btn btn-primary" href="/api/import/template">${icon('download', 16)}下载模板（含示例）</a>
            <button type="button" class="btn" data-action="pick-file">${icon('upload', 15)}选择本地文件</button>
          </div>
          <div class="preview-note">也可以把模板中的示例行删除，填入自己的产品；建议使用 WPS 或 Microsoft Excel 打开模板。</div>
        </div>
      </div>
    </div>
    <div id="import-result-area">${importResultHtml()}</div>
    <div class="card section-gap fade-in">
      <div class="card-head"><div><div class="card-title">${icon('clock', 17, 'title-icon')}导入记录</div><div class="card-sub">保留最近 20 个导入批次，错误明细一并存档</div></div></div>
      <div class="card-body" id="import-batches">${batchesHtml()}</div>
    </div>`;
  }

  function openFilePicker() {
    const s = state.importState;
    if (!s || s.busy || s.committing) return;
    const input = document.getElementById('import-file-input');
    if (input) input.click();
  }

  async function handleImportFile(file, view) {
    const s = state.importState;
    if (!s || !file || s.busy || s.committing) return;
    const name = file.name || '';
    const ext = name.toLowerCase().includes('.') ? name.toLowerCase().split('.').pop() : '';
    let localError = '';
    if (!['xlsx', 'xlsm', 'csv'].includes(ext)) localError = '仅支持 .xlsx、.xlsm 或 .csv 文件；旧版 .xls 请先另存为 .xlsx。';
    else if (file.size > 8 * 1024 * 1024) localError = '文件超过 8MB 限制，请拆分后上传。';
    else if (file.size === 0) localError = '文件内容为空，请重新选择。';
    if (localError) {
      s.file = file; s.preview = null; s.result = null; s.error = localError; s.busy = false;
      syncImportUI();
      return;
    }
    const runSeq = ++s.runSeq;
    s.file = file; s.preview = null; s.result = null; s.error = null; s.busy = true;
    syncImportUI();
    const fd = new FormData();
    fd.append('file', file, name);
    try {
      const res = await api('/api/import/preview', { method: 'POST', body: fd });
      if (state.importState !== s || s.runSeq !== runSeq || !document.getElementById('import-dropzone-wrap')) return;
      s.preview = res;
      s.busy = false;
      syncImportUI();
    } catch (err) {
      if (state.importState !== s || s.runSeq !== runSeq) return;
      s.busy = false;
      s.preview = null;
      s.error = err.message || '文件校验失败';
      syncImportUI();
    }
  }

  async function commitImport() {
    const s = state.importState;
    if (!s || !s.file || !s.preview || s.busy || s.committing || s.preview.valid_rows <= 0) return;
    s.committing = true;
    syncImportUI();
    const fd = new FormData();
    fd.append('file', s.file, s.file.name);
    try {
      const res = await api('/api/import/commit', { method: 'POST', body: fd });
      if (state.importState !== s) return;
      s.result = res; s.preview = null; s.file = null; s.error = null;
      s.committing = false; s.busy = false;
      syncImportUI();
      const t = res.status === 'completed' ? `导入完成：${res.imported_rows} 条产品已入库` : (res.status === 'partial' ? `部分导入完成：成功 ${res.imported_rows} 条，跳过 ${res.error_rows} 行` : '导入未完成，请查看错误明细');
      toast(t, res.status === 'completed' ? 'success' : (res.status === 'partial' ? 'info' : 'error'), 4800);
      await Promise.all([refreshShell(), loadImportBatches()]);
      syncImportUI();
    } catch (err) {
      if (state.importState !== s) return;
      s.committing = false;
      toast(err.message || '导入失败', 'error', 5000);
      syncImportUI();
    }
  }

  async function loadImportBatches() {
    const s = state.importState;
    try {
      const batches = await api('/api/import/batches');
      if (state.importState === s) {
        s.batches = batches;
        const el = document.getElementById('import-batches');
        if (el) el.innerHTML = batchesHtml();
      }
    } catch (err) { /* 忽略批次刷新失败，不打断主流程 */ }
  }

  async function renderImport(view, seq) {
    await ensureMeta();
    let batches = [];
    try { batches = await api('/api/import/batches'); } catch (err) { batches = []; }
    if (seq !== state.routeSeq) return;
    state.importState = { file: null, preview: null, result: null, error: null, busy: false, committing: false, batches, runSeq: 0 };
    view.innerHTML = importPageHtml();

    view.onclick = (e) => {
      if (e.target && e.target.id === 'import-file-input') return;
      const pick = e.target.closest('[data-action="pick-file"]');
      if (pick) { openFilePicker(); return; }
      const commit = e.target.closest('[data-action="commit-import"]');
      if (commit) { commitImport(); return; }
      const dismiss = e.target.closest('[data-action="dismiss-result"]');
      if (dismiss) {
        if (state.importState) { state.importState.result = null; state.importState.error = null; syncImportUI(); }
        return;
      }
      const dz = e.target.closest('#import-dropzone');
      if (dz) openFilePicker();
    };
    view.onchange = (e) => {
      if (e.target && e.target.id === 'import-file-input') {
        const file = e.target.files && e.target.files[0];
        e.target.value = '';
        if (file) handleImportFile(file, view);
      }
    };
    view.ondragover = (e) => {
      const dz = e.target.closest && e.target.closest('#import-dropzone');
      if (dz) { e.preventDefault(); dz.classList.add('dragover'); }
    };
    view.ondragenter = view.ondragover;
    view.ondragleave = (e) => {
      const dz = e.target.closest && e.target.closest('#import-dropzone');
      if (dz && !(e.relatedTarget && dz.contains(e.relatedTarget))) dz.classList.remove('dragover');
    };
    view.ondrop = (e) => {
      const dz = e.target.closest && e.target.closest('#import-dropzone');
      if (!dz) return;
      e.preventDefault();
      dz.classList.remove('dragover');
      const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (file) handleImportFile(file, view);
    };
    view.onkeydown = (e) => {
      if (e.target && e.target.id === 'import-dropzone' && (e.key === 'Enter' || e.key === ' ')) {
        e.preventDefault();
        openFilePicker();
      }
    };
  }

  /* ============================================================
     规则中心
     ============================================================ */
  async function renderRules(view, seq) {
    const [rules, providers] = await Promise.all([
      ensureRules(),
      api('/api/ai/providers').catch(() => state.providers || [])
    ]);
    if (seq !== state.routeSeq) return;
    state.providers = providers || [];
    const watch = Number(rules.decision_thresholds.watch);
    const sb = Number(rules.decision_thresholds.small_batch_test);
    const kd = Number(rules.decision_thresholds.key_development);
    const minMargin = rules.profit.minimum_net_margin;
    const targetMargin = rules.profit.target_net_margin;
    const weights = rules.weights;
    const weightSum = Object.values(weights).reduce((a, b) => a + Number(b), 0);
    const maxWeight = Math.max(...Object.values(weights).map(Number));
    const gateMin = rules.ratings.gate_min;

    const head = pageHead({
      eyebrow: 'RULES',
      title: '规则中心',
      sub: `规则来自 <code>rules/selection_rules.json</code>（版本 v${esc(rules.version)}）。修改配置并重启服务后生效；历史评分快照保留当时的规则版本与结果，不会被覆盖。`,
      actions: `<a class="btn" href="/api/rules" target="_blank" rel="noopener">${icon('fileText', 16)}查看规则 JSON</a>`
    });

    const overview = `<div class="rule-overview section-gap fade-in">
      <div class="card rule-stat"><div class="rule-stat-label">规则版本</div><div class="rule-stat-value">v${esc(rules.version)}</div><div class="rule-stat-sub">${DIMENSIONS.length} 个评分维度 · ${(rules.hard_gates || []).length} 项硬性门槛</div></div>
      <div class="card rule-stat"><div class="rule-stat-label">权重合计</div><div class="rule-stat-value">${Math.round(weightSum * 100)}%</div><div class="rule-stat-sub">需求强度权重最高（${pct(weights.demand, 0)}），增长潜力最低（${pct(weights.growth, 0)}）</div></div>
      <div class="card rule-stat"><div class="rule-stat-label">最低净利率</div><div class="rule-stat-value">${pct(minMargin)}</div><div class="rule-stat-sub">利润硬性门槛：净利率低于该值即淘汰</div></div>
      <div class="card rule-stat"><div class="rule-stat-label">目标净利率</div><div class="rule-stat-value">${pct(targetMargin)}</div><div class="rule-stat-sub">用于计算利润质量得分与保本 ACOS（扣目标利润）</div></div>
    </div>`;

    const weightsCard = `<div class="card">
      <div class="card-head"><div><div class="card-title">${icon('layers', 17, 'title-icon')}八维权重</div><div class="card-sub">总分 = Σ（维度得分 × 权重）；权重合计 ${Math.round(weightSum * 100)}%</div></div></div>
      <div class="card-body"><div class="weight-list">${DIMENSIONS.map((d) => {
        const w = Number(weights[d.key] || 0);
        return `<div class="weight-row"><span class="weight-name">${d.label}</span><div class="weight-bar"><div class="weight-fill" style="width:${Math.max(6, Math.round((w / maxWeight) * 100))}%"></div></div><span class="weight-val">${pct(w, 0)}</span></div>`;
      }).join('')}</div>
      <div class="dim-note" style="margin-top:16px">维度得分：需求、竞争、供应链、物流、合规、售后、增长 = 专家评分（1–5）× 20；利润质量 = 净利率 ÷ 目标净利率 × 100，按 0–100 截断。加权得分逐项四舍五入到 2 位小数后求和。</div></div>
    </div>`;

    const thresholdCard = `<div class="card">
      <div class="card-head"><div><div class="card-title">${icon('target', 17, 'title-icon')}决策阈值</div><div class="card-sub">先看硬性门槛，再看总分区间；硬性门槛未通过时直接淘汰</div></div></div>
      <div class="card-body">
        <div class="threshold-bar" aria-label="决策阈值区间">
          <div class="threshold-segment reject" style="width:${watch}%">淘汰</div>
          <div class="threshold-segment watch" style="width:${sb - watch}%">观察</div>
          <div class="threshold-segment small" style="width:${kd - sb}%">小批量</div>
          <div class="threshold-segment key" style="width:${100 - kd}%">重点开发</div>
        </div>
        <div class="threshold-scale"><span>0</span><span>${watch}</span><span>${sb}</span><span>${kd}</span><span>100</span></div>
        <div class="threshold-legend">
          <div class="threshold-legend-item"><span class="legend-swatch" style="background:#b45353"></span><span><strong>淘汰</strong>：任一硬性门槛未通过，或总分 &lt; ${watch}</span></div>
          <div class="threshold-legend-item"><span class="legend-swatch" style="background:#c28a3e"></span><span><strong>观察</strong>：门槛全部通过且 ${watch} ≤ 总分 &lt; ${sb}</span></div>
          <div class="threshold-legend-item"><span class="legend-swatch" style="background:#4b7aa8"></span><span><strong>小批量测试</strong>：门槛全部通过且 ${sb} ≤ 总分 &lt; ${kd}</span></div>
          <div class="threshold-legend-item"><span class="legend-swatch" style="background:#2f7a55"></span><span><strong>重点开发</strong>：门槛全部通过且总分 ≥ ${kd}</span></div>
        </div>
        <div class="profit-foot-note" style="margin-top:16px">硬性门槛优先于一票否决：即使总分达到 90 分，只要任一硬性门槛未通过，决策仍为“淘汰”，并在报告中列明未通过项。</div>
      </div>
    </div>`;

    const gatesCard = `<div class="card section-gap">
      <div class="card-head"><div><div class="card-title">${icon('shield', 17, 'title-icon')}硬性门槛（一票否决项）</div><div class="card-sub">共 ${(rules.hard_gates || []).length} 项；除利润项由系统自动测算外，其余需专家评分达到 ${gateMin} 分或明确勾选确认</div></div><span class="meta-chip">任一未通过 → 淘汰</span></div>
      <div class="card-body"><div class="gate-grid">${(rules.hard_gates || []).map((g, idx) => `<div class="gate-card">
        <div class="gate-card-top"><span class="gate-code">${String(idx + 1).padStart(2, '0')}</span><span class="gate-title">${esc(g.name)}</span></div>
        <div class="gate-desc">${esc(g.description || '')}</div>
        <div class="gate-cond">触发条件：${esc(gateCondition(g.code, rules))}</div>
      </div>`).join('')}</div></div>
    </div>`;

    const formulasCard = `<div class="card">
      <div class="card-head"><div><div class="card-title">${icon('wallet', 17, 'title-icon')}利润测算口径</div><div class="card-sub">先确定性计算，后 AI 解释；所有金额使用 Decimal，保留到分</div></div></div>
      <div class="card-body"><div class="formula-list">
        <div class="formula-item"><span class="formula-no">01</span><span>单件毛利 = 预计售价 − 采购成本 − 头程运费 − 尾程运费 − 平台佣金 − 广告费 − 仓储费 − 退货摊销 − 质保售后费 − 税费 − 汇损</span></div>
        <div class="formula-item"><span class="formula-no">02</span><span>平台佣金 = 预计售价 × 平台佣金率；税费 = 预计售价 × 税费率；汇损 = 预计售价 × 汇损率</span></div>
        <div class="formula-item"><span class="formula-no">03</span><span>退货摊销 = 退货率 ×（采购成本 + 头程运费 + 尾程运费 + 退货处理费）</span></div>
        <div class="formula-item"><span class="formula-no">04</span><span>净利率 = 单件毛利 ÷ 预计售价；最低要求 ${pct(minMargin)}，目标 ${pct(targetMargin)}</span></div>
        <div class="formula-item"><span class="formula-no">05</span><span>目标利润 = 预计售价 × 目标净利率；可承受广告成本 = 预计售价 − 非广告成本 − 目标利润</span></div>
        <div class="formula-item"><span class="formula-no">06</span><span>保本 ACOS = 可承受广告成本 ÷ 预计售价（已扣目标利润；当前广告费率超过该值说明未达到目标净利率）</span></div>
      </div>
      <div class="profit-foot-note">示例：净利率 20.44%、目标净利率 25%、当前广告费率 8.24% 时，保本 ACOS 约为 3.67%，说明按目标利润口径可承受的广告费率低于当前假设。</div></div>
    </div>`;

    const providerRows = engineRowsHtml(providers);

    const providerCard = `<div class="card">
      <div class="card-head"><div><div class="card-title">${icon('sparkles', 17, 'title-icon')}AI 引擎接入状态</div><div class="card-sub">默认引擎取「AI 设置」中的选择，未设置时取环境变量 AI_PROVIDER；Mock 无需联网，可直接生成完整报告</div></div><a class="btn btn-sm" href="#/ai-settings">${icon('sliders', 14)}前往 AI 设置</a></div>
      <div class="card-body"><div class="provider-list">${providerRows}</div>
        <div class="profit-foot-note">接入真实模型可在「AI 设置」页填写接口地址、模型与 API Key（保存在本机 <code>data/ai_settings.json</code>，已加入 .gitignore，密钥只显示掩码），也可继续用环境变量配置（<code>AI_PROVIDER</code>、<code>AI_BASE_URL</code>、<code>AI_MODEL</code>、<code>AI_API_KEY</code>、<code>OPENCODE_COMMAND</code>）；页面保存的值优先于环境变量。</div>
      </div>
    </div>`;

    view.innerHTML = `${head}${overview}
      <div class="two-col equal section-gap">${weightsCard}${thresholdCard}</div>
      ${gatesCard}
      <div class="two-col equal section-gap">${formulasCard}${providerCard}</div>`;
  }

  /* ============================================================
     AI 设置
     ============================================================ */
  const AI_PROVIDER_OPTIONS = [
    { code: 'mock', label: 'Mock 离线报告' },
    { code: 'openai_compatible', label: 'OpenAI 兼容接口' },
    { code: 'opencode', label: 'OpenCode CLI' }
  ];
  const BASE_URL_PRESETS = [
    { label: 'OpenRouter', url: 'https://openrouter.ai/api/v1' },
    { label: 'DeepSeek', url: 'https://api.deepseek.com/v1' },
    { label: 'OpenAI', url: 'https://api.openai.com/v1' },
    { label: '通义千问', url: 'https://dashscope.aliyuncs.com/compatible-mode/v1' }
  ];

  function keyStateHtml(o) {
    if (!o.api_key_set) return '尚未配置 API Key';
    if (o.api_key_source === 'settings') return `已保存在本机设置：<code>${esc(o.api_key_masked)}</code>（留空表示不修改）`;
    return `当前使用环境变量 AI_API_KEY：<code>${esc(o.api_key_masked)}</code>（在此填写新 Key 将覆盖环境变量）`;
  }

  function confirmResetAISettings() {
    openModal(`<div class="modal modal-sm" role="dialog" aria-modal="true" aria-labelledby="reset-ai-title">
      <div class="modal-header"><div><div class="modal-eyebrow" style="color:var(--red)">危险操作</div><div class="modal-title" id="reset-ai-title">清除本机 AI 设置？</div></div><button type="button" class="modal-close" data-close-modal aria-label="关闭">${icon('x', 18)}</button></div>
      <div class="modal-body compact"><div class="confirm-body">将删除本机 <code>data/ai_settings.json</code>（含已保存的 API Key），默认引擎与各项配置回落到环境变量 / 内置 Mock。<div class="confirm-warn">不影响任何产品、评分与历史报告；已生成的报告保持原样。</div></div></div>
      <div class="modal-footer"><div class="modal-foot-info">${icon('alertTriangle', 15)}<span>此操作不可撤销</span></div><div class="modal-foot-actions"><button type="button" class="btn" data-close-modal>取消</button><button type="button" class="btn btn-danger-solid" id="confirm-reset-ai-btn">${icon('trash', 15)}清除本机设置</button></div></div>
    </div>`);
    const btn = document.getElementById('confirm-reset-ai-btn');
    if (!btn) return;
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      btn.innerHTML = '<span class="spinner light"></span>正在清除…';
      try {
        const res = await api('/api/ai/settings', { method: 'DELETE' });
        closeModal();
        if (res && res.engines) state.providers = res.engines;
        await refreshShell();
        toast('已清除本机 AI 设置，恢复为环境变量 / 默认配置', 'success', 4200);
        await route();
      } catch (err) {
        btn.disabled = false;
        btn.innerHTML = `${icon('trash', 15)}清除本机设置`;
        toast(err.message || '清除失败', 'error');
      }
    });
  }

  async function renderAISettings(view, seq) {
    const data = await api('/api/ai/settings');
    if (seq !== state.routeSeq) return;
    const o = data.openai || {};
    const oc = data.opencode || {};
    const engines = data.engines || [];
    const detected = (data.detected && data.detected.opencode_command) || '';
    const detectedProxies = (data.detected && Array.isArray(data.detected.proxies)) ? data.detected.proxies : [];
    const proxyValue = data.ai_proxy || '';
    const proxyChips = detectedProxies.map((url) => `<button type="button" class="preset-chip" data-action="fill-proxy" data-url="${esc(url)}">${icon('check', 12)}使用 ${esc(String(url).replace(/^https?:\/\//, ''))}</button>`).join('');
    const proxyHint = detectedProxies.length
      ? `检测到本机代理：${proxyChips}<br>直连模型接口不稳定 / TLS 握手失败时，建议点上面的按钮填入本机代理；留空 = 自动沿用系统或环境变量代理。更新检查仍走 VELLORA_UPDATE_PROXY 或直连。`
      : '留空 = 自动沿用系统 / 环境变量代理；若直连模型接口报 TLS 握手失败或超时，填写本机 Clash / v2ray 等 HTTP 代理（例如 <code>http://127.0.0.1:7897</code>）。';
    const providerLabelOf = (name) => { const hit = engines.find((e) => e.name === name); return hit ? hit.label : (PROVIDER_FALLBACK_LABELS[name] || name); };
    const providerOptions = AI_PROVIDER_OPTIONS.map((p) => {
      const hit = engines.find((e) => e.name === p.code);
      const suffix = hit && !hit.available ? ' · 未配置' : '';
      return `<option value="${p.code}" ${p.code === data.provider ? 'selected' : ''}>${esc(providerLabelOf(p.code) + suffix)}</option>`;
    }).join('');
    const modelPlaceholder = /openrouter\.ai/i.test(o.base_url || '')
      ? '例如 openai/gpt-4o-mini 或 deepseek/deepseek-chat'
      : '例如 deepseek-chat / gpt-4o-mini / qwen-plus';

    const head = pageHead({
      eyebrow: 'AI ENGINE',
      title: 'AI 设置',
      sub: `手动接入真实模型：配置保存在本机 <code>${esc(data.settings_file)}</code>（已加入 <code>.gitignore</code>），保存后立即生效，无需重启服务。`
    });

    const statusCard = `<div class="card section-gap fade-in">
      <div class="card-head"><div><div class="card-title">${icon('sparkles', 17, 'title-icon')}引擎状态</div><div class="card-sub">当前默认：<strong>${esc(providerLabelOf(data.provider))}</strong>（${data.provider_source === 'settings' ? '来自本机设置' : '来自环境变量 / 默认'}） · 环境变量默认值 AI_PROVIDER=${esc((data.env_defaults || {}).provider || 'mock')}</div></div><span class="meta-chip">${icon('shield', 13)} 密钥不回显 · 不写日志</span></div>
      <div class="card-body"><div class="provider-list">${engineRowsHtml(engines)}</div></div>
    </div>`;

    const clearKeyCard = o.api_key_set
      ? `<div class="span-4 check-grid"><label class="check-card"><input type="checkbox" name="clear_api_key"><span><span class="check-title">清除已保存的 API Key</span><span class="check-desc">勾选后保存会删除本机保存的密钥（若设置了环境变量 AI_API_KEY 则回落到环境变量）；此时上面填写的 Key 会被忽略。</span></span></label></div>`
      : '';

    const detectedHint = detected
      ? `检测到本机路径：<code>${esc(detected)}</code><br><button type="button" class="btn btn-sm" data-action="use-detected-opencode" data-path="${esc(detected)}">${icon('check', 13)}使用这个路径</button>`
      : '未自动检测到 OpenCode 可执行文件：留空表示使用 PATH 中的 <code>opencode</code>，也可以填写可执行文件完整路径。';

    const formCard = `<div class="card fade-in">
      <div class="card-head"><div><div class="card-title">${icon('sliders', 17, 'title-icon')}引擎配置</div><div class="card-sub">页面保存的值优先于环境变量；留空项自动回落到环境变量。不使用的引擎可以整段留空。</div></div></div>
      <div class="card-body">
        <form id="ai-settings-form" autocomplete="off" novalidate>
          <div id="ai-settings-error" class="form-error-box" hidden></div>
          <div class="form-tip">${icon('shield', 16)}<div>API Key 写入本机文件后只显示掩码（如 <code>sk-…abcd</code>）；页面源码、接口响应与日志都不会回显完整密钥。想彻底删除本机配置可点底部「清除本机设置」。</div></div>

          <section class="form-section">
            <div class="form-section-head"><span class="sec-index">01</span><div><div class="sec-title">默认引擎</div><div class="sec-desc">生成报告时默认使用该引擎；每个产品的报告区域仍可临时切换其他已配置的引擎。</div></div></div>
            <div class="form-grid cols-2">
              <div class="field span-2"><label class="field-label" for="ai-provider">默认 AI 引擎</label><select id="ai-provider" name="provider" class="select">${providerOptions}</select><div class="field-hint" id="ai-provider-hint"></div></div>
            </div>
          </section>

          <section class="form-section">
            <div class="form-section-head"><span class="sec-index">02</span><div><div class="sec-title">OpenAI 兼容接口</div><div class="sec-desc">适用于 OpenRouter、DeepSeek、Kimi、通义千问、OpenAI 等任意提供 <code>/chat/completions</code> 的服务。</div></div></div>
            <div class="form-grid cols-2">
              <div class="field span-2"><label class="field-label" for="ai-proxy">网络代理（可选，用于 AI 接口）</label><input id="ai-proxy" name="ai_proxy" class="input" placeholder="例如 http://127.0.0.1:7897（留空 = 自动）" value="${esc(proxyValue)}" autocomplete="off" maxlength="500"><div class="field-hint" id="ai-proxy-hint" style="margin-top:6px">${proxyHint}</div></div>
              <div class="field"><label class="field-label" for="ai-base-url">接口地址（AI_BASE_URL）</label><input id="ai-base-url" name="base_url" class="input" type="url" placeholder="https://openrouter.ai/api/v1" value="${esc(o.base_url || '')}" autocomplete="off" maxlength="500">
                <div class="preset-chips">${BASE_URL_PRESETS.map((x) => `<button type="button" class="preset-chip" data-action="fill-preset" data-url="${esc(x.url)}">${esc(x.label)}</button>`).join('')}</div>
                <div class="field-hint">点上方快捷按钮可填入常用地址；实际请求 <code>{地址}/chat/completions</code> 与 <code>{地址}/models</code></div></div>
              <div class="field"><label class="field-label" for="ai-api-key">API Key${o.api_key_set ? '（已保存）' : ''}</label><input id="ai-api-key" name="api_key" class="input" type="password" value="" placeholder="${o.api_key_set ? '留空表示不修改已保存的 Key' : '粘贴你的 API Key'}" autocomplete="new-password" maxlength="500"><div class="field-hint" id="ai-key-hint">${keyStateHtml(o)}</div></div>
              <div class="field span-2"><label class="field-label" for="ai-model">模型名称（AI_MODEL） <span class="req">*</span></label>
                <div class="model-row">
                  <input id="ai-model" name="model" class="input" list="ai-model-datalist" placeholder="${esc(modelPlaceholder)}" value="${esc(o.model || '')}" autocomplete="off" maxlength="200">
                  <button type="button" class="btn btn-sm" id="ai-model-fetch">${icon('refresh', 14)}获取模型列表</button>
                </div>
                <datalist id="ai-model-datalist"></datalist>
                <div class="model-picker" id="ai-model-picker" hidden>
                  <input id="ai-model-filter" class="input" type="search" placeholder="输入关键词筛选模型：gpt / claude / deepseek / free …" autocomplete="off">
                  <select id="ai-model-select" class="select model-select" size="6" aria-label="可用模型列表"></select>
                  <div class="model-picker-foot"><span id="ai-model-count" class="model-count"></span><button type="button" class="btn btn-sm btn-ghost" data-action="close-model-picker">收起列表</button></div>
                </div>
                <div class="field-hint" id="ai-model-hint">点「获取模型列表」可拉取接口支持的模型并筛选点选；也可以直接手动填写模型 ID（OpenRouter 需带厂商前缀，如 <code>openai/gpt-4o-mini</code>）。</div>
              </div>
              <div class="field"><label class="field-label" for="ai-timeout">请求超时（秒）</label><input id="ai-timeout" name="timeout_seconds" class="input" type="number" min="5" max="900" step="1" value="${esc(o.timeout_seconds)}"><div class="field-hint">5–900 秒；真实模型通常 10–60 秒返回</div></div>
              ${clearKeyCard}
            </div>
          </section>

          <section class="form-section">
            <div class="form-section-head"><span class="sec-index">03</span><div><div class="sec-title">OpenCode CLI</div><div class="sec-desc">调用本机已登录的 OpenCode 生成报告（实际执行 <code>opencode run [--model] [--agent] &lt;prompt&gt;</code>），不需要在这里填 API Key。</div></div></div>
            <div class="form-grid cols-2">
              <div class="field span-2"><label class="field-label" for="oc-command">可执行文件或命令（OPENCODE_COMMAND）</label><input id="oc-command" name="oc_command" class="input" placeholder="opencode 或 C:\...\opencode-cli.exe" value="${esc(oc.command || '')}" autocomplete="off" maxlength="500"><div class="field-hint">${detectedHint}</div></div>
              <div class="field"><label class="field-label" for="oc-model">模型（OPENCODE_MODEL）</label><input id="oc-model" name="oc_model" class="input" placeholder="留空使用 OpenCode 默认模型，例如 provider/model" value="${esc(oc.model || '')}" autocomplete="off" maxlength="200"></div>
              <div class="field"><label class="field-label" for="oc-agent">Agent（OPENCODE_AGENT）</label><input id="oc-agent" name="oc_agent" class="input" placeholder="留空使用默认 agent，例如 build" value="${esc(oc.agent || '')}" autocomplete="off" maxlength="100"></div>
              <div class="field"><label class="field-label" for="oc-workdir">工作目录（OPENCODE_WORKDIR）</label><input id="oc-workdir" name="oc_workdir" class="input" placeholder="留空使用项目根目录" value="${esc(oc.workdir || '')}" autocomplete="off" maxlength="500"><div class="field-hint">相对路径按项目根目录解析，必须是已存在的文件夹</div></div>
              <div class="field"><label class="field-label" for="oc-timeout">调用超时（秒）</label><input id="oc-timeout" name="oc_timeout_seconds" class="input" type="number" min="5" max="900" step="1" value="${esc(oc.timeout_seconds)}"><div class="field-hint">Agent 生成较慢时适当调大（5–900 秒）</div></div>
            </div>
          </section>
        </form>
        <div class="settings-actions">
          <button type="submit" form="ai-settings-form" id="ai-settings-save" class="btn btn-primary">${icon('check', 16)}保存并生效</button>
          <button type="button" id="ai-test-btn" class="btn">${icon('shield', 15)}测试连接</button>
          <span class="settings-save-note">${data.settings_file_exists ? '已存在本机配置文件；保存会覆盖本次填写的项，留空的 API Key 保持原值。' : '尚未创建本机配置文件；保存后写入 ai_settings.json。'}</span>
          ${data.settings_file_exists ? `<button type="button" class="btn btn-danger" data-action="reset-ai-settings">${icon('trash', 15)}清除本机设置</button>` : ''}
        </div>
        <div id="ai-test-result" class="ai-test-result" hidden></div>
      </div>
    </div>`;

    view.innerHTML = `${head}${statusCard}${formCard}`;

    const form = document.getElementById('ai-settings-form');
    const errorBox = document.getElementById('ai-settings-error');
    const saveBtn = document.getElementById('ai-settings-save');
    const testBtn = document.getElementById('ai-test-btn');
    const testBox = document.getElementById('ai-test-result');
    const keyInput = document.getElementById('ai-api-key');
    const baseUrlInput = document.getElementById('ai-base-url');
    const proxyInput = document.getElementById('ai-proxy');
    const proxyHintEl = document.getElementById('ai-proxy-hint');
    const modelInput = document.getElementById('ai-model');
    const modelHint = document.getElementById('ai-model-hint');
    const modelPicker = document.getElementById('ai-model-picker');
    const modelFilter = document.getElementById('ai-model-filter');
    const modelSelect = document.getElementById('ai-model-select');
    const modelCount = document.getElementById('ai-model-count');
    const modelFetchBtn = document.getElementById('ai-model-fetch');
    const modelDatalist = document.getElementById('ai-model-datalist');
    const providerSelect = document.getElementById('ai-provider');
    const providerHintEl = document.getElementById('ai-provider-hint');
    const clearBox = form.querySelector('[name="clear_api_key"]');
    const engineByName = (name) => (engines || []).find((x) => x.name === name) || null;
    let fetchedModels = [];
    const stillHere = () => document.body.contains(form);

    const currentOpenAI = () => ({
      base_url: baseUrlInput ? baseUrlInput.value.trim() : '',
      model: modelInput ? modelInput.value.trim() : '',
      api_key: keyInput ? String(keyInput.value || '') : '',
      clear_api_key: !!(clearBox && clearBox.checked),
      timeout_seconds: Number((form.querySelector('[name="timeout_seconds"]') || {}).value || 90) || 90
    });
    const currentOpenCode = () => ({
      command: String((form.querySelector('[name="oc_command"]') || {}).value || '').trim(),
      model: String((form.querySelector('[name="oc_model"]') || {}).value || '').trim(),
      agent: String((form.querySelector('[name="oc_agent"]') || {}).value || '').trim(),
      workdir: String((form.querySelector('[name="oc_workdir"]') || {}).value || '').trim(),
      timeout_seconds: Number((form.querySelector('[name="oc_timeout_seconds"]') || {}).value || 120) || 120
    });
    const hasSavedKey = () => !!o.api_key_set && !(clearBox && clearBox.checked);
    const currentProxy = () => (proxyInput ? proxyInput.value.trim() : '');

    function refreshProviderHint() {
      if (!providerHintEl || !providerSelect) return;
      const name = providerSelect.value;
      const eng = engineByName(name);
      let text = '';
      let cls = 'text-danger';
      if (name === 'mock') {
        text = 'Mock 离线报告无需联网与密钥，始终可用。';
        cls = 'text-success';
      } else if (eng && eng.available) {
        text = `当前已配置可用：${eng.message || ''}（修改下面配置后需点击「保存并生效」才会更新）。`;
        cls = 'text-success';
      } else {
        const missing = [];
        if (name === 'openai_compatible') {
          if (!currentOpenAI().base_url) missing.push('接口地址');
          if (!currentOpenAI().model) missing.push('模型名称（可点「获取模型列表」后选择）');
          if (!hasSavedKey() && !currentOpenAI().api_key) missing.push('API Key');
        } else if (name === 'opencode') {
          if (!currentOpenCode().command && !detected) missing.push('OpenCode 可执行文件路径');
        }
        const base = eng ? eng.message : '尚未配置';
        text = `当前不可用：${base}` + (missing.length ? ` 请先补全：${missing.join('、')}；或把默认引擎改回「Mock 离线报告」。` : '');
      }
      providerHintEl.innerHTML = `<span class="${cls}" style="font-weight:600">${esc(text)}</span>`;
    }

    function modelOptionText(m) {
      let price = '';
      if (m.prompt_usd_per_m !== '' && m.prompt_usd_per_m != null) {
        price = String(m.prompt_usd_per_m) === '0'
          ? (/:free$/i.test(m.id) ? ' · 免费（易限流）' : ' · 免费')
          : ` · $${m.prompt_usd_per_m}/$${m.completion_usd_per_m || '?'} 每百万 tokens`;
      }
      return `${m.id}${price}`;
    }
    function renderModelOptions(filter) {
      if (!modelSelect) return;
      const q = String(filter || '').trim().toLowerCase();
      const matched = fetchedModels.filter((m) => !q || m.id.toLowerCase().includes(q) || String(m.name || '').toLowerCase().includes(q));
      const shown = matched.slice(0, 300);
      modelSelect.innerHTML = shown.length
        ? shown.map((m) => `<option value="${esc(m.id)}">${esc(modelOptionText(m))}</option>`).join('')
        : '<option value="" disabled>没有匹配的模型</option>';
      if (modelCount) {
        modelCount.textContent = q
          ? `匹配 ${matched.length} / 共 ${fetchedModels.length} 个模型`
          : `共 ${fetchedModels.length} 个模型${matched.length > shown.length ? `（显示前 ${shown.length} 个，输入关键词可继续筛选）` : ''}`;
      }
      const current = modelInput ? modelInput.value.trim() : '';
      if (current && shown.some((m) => m.id === current)) modelSelect.value = current;
    }
    function pickSuggestedModel(list, baseUrl) {
      const ids = new Set(list.map((m) => m.id));
      const url = String(baseUrl || '').toLowerCase();
      const prefs = [];
      if (url.includes('openrouter')) prefs.push('deepseek/deepseek-chat', 'openai/gpt-4o-mini', 'mistralai/mistral-small-3.2-24b-instruct', 'meta-llama/llama-3.3-70b-instruct', 'qwen/qwen-plus');
      if (url.includes('deepseek')) prefs.push('deepseek-chat', 'deepseek-reasoner');
      if (url.includes('openai.com')) prefs.push('gpt-4o-mini', 'gpt-4.1-mini');
      if (url.includes('dashscope')) prefs.push('qwen-plus', 'qwen-turbo');
      for (const pid of prefs) if (ids.has(pid)) return pid;
      const plain = list.find((m) => !/embed|tts|whisper|image|audio|moderation|guard/i.test(m.id) && !(url.includes('openrouter') && /:free$/i.test(m.id)));
      return plain ? plain.id : (list[0] ? list[0].id : '');
    }
    function showModelHint(html, isError) {
      if (!modelHint) return;
      modelHint.innerHTML = isError ? `<span class="text-danger">${esc(html)}</span>` : html;
    }

    async function loadModels(auto) {
      if (!baseUrlInput || !modelFetchBtn) return;
      const base = baseUrlInput.value.trim();
      if (!base) {
        showModelHint('请先填写接口地址，再获取模型列表。', true);
        return;
      }
      const original = modelFetchBtn.innerHTML;
      modelFetchBtn.disabled = true;
      modelFetchBtn.innerHTML = '<span class="spinner"></span>获取中…';
      try {
        const res = await api('/api/ai/models', { method: 'POST', body: { base_url: base, api_key: currentOpenAI().api_key, ai_proxy: currentProxy() } });
        if (!stillHere()) return;
        fetchedModels = res.models || [];
        if (modelDatalist) modelDatalist.innerHTML = fetchedModels.slice(0, 200).map((m) => `<option value="${esc(m.id)}"></option>`).join('');
        if (modelPicker) modelPicker.hidden = false;
        renderModelOptions(modelFilter ? modelFilter.value : '');
        let note = `已从 <code>${esc(res.base_url)}</code> 获取 ${res.count} 个模型；在下方输入关键词筛选后点选即可。`;
        if (modelInput && !modelInput.value.trim()) {
          const suggested = pickSuggestedModel(fetchedModels, base);
          if (suggested) {
            modelInput.value = suggested;
            note += ` 已预填推荐模型「<code>${esc(suggested)}</code>」，可自行更改。`;
          }
        }
        showModelHint(note, false);
        errorBox.hidden = true;
        refreshProviderHint();
      } catch (err) {
        if (!stillHere()) return;
        showModelHint(`${err.message || '获取模型列表失败'} 也可以手动填写模型名称，或点「测试连接」查看具体原因。`, true);
        if (!auto) toast(err.message || '获取模型列表失败', 'error', 5200);
      } finally {
        modelFetchBtn.disabled = false;
        modelFetchBtn.innerHTML = original;
      }
    }

    function showTestResult(ok, html) {
      if (!testBox) return;
      testBox.className = `ai-test-result ${ok ? 'ok' : 'fail'}`;
      testBox.hidden = false;
      testBox.innerHTML = html;
      testBox.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }

    async function runConnectionTest() {
      if (!testBtn || !testBox) return;
      const original = testBtn.innerHTML;
      testBtn.disabled = true;
      testBtn.innerHTML = '<span class="spinner"></span>测试中…';
      testBox.hidden = true;
      try {
        const res = await api('/api/ai/test', { method: 'POST', body: { provider: providerSelect ? providerSelect.value : 'mock', openai: currentOpenAI(), opencode: currentOpenCode(), ai_proxy: currentProxy() } });
        if (!stillHere()) return;
        const ms = res.latency_ms ? ` · 耗时 ${res.latency_ms} ms` : '';
        showTestResult(res.ok,
          `<div class="ai-test-title">${icon(res.ok ? 'checkCircle' : 'alertTriangle', 16)} ${res.ok ? '连接测试通过' : '连接测试未通过'}${esc(ms)}</div>` +
          `<div class="ai-test-msg">${esc(res.message || '')}</div>` +
          `<div class="ai-test-note">未保存任何修改；确认无误后点「保存并生效」。</div>`);
        toast(res.ok ? '连接测试通过' : '连接测试未通过，请查看原因', res.ok ? 'success' : 'error', 4600);
        if (res.ok && providerSelect && providerSelect.value === 'openai_compatible' && res.models_count && !fetchedModels.length) loadModels(true);
        refreshProviderHint();
      } catch (err) {
        if (!stillHere()) return;
        showTestResult(false,
          `<div class="ai-test-title">${icon('alertTriangle', 16)} 连接测试失败</div>` +
          `<div class="ai-test-msg">${esc(err.message || '测试失败，请稍后重试')}</div>`);
      } finally {
        testBtn.disabled = false;
        testBtn.innerHTML = original;
      }
    }

    if (clearBox && keyInput) {
      clearBox.addEventListener('change', () => {
        keyInput.disabled = clearBox.checked;
        keyInput.placeholder = clearBox.checked ? '保存后将清除已保存的 API Key' : (o.api_key_set ? '留空表示不修改已保存的 Key' : '粘贴你的 API Key');
        refreshProviderHint();
      });
    }
    if (providerSelect) providerSelect.addEventListener('change', () => { errorBox.hidden = true; refreshProviderHint(); });
    [baseUrlInput, modelInput, keyInput, proxyInput].forEach((el) => { if (el) el.addEventListener('input', refreshProviderHint); });
    if (modelFetchBtn) modelFetchBtn.addEventListener('click', () => loadModels(false));
    if (modelFilter) modelFilter.addEventListener('input', () => renderModelOptions(modelFilter.value));
    if (modelSelect) modelSelect.addEventListener('change', () => {
      if (modelSelect.value && modelInput) {
        modelInput.value = modelSelect.value;
        errorBox.hidden = true;
        refreshProviderHint();
      }
    });
    if (baseUrlInput) baseUrlInput.addEventListener('change', () => {
      // 接口地址变了：旧的模型列表不再适用，收起并提示重新获取
      if (fetchedModels.length) {
        fetchedModels = [];
        if (modelPicker) modelPicker.hidden = true;
        showModelHint('接口地址已更改，请重新点击「获取模型列表」。', false);
      }
    });
    if (testBtn) testBtn.addEventListener('click', runConnectionTest);

    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      errorBox.hidden = true;
      const payload = {
        provider: providerSelect ? providerSelect.value : 'mock',
        openai: currentOpenAI(),
        opencode: currentOpenCode(),
        ai_proxy: currentProxy()
      };
      const clientErrors = [];
      if (payload.provider === 'openai_compatible') {
        if (!payload.openai.base_url) clientErrors.push({ field: 'openai.base_url', message: '请填写接口地址（例如 https://openrouter.ai/api/v1）' });
        if (!payload.openai.model) clientErrors.push({ field: 'openai.model', message: '请填写或选择模型名称（可点「获取模型列表」后点选）' });
        if (!payload.openai.api_key && !hasSavedKey()) clientErrors.push({ field: 'openai.api_key', message: '请填写 API Key' });
      }
      if (clientErrors.length) {
        showModalError('ai-settings-error', { message: '保存前请先补全默认引擎的配置（也可以先把默认引擎改回 Mock 离线报告再保存）', details: clientErrors });
        return;
      }
      const original = saveBtn.innerHTML;
      saveBtn.disabled = true;
      saveBtn.innerHTML = '<span class="spinner light"></span>保存中…';
      try {
        const res = await api('/api/ai/settings', { method: 'PUT', body: payload });
        if (res && res.engines) state.providers = res.engines;
        await refreshShell();
        const current = (res.engines || []).find((e) => e.name === res.provider);
        if (current && current.available) toast(`AI 设置已保存并生效：默认引擎「${current.label}」可用`, 'success', 4200);
        else toast(`已保存，但默认引擎「${current ? current.label : res.provider}」当前不可用：${current ? current.message : '配置不完整'}`, 'info', 6400);
        await route();
      } catch (err) {
        saveBtn.disabled = false;
        saveBtn.innerHTML = original;
        showModalError('ai-settings-error', err);
      }
    });

    view.onclick = (e) => {
      const proxyBtn = e.target.closest('[data-action="fill-proxy"]');
      if (proxyBtn && proxyInput) {
        proxyInput.value = proxyBtn.dataset.url || '';
        proxyInput.focus();
        toast(`已填入本机代理 ${proxyInput.value}，点「测试连接」验证，确认无误后「保存并生效」`, 'info', 4200);
        refreshProviderHint();
        return;
      }
      const preset = e.target.closest('[data-action="fill-preset"]');
      if (preset && baseUrlInput) {
        baseUrlInput.value = preset.dataset.url || '';
        baseUrlInput.focus();
        if (fetchedModels.length) {
          fetchedModels = [];
          if (modelPicker) modelPicker.hidden = true;
        }
        showModelHint('已填入接口地址，点击「获取模型列表」拉取可用模型。', false);
        refreshProviderHint();
        return;
      }
      if (e.target.closest('[data-action="close-model-picker"]')) {
        if (modelPicker) modelPicker.hidden = true;
        return;
      }
      const useDetected = e.target.closest('[data-action="use-detected-opencode"]');
      if (useDetected) {
        const input = document.getElementById('oc-command');
        if (input) { input.value = useDetected.dataset.path || ''; input.focus(); toast('已填入检测到的 OpenCode 路径，点击「保存并生效」后启用', 'info', 4200); }
        refreshProviderHint();
        return;
      }
      if (e.target.closest('[data-action="reset-ai-settings"]')) confirmResetAISettings();
    };

    refreshProviderHint();
    // 已配置常见服务商（OpenRouter / DeepSeek / OpenAI / 通义）时自动拉取一次模型列表；
    // 自定义接口不自动拉取，避免不支持 /models 的网关在加载时产生报错，用户可手动点「获取模型列表」
    const AUTO_MODEL_HOSTS = /openrouter\.ai|api\.deepseek\.com|api\.openai\.com|dashscope\.aliyuncs\.com|api\.moonshot\.cn|generativelanguage\.googleapis\.com/i;
    if (baseUrlInput && baseUrlInput.value.trim() && AUTO_MODEL_HOSTS.test(baseUrlInput.value)) {
      loadModels(true);
    }
  }

  /* ============================================================
     软件更新（检查 GitHub Release → 查看更新说明 → 选择更新）
     ============================================================ */
  function skippedUpdateVersion() {
    try { return localStorage.getItem('vellora_skip_version') || ''; } catch (err) { return ''; }
  }
  function setSkippedUpdateVersion(version) {
    try {
      if (version) localStorage.setItem('vellora_skip_version', version);
      else localStorage.removeItem('vellora_skip_version');
    } catch (err) { /* ignore */ }
  }
  function fmtBytes(bytes) {
    const n = Number(bytes);
    if (!Number.isFinite(n) || n <= 0) return '0 B';
    if (n < 1024) return `${Math.round(n)} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
    return `${(n / 1024 / 1024).toFixed(1)} MB`;
  }
  function updateAvailableInfo() {
    const r = state.updateResult;
    if (!r || r.status !== 'update_available' || !r.latest || !r.latest.version) return null;
    return r.latest;
  }
  function updateShellUpdateButton() {
    const btn = document.getElementById('shell-update-btn');
    if (!btn) return;
    const verEl = document.getElementById('shell-app-version');
    const labelEl = document.getElementById('shell-update-label');
    const dot = document.getElementById('shell-update-dot');
    const version = state.version || (state.health && state.health.version) || '';
    if (verEl) verEl.textContent = version ? `Vellora v${version}` : 'Vellora';
    const latest = updateAvailableInfo();
    const showNew = !!(latest && skippedUpdateVersion() !== latest.version);
    btn.classList.toggle('has-update', showNew);
    if (dot) dot.hidden = !showNew;
    if (labelEl) labelEl.textContent = showNew ? `新版本 v${latest.version}` : '检查更新';
    btn.title = showNew ? `发现新版本 v${latest.version}，点击查看更新说明` : '检查软件更新';
  }
  async function checkUpdateOnStartup() {
    try {
      const res = await api('/api/update/check', { method: 'POST', body: { force: false } });
      state.updateResult = res;
      state.updateCheckedAt = Date.now();
      updateShellUpdateButton();
      const latest = updateAvailableInfo();
      if (latest && skippedUpdateVersion() !== latest.version && !state.updateToastShown) {
        let shown = '';
        try { shown = sessionStorage.getItem('vellora_update_toast') || ''; } catch (err) { shown = ''; }
        if (shown !== latest.version) {
          state.updateToastShown = true;
          try { sessionStorage.setItem('vellora_update_toast', latest.version); } catch (err) { /* ignore */ }
          toast(`发现新版本 v${latest.version}：点击左下角版本号查看更新说明`, 'info', 5200);
        }
      }
    } catch (err) { /* 旧版本后端或离线：静默忽略 */ }
  }
  async function runUpdateCheck(force) {
    if (state.updateChecking) return;
    state.updateChecking = true;
    state.updateError = '';
    renderUpdateModal();
    try {
      const res = await api('/api/update/check', { method: 'POST', body: { force: !!force } });
      state.updateResult = res || null;
      state.updateCheckedAt = Date.now();
    } catch (err) {
      state.updateError = err.message || '检查更新失败，请稍后重试';
    } finally {
      state.updateChecking = false;
      updateShellUpdateButton();
      renderUpdateModal();
    }
  }
  async function openUpdateModal() {
    state.updateApplying = false;
    state.updateError = '';
    state.updateDownload = null;
    openModal(`<div class="modal update-modal" role="dialog" aria-modal="true" aria-labelledby="update-modal-title"><div id="update-modal-inner"><div class="update-checking"><span class="spinner"></span><span>正在读取更新信息…</span></div></div></div>`);
    renderUpdateModal();
    if (!state.updateInfo) {
      try { state.updateInfo = await api('/api/update/info'); } catch (err) { state.updateInfo = null; }
    }
    updateShellUpdateButton();
    if (!document.getElementById('update-modal-inner')) return;
    const dl = state.updateInfo && state.updateInfo.download;
    if (dl && dl.state && dl.state !== 'idle') {
      state.updateDownload = dl;
      if (dl.state === 'downloading') startDownloadPolling();
    }
    renderUpdateModal();
    await runUpdateCheck(false);
  }
  function renderUpdateModal() {
    const host = document.getElementById('update-modal-inner');
    if (!host) return;
    const info = state.updateInfo || {};
    const r = state.updateResult;
    const dl = state.updateDownload;
    const current = info.current_version || state.version || (state.health && state.health.version) || '';
    const canSelf = !!info.can_self_update;
    const latest = r && r.latest ? r.latest : null;
    const available = !!(r && r.status === 'update_available' && latest && latest.version);
    const asset = latest ? latest.asset : null;
    const skipped = available && skippedUpdateVersion() === latest.version;
    const repoUrl = info.repo_url || 'https://github.com/Sjzbusj/Vellora';
    const repoName = info.repo || 'Sjzbusj/Vellora';
    const closeBtn = state.updateApplying ? '' : `<button type="button" class="modal-close" data-close-modal aria-label="关闭">${icon('x', 18)}</button>`;
    const head = `<div class="modal-header"><div><div class="modal-eyebrow">SOFTWARE UPDATE</div><div class="modal-title" id="update-modal-title">软件更新</div><div class="modal-sub">当前版本 <strong>v${esc(current)}</strong> · 更新源 <a class="link-arrow" href="${esc(repoUrl)}" target="_blank" rel="noopener">${esc(repoName)}</a></div></div>${closeBtn}</div>`;

    let body = '';
    let footer = '';

    if (state.updateApplying) {
      body = `<div class="update-installing"><div class="update-installing-icon"><span class="spinner"></span></div><div class="update-installing-title">正在安装更新并重启…</div><div class="update-installing-text">软件会自动退出并在几秒内重新启动（目标版本 v${esc(state.updateApplyTarget)}）。<br>请保持此页面打开，重启完成后页面会自动刷新。</div></div>`;
      footer = `<div class="modal-foot-info">${icon('info', 15)}<span>更新过程中请勿手动关闭窗口</span></div><div class="modal-foot-actions"></div>`;
    } else if (state.updateError) {
      body = `<div class="form-error-box" style="margin-bottom:0"><strong>检查更新失败</strong><div style="margin-top:4px">${esc(state.updateError)}</div><div class="update-error-hint">请确认软件服务仍在运行；若服务已重启或网络刚恢复，点「重试」即可。</div></div>`;
      footer = `<div class="modal-foot-info">${icon('info', 15)}<span>离线不影响软件其他功能</span></div><div class="modal-foot-actions"><button type="button" class="btn" data-close-modal>关闭</button><a class="btn btn-ghost" href="${esc(repoUrl)}/releases" target="_blank" rel="noopener">${icon('external', 14)}发布页面</a><button type="button" class="btn btn-primary" data-update-action="check" data-force="1">${icon('refresh', 15)}重试</button></div>`;
    } else if (!r) {
      body = `<div class="update-checking"><span class="spinner"></span><span>正在检查更新…</span></div>`;
      footer = `<div class="modal-foot-info"></div><div class="modal-foot-actions"><button type="button" class="btn" data-close-modal>关闭</button></div>`;
    } else if (r.status === 'disabled') {
      body = `<div class="inline-alert info" style="margin-top:0">${icon('info', 16)}<div>更新检查已关闭（环境变量 <code>VELLORA_UPDATE_CHECK=0</code>）。如需检查更新，请移除该变量后重启软件。</div></div>`;
      footer = `<div class="modal-foot-info"></div><div class="modal-foot-actions"><button type="button" class="btn" data-close-modal>关闭</button></div>`;
    } else if (r.status === 'up_to_date') {
      body = `<div class="update-current"><div class="update-current-icon">${icon('checkCircle', 28)}</div><div><div class="update-current-title">已是最新版本</div><div class="update-current-text">当前 v${esc(current)} 已是最新正式版本${latest && latest.published_at ? `（最新 v${esc(latest.version)} 发布于 ${esc(fmtDateTime(latest.published_at))}）` : ''}，无需更新。</div></div></div>`;
      footer = `<div class="modal-foot-info">${icon('info', 15)}<span>检查时间 ${esc(r.checked_at ? fmtDateTime(r.checked_at) : '刚刚')}${r.cached ? '（缓存结果）' : ''}</span></div><div class="modal-foot-actions"><button type="button" class="btn" data-close-modal>关闭</button><button type="button" class="btn btn-primary" data-update-action="check" data-force="1" ${state.updateChecking ? 'disabled' : ''}>${icon('refresh', 15)}重新检查</button></div>`;
    } else if (r.status === 'error') {
      const errText = r.error || '请稍后重试';
      const hints = [
        '若提示「未找到发布信息」：仓库还没有发布 Release（或仓库为私有）——在 GitHub 发布 Release 后这里会自动出现新版本。',
        '若提示「无法连接 / 超时 / 解析失败」：先检查网络；本机访问 GitHub 受限时，可设置环境变量 <code>VELLORA_UPDATE_PROXY</code>（如 <code>http://127.0.0.1:7890</code>）或 <code>VELLORA_UPDATE_URL</code> 指向可访问的镜像地址，重启软件后生效。',
        '仓库为私有时，设置环境变量 <code>VELLORA_GITHUB_TOKEN</code>（只读权限即可）后重启软件。'
      ];
      const flags = `${info.proxy_configured ? ' · 已配置更新代理' : ''}${info.token_configured ? ' · 已配置 GitHub Token' : ''}`;
      body = `<div class="form-error-box" style="margin-bottom:0"><strong>暂时无法检查更新</strong><div style="margin-top:4px">${esc(errText)}</div>
          <ul class="update-hint-list">${hints.map((h) => `<li>${h}</li>`).join('')}</ul>
          <div class="update-error-hint">检查更新只访问 GitHub API；离线或失败不影响软件其他功能。</div></div>`;
      footer = `<div class="modal-foot-info">${icon('info', 15)}<span>当前版本 v${esc(current)}${esc(flags)}</span></div><div class="modal-foot-actions"><button type="button" class="btn" data-close-modal>关闭</button><a class="btn btn-ghost" href="${esc(repoUrl)}/releases" target="_blank" rel="noopener">${icon('external', 14)}发布页面</a><button type="button" class="btn btn-primary" data-update-action="check" data-force="1" ${state.updateChecking ? 'disabled' : ''}>${icon('refresh', 15)}重试</button></div>`;
    } else if (available) {
      const notes = (latest.notes || '').trim();
      const notesHtml = notes ? `<div class="markdown update-notes">${renderMarkdown(notes)}</div>` : `<div class="update-no-notes">该版本未填写更新说明，可前往发布页面查看。</div>`;
      const chips = [];
      if (latest.published_at) chips.push(`<span class="meta-chip">${icon('clock', 12)} ${esc(fmtDateTime(latest.published_at))}</span>`);
      if (latest.prerelease) chips.push('<span class="badge badge-warning" style="height:20px;font-size:10.5px">预发布版本</span>');
      if (skipped) chips.push('<span class="meta-chip">已标记为暂不更新</span>');
      const assetLine = asset
        ? `<div class="update-asset">${icon('download', 14)}<span>安装包：<strong>${esc(asset.name)}</strong>${asset.size ? `（${esc(fmtBytes(asset.size))}）` : ''}</span></div>`
        : `<div class="update-asset is-warn">${icon('alertTriangle', 14)}<span>该版本未附带 Windows 安装包，可前往发布页面手动下载。</span></div>`;
      let dlHtml = '';
      if (dl && dl.state && dl.state !== 'idle') {
        if (dl.state === 'downloading') {
          dlHtml = `<div class="update-download"><div class="update-download-text"><span>正在下载 v${esc(dl.version)} 更新包…</span><span>${esc(fmtBytes(dl.downloaded))}${dl.total ? ' / ' + esc(fmtBytes(dl.total)) : ''} · ${esc(String(Math.round(Number(dl.percent) || 0)))}%</span></div><div class="update-progress"><i style="width:${Math.max(2, Math.min(100, Number(dl.percent) || 0))}%"></i></div></div>`;
        } else if (dl.state === 'ready') {
          dlHtml = `<div class="inline-alert info update-download-done" style="margin-top:12px">${icon('checkCircle', 16)}<div>v${esc(dl.version)} 安装包已下载完成（${esc(fmtBytes(dl.downloaded))}），点击「重启并安装更新」即可完成升级。</div></div>`;
        } else if (dl.state === 'error') {
          dlHtml = `<div class="inline-alert error" style="margin-top:12px">${icon('alertTriangle', 16)}<div>下载更新包失败：${esc(dl.error || '未知错误')}<br>可点击「重新下载」重试，或前往发布页面手动下载。</div></div>`;
        }
      }
      body = `<div class="update-hero">
          <div><div class="update-hero-eyebrow">发现新版本</div><div class="update-hero-version">v${esc(latest.version)}</div><div class="update-hero-name">${esc(latest.name || '')}</div><div class="update-hero-meta">${chips.join(' ')}</div></div>
          <div class="update-hero-arrow">${icon('arrowRight', 22)}</div>
          <div><div class="update-hero-eyebrow">当前版本</div><div class="update-hero-version is-small">v${esc(current)}</div></div>
        </div>
        ${assetLine}
        <div class="update-notes-head">${icon('fileText', 15)} 更新说明</div>
        ${notesHtml}
        ${dlHtml}
        ${!canSelf ? `<div class="inline-alert info" style="margin-top:12px">${icon('info', 16)}<div>当前为<strong>源码 / 非 Windows 打包运行方式</strong>，不支持一键安装：请点击「下载新版本」手动下载替换；使用 Windows 打包版（Vellora.exe）时可在软件内一键下载并重启升级。</div></div>` : ''}`;
      const parts = [];
      parts.push('<button type="button" class="btn" data-close-modal>稍后提醒</button>');
      parts.push(`<button type="button" class="btn btn-ghost" data-update-action="check" data-force="1" ${state.updateChecking ? 'disabled' : ''}>${icon('refresh', 15)}重新检查</button>`);
      parts.push('<button type="button" class="btn btn-ghost" data-update-action="skip">暂不更新（跳过此版本）</button>');
      if (canSelf && asset) {
        if (dl && dl.state === 'ready') parts.push(`<button type="button" class="btn btn-primary" data-update-action="apply">${icon('refresh', 15)}重启并安装更新</button>`);
        else if (dl && dl.state === 'downloading') parts.push(`<button type="button" class="btn btn-primary" disabled><span class="spinner light"></span>正在下载…</button>`);
        else if (dl && dl.state === 'error') parts.push(`<button type="button" class="btn btn-primary" data-update-action="start-update">${icon('download', 15)}重新下载</button>`);
        else parts.push(`<button type="button" class="btn btn-primary" data-update-action="start-update">${icon('download', 15)}立即更新</button>`);
      } else if (asset) {
        parts.push(`<a class="btn btn-primary" href="${esc(asset.download_url)}" target="_blank" rel="noopener">${icon('download', 15)}下载新版本</a>`);
      } else {
        parts.push(`<a class="btn btn-primary" href="${esc(latest.html_url || (repoUrl + '/releases'))}" target="_blank" rel="noopener">${icon('external', 15)}前往发布页面</a>`);
      }
      footer = `<div class="modal-foot-info">${icon('info', 15)}<span>更新不会影响已有产品数据（保存在本机数据目录）</span></div><div class="modal-foot-actions">${parts.join('')}</div>`;
    } else {
      body = `<div class="update-checking"><span class="spinner"></span><span>正在检查更新…</span></div>`;
      footer = `<div class="modal-foot-info"></div><div class="modal-foot-actions"><button type="button" class="btn" data-close-modal>关闭</button></div>`;
    }
    host.innerHTML = `${head}<div class="modal-body">${body}</div><div class="modal-footer">${footer}</div>`;
  }
  function handleUpdateAction(el) {
    const action = el.dataset.updateAction;
    if (action === 'check') { runUpdateCheck(el.dataset.force === '1'); return; }
    if (action === 'skip') {
      const latest = updateAvailableInfo();
      if (latest) {
        setSkippedUpdateVersion(latest.version);
        updateShellUpdateButton();
        toast(`已跳过 v${latest.version}，之后可随时点击左下角版本号手动检查更新`, 'info', 4400);
      }
      closeModal();
      return;
    }
    if (action === 'start-update') { startUpdateDownload(); return; }
    if (action === 'apply') { applyUpdate(); }
  }
  async function startUpdateDownload() {
    if (state.updateDownload && state.updateDownload.state === 'downloading') return;
    const targetVersion = (updateAvailableInfo() || {}).version || '';
    try {
      const st = await api('/api/update/download', { method: 'POST' });
      state.updateDownload = st;
      renderUpdateModal();
      if (st.state === 'downloading') startDownloadPolling();
    } catch (err) {
      state.updateDownload = { state: 'error', error: err.message || '无法开始下载更新', version: targetVersion, downloaded: 0, total: 0, percent: 0 };
      renderUpdateModal();
    }
  }
  function startDownloadPolling() {
    clearInterval(state.updatePollTimer);
    state.updatePollTimer = setInterval(async () => {
      const cur = state.updateDownload;
      if (!cur || cur.state !== 'downloading') {
        clearInterval(state.updatePollTimer);
        state.updatePollTimer = null;
        return;
      }
      try {
        const st = await api('/api/update/download');
        state.updateDownload = st;
        renderUpdateModal();
        if (st.state !== 'downloading') {
          clearInterval(state.updatePollTimer);
          state.updatePollTimer = null;
          if (st.state === 'ready') toast(`v${st.version} 更新包下载完成，可重启并安装`, 'success', 4200);
        }
      } catch (err) { /* 网络抖动：继续下一轮 */ }
    }, 350);
  }
  async function applyUpdate() {
    if (state.updateApplying) return;
    const target = (updateAvailableInfo() || {}).version || (state.updateDownload && state.updateDownload.version) || '';
    try {
      await api('/api/update/apply', { method: 'POST' });
    } catch (err) {
      toast(err.message || '启动更新失败', 'error', 5200);
      state.updateDownload = { state: 'error', error: err.message || '启动更新失败', version: target, downloaded: 0, total: 0, percent: 0 };
      renderUpdateModal();
      return;
    }
    state.updateApplying = true;
    state.updateApplyTarget = target;
    renderUpdateModal();
    trackRestartForUpdate(target);
  }
  function trackRestartForUpdate(targetVersion) {
    let attempts = 0;
    const maxAttempts = 70;
    const tick = async () => {
      if (!state.updateApplying) return;
      attempts += 1;
      try {
        const res = await fetch('/api/health', { cache: 'no-store' });
        if (res.ok) {
          const data = await res.json();
          if (data && targetVersion && data.version === targetVersion) {
            state.updateApplying = false;
            state.version = data.version;
            state.health = data;
            updateShellUpdateButton();
            toast(`已更新到 v${targetVersion}，页面即将刷新`, 'success', 3800);
            setTimeout(() => location.reload(), 950);
            return;
          }
        }
      } catch (err) { /* 服务重启中，继续等待 */ }
      if (attempts >= maxAttempts) {
        state.updateApplying = false;
        const message = `更新未在预期时间内完成：请手动重新打开软件；若版本仍为旧版，请前往发布页面下载 v${targetVersion} 安装包手动替换。`;
        state.updateDownload = { state: 'error', error: message, version: targetVersion, downloaded: 0, total: 0, percent: 0 };
        renderUpdateModal();
        return;
      }
      setTimeout(tick, 1500);
    };
    setTimeout(tick, 1200);
  }

  /* ============================================================
     全局初始化
     ============================================================ */
  function bindGlobal() {
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !state.updateApplying && document.getElementById('modal-root').innerHTML) closeModal();
    });
    const modalRoot = document.getElementById('modal-root');
    modalRoot.addEventListener('click', (e) => {
      const updateAct = e.target.closest('[data-update-action]');
      if (updateAct) { handleUpdateAction(updateAct); return; }
      if (e.target.closest('[data-close-modal]')) {
        if (state.updateApplying) return;
        closeModal();
      }
    });
    const updateBtn = document.getElementById('shell-update-btn');
    if (updateBtn) updateBtn.addEventListener('click', () => openUpdateModal());
    window.addEventListener('hashchange', () => {
      if (document.getElementById('modal-root').innerHTML) closeModal();
      route();
    });
  }

  function registerServiceWorker() {
    try {
      if (!('serviceWorker' in navigator)) return;
      const secure = location.protocol === 'https:' || ['localhost', '127.0.0.1'].includes(location.hostname);
      if (!secure) return; // 手机通过局域网 http://<IP> 访问时浏览器不提供 Service Worker，但页面与「添加到主屏幕」仍可用
      navigator.serviceWorker.register('/sw.js').catch(() => { /* 忽略：不影响主流程 */ });
    } catch (err) { /* ignore */ }
  }

  async function init() {
    bindGlobal();
    await refreshShell();
    await route();
    checkUpdateOnStartup();
    registerServiceWorker();
  }

  init();
})();
