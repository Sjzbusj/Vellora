"""应用依赖容器：集中构建数据库、仓储、服务。"""
from __future__ import annotations

from dataclasses import dataclass

from .config import Settings
from .database import Database
from .repositories.import_repository import ImportRepository
from .repositories.product_repository import ProductRepository
from .repositories.report_repository import ReportRepository
from .repositories.score_repository import ScoreRepository
from .services.ai_report_service import AIReportService
from .services.ai_settings_service import AISettingsService
from .services.export_service import ExportService
from .services.import_service import ImportService
from .services.profit_service import ProfitService
from .services.product_service import ProductService
from .services.rules_service import RulesService
from .services.scoring_service import ScoringService
from .services.update_service import UpdateService


@dataclass
class Container:
    settings: Settings
    db: Database
    rules: RulesService
    product_repo: ProductRepository
    score_repo: ScoreRepository
    report_repo: ReportRepository
    import_repo: ImportRepository
    product_service: ProductService
    ai_service: AIReportService
    ai_settings: AISettingsService
    import_service: ImportService
    export_service: ExportService
    update_service: UpdateService


def build_container(settings: Settings) -> Container:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    settings.export_dir.mkdir(parents=True, exist_ok=True)
    settings.template_dir.mkdir(parents=True, exist_ok=True)

    db = Database(settings.db_path, settings.migrations_dir)
    db.migrate()

    rules = RulesService(settings.rules_path)
    rules.load()  # 启动时快速失败，避免带着坏规则运行

    product_repo = ProductRepository(db)
    score_repo = ScoreRepository(db)
    report_repo = ReportRepository(db)
    import_repo = ImportRepository(db)

    profit_service = ProfitService()
    scoring_service = ScoringService(rules, profit_service)
    product_service = ProductService(db, product_repo, score_repo, scoring_service)
    # AI 配置：环境变量为底，页面「AI 设置」保存到本机 JSON 的值优先
    ai_settings = AISettingsService(settings)
    ai_service = AIReportService(
        ai_settings.effective(),
        db,
        product_repo,
        score_repo,
        report_repo,
        scoring_service,
        rules,
        ai_settings=ai_settings,
    )
    import_service = ImportService(db, product_repo, score_repo, import_repo, scoring_service)
    export_service = ExportService(product_repo, rules)
    update_service = UpdateService(settings)

    return Container(
        settings=settings,
        db=db,
        rules=rules,
        product_repo=product_repo,
        score_repo=score_repo,
        report_repo=report_repo,
        import_repo=import_repo,
        product_service=product_service,
        ai_service=ai_service,
        ai_settings=ai_settings,
        import_service=import_service,
        export_service=export_service,
        update_service=update_service,
    )
