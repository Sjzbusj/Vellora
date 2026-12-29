"""FastAPI 应用入口。"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import routes_import_export, routes_meta, routes_products, routes_reports, routes_update
from .config import Settings, get_settings, resource_root
from .container import build_container
from .errors import DomainError
from .version import APP_NAME, APP_TAGLINE, VERSION

STATIC_DIR = resource_root() / "backend" / "app" / "static"


def _translate_validation_error(err: dict) -> str:
    kind = err.get("type", "")
    ctx = err.get("ctx") or {}
    if kind == "missing":
        return "必填项不能为空"
    if kind == "greater_than":
        return f"必须大于 {ctx.get('gt')}"
    if kind == "greater_than_equal":
        return f"必须大于等于 {ctx.get('ge')}"
    if kind == "less_than_equal":
        return f"必须小于等于 {ctx.get('le')}"
    if kind == "less_than":
        return f"必须小于 {ctx.get('lt')}"
    if kind == "string_too_short":
        return f"长度不能少于 {ctx.get('min_length')} 个字符"
    if kind == "string_too_long":
        return f"长度不能超过 {ctx.get('max_length')} 个字符"
    if kind in {"decimal_parsing", "decimal_max_digits", "decimal_max_places", "float_parsing", "int_parsing", "int_from_float"}:
        return "数值格式不正确"
    if kind == "bool_parsing":
        return "必须为布尔值"
    if kind == "extra_forbidden":
        return "不支持的字段"
    if kind in {"literal_error", "enum"}:
        return "取值不在允许范围内"
    if kind == "json_invalid":
        return "请求体不是合法 JSON"
    if kind == "value_error":
        return str(err.get("msg", "字段校验失败")).replace("Value error, ", "")
    return str(err.get("msg", "字段校验失败"))


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title=f"{APP_NAME} {APP_TAGLINE}",
        description=f"{APP_NAME} · 本地优先的跨境电商选品软件：硬性门槛、八维评分、Decimal 利润测算、Excel 导入导出、AI 选品报告与应用内更新。",
        version=VERSION,
    )
    app.state.container = build_container(settings)

    @app.exception_handler(DomainError)
    async def handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code, "errors": exc.details},
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = []
        for err in exc.errors():
            loc = [str(part) for part in err.get("loc", []) if part not in ("body", "query", "path")]
            errors.append({"field": ".".join(loc), "message": _translate_validation_error(err)})
        return JSONResponse(
            status_code=422,
            content={"detail": "输入校验失败", "code": "validation_error", "errors": errors[:50]},
        )

    app.include_router(routes_meta.router)
    app.include_router(routes_products.router)
    app.include_router(routes_reports.router)
    app.include_router(routes_import_export.router)
    app.include_router(routes_update.router)

    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "index.html",
            media_type="text/html; charset=utf-8",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon() -> FileResponse:
        return FileResponse(STATIC_DIR / "favicon.png", media_type="image/png")

    @app.get("/manifest.webmanifest", include_in_schema=False)
    async def web_manifest() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "manifest.webmanifest",
            media_type="application/manifest+json",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/sw.js", include_in_schema=False)
    async def service_worker() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "sw.js",
            media_type="application/javascript; charset=utf-8",
            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
        )

    return app


app = create_app()
