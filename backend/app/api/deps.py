"""API 依赖与响应工具。"""
from __future__ import annotations

from urllib.parse import quote

from fastapi import Request, Response

from ..container import Container


def get_container(request: Request) -> Container:
    return request.app.state.container


def download_headers(filename: str, fallback_ascii: str) -> dict[str, str]:
    ascii_name = fallback_ascii or "download.bin"
    encoded = quote(filename, safe="")
    return {"Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{encoded}"}


def binary_response(content: bytes, media_type: str, filename: str, fallback_ascii: str) -> Response:
    return Response(
        content=content,
        media_type=media_type,
        headers=download_headers(filename, fallback_ascii),
    )
