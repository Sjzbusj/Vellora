"""Excel/CSV 导入、模板下载、导入批次与汇总评分表导出接口。"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, File, UploadFile, status

from ..container import Container
from ..schemas.ai import ImportBatchOut, ImportResult
from .deps import binary_response, get_container

router = APIRouter(prefix="/api", tags=["import-export"])

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def _read_upload(file: UploadFile) -> tuple[str, bytes]:
    content = await file.read()
    return file.filename or "upload.xlsx", content


@router.get("/import/template")
def download_template(container: Container = Depends(get_container)):
    content = container.export_service.build_import_template()
    return binary_response(
        content,
        XLSX_MEDIA_TYPE,
        "产品导入模板.xlsx",
        "product_import_template.xlsx",
    )


@router.post("/import/preview", response_model=ImportResult)
async def preview_import(file: UploadFile = File(...), container: Container = Depends(get_container)):
    filename, content = await _read_upload(file)
    return container.import_service.process(filename, content, dry_run=True)


@router.post("/import/commit", response_model=ImportResult, status_code=status.HTTP_201_CREATED)
async def commit_import(file: UploadFile = File(...), container: Container = Depends(get_container)):
    filename, content = await _read_upload(file)
    return container.import_service.process(filename, content, dry_run=False)


@router.get("/import/batches", response_model=list[ImportBatchOut])
def list_import_batches(container: Container = Depends(get_container)):
    return container.import_service.list_batches(limit=20)


@router.get("/export/scores.xlsx")
def export_scores(container: Container = Depends(get_container)):
    content = container.export_service.export_scores_summary()
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    return binary_response(
        content,
        XLSX_MEDIA_TYPE,
        f"选品评分表_{stamp}.xlsx",
        f"selection_scores_{stamp}.xlsx",
    )
