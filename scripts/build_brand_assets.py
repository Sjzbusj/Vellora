"""从 brand/vellora-logo-source.jpg 生成品牌素材。

用法：
    .venv\\Scripts\\python.exe scripts/build_brand_assets.py

依赖 Pillow（仅重新生成 logo 素材时需要；运行软件本身不需要）。
生成物（已随仓库提交，无需每次运行）：
    brand/vellora-logo-dark.png            透明底、原始藏蓝+亮绿（浅色背景用）
    brand/vellora-logo-light.png           透明底、藏蓝替换为暖白（深色侧边栏用）
    brand/vellora-mark-dark.png / -light   仅图标（mark）
    backend/app/static/brand/vellora-logo-light.png   网页侧边栏使用（高度 96，2x）
    backend/app/static/favicon.png         64×64 圆角方块图标（奶油底 + 原始图标）
    docs/assets/vellora-logo.png           文档/README 用（白底带留白）

处理思路：原图为白底 JPEG。对每个像素，分别按「白底→藏蓝」「白底→亮绿」两条直线做投影，
估算不透明度与残差，取残差更小的一类作为前景基色并还原 alpha，从而去掉白底且不留白边。
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw


def _force_utf8_console() -> None:
    """Windows 控制台 / GitHub Actions 默认 cp1252 时 print 中文会抛 UnicodeEncodeError；统一改用 UTF-8。"""
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


_force_utf8_console()

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "brand" / "vellora-logo-source.jpg"
BRAND_DIR = ROOT / "brand"
STATIC_DIR = ROOT / "backend" / "app" / "static"
STATIC_BRAND_DIR = STATIC_DIR / "brand"
STATIC_ICONS_DIR = STATIC_DIR / "icons"
DOCS_ASSETS_DIR = ROOT / "docs" / "assets"

BG = (253.0, 253.0, 253.0)
NAVY = (30.0, 38.0, 100.0)
GREEN = (82.0, 247.0, 152.0)
LIGHT_INK = (243.0, 237.0, 224.0)   # 深色背景上的藏蓝替代色（暖白）
RESIDUAL_LIMIT = 55.0               # 残差大于该值视为非白底混色，直接取最近基色
ALPHA_FLOOR = 0.07                  # 低于该 alpha 的 JPEG 噪点直接透明


def _project(c: tuple[int, int, int], base: tuple[float, float, float]) -> tuple[float, float]:
    """把像素 c 投影到 白底→base 的连线上，返回 (alpha, 残差)。"""
    vx, vy, vz = BG[0] - base[0], BG[1] - base[1], BG[2] - base[2]
    wx, wy, wz = BG[0] - c[0], BG[1] - c[1], BG[2] - c[2]
    denom = vx * vx + vy * vy + vz * vz
    alpha = (wx * vx + wy * vy + wz * vz) / denom
    if alpha < 0.0:
        alpha = 0.0
    elif alpha > 1.0:
        alpha = 1.0
    rx, ry, rz = wx - alpha * vx, wy - alpha * vy, wz - alpha * vz
    return alpha, math.sqrt(rx * rx + ry * ry + rz * rz)


def _classify(c: tuple[int, int, int]) -> tuple[str, float]:
    """返回 (基色类型 'navy' | 'green', alpha)。"""
    alpha_n, res_n = _project(c, NAVY)
    alpha_g, res_g = _project(c, GREEN)
    if res_n <= res_g:
        kind, alpha, res = "navy", alpha_n, res_n
    else:
        kind, alpha, res = "green", alpha_g, res_g
    if res > RESIDUAL_LIMIT:
        dn = sum((c[i] - NAVY[i]) ** 2 for i in range(3))
        dg = sum((c[i] - GREEN[i]) ** 2 for i in range(3))
        return ("navy" if dn <= dg else "green"), 1.0
    if alpha < ALPHA_FLOOR:
        return kind, 0.0
    if alpha > 0.97:
        alpha = 1.0
    return kind, alpha


def _build_layers(source: Image.Image) -> tuple[Image.Image, Image.Image, Image.Image]:
    """返回 (dark RGBA, light RGBA, alpha 掩码 L)。"""
    width, height = source.size
    rgb = source.convert("RGB")
    pixels = rgb.load()
    dark = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    light = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    mask = Image.new("L", (width, height), 0)
    dpx, lpx, mpx = dark.load(), light.load(), mask.load()
    for y in range(height):
        for x in range(width):
            kind, alpha = _classify(pixels[x, y])
            if alpha <= 0.0:
                continue
            a = int(round(alpha * 255))
            mpx[x, y] = a
            base_dark = NAVY if kind == "navy" else GREEN
            base_light = LIGHT_INK if kind == "navy" else GREEN
            dpx[x, y] = (int(base_dark[0]), int(base_dark[1]), int(base_dark[2]), a)
            lpx[x, y] = (int(base_light[0]), int(base_light[1]), int(base_light[2]), a)
    return dark, light, mask


def _trim(image: Image.Image, mask: Image.Image) -> tuple[Image.Image, Image.Image, tuple[int, int, int, int]]:
    bbox = mask.getbbox()
    if not bbox:
        raise RuntimeError("Logo 源图里没有检测到内容，请检查 brand/vellora-logo-source.jpg")
    return image.crop(bbox), mask.crop(bbox), bbox


def _find_split(mask: Image.Image) -> int:
    """找出图标(mark)与文字(wordmark)之间的空白列，返回分割 x（相对裁剪后图像）。"""
    width, height = mask.size
    px = mask.load()
    empty: list[tuple[int, int]] = []
    start = None
    limit = int(width * 0.45)
    for x in range(limit):
        col_has = any(px[x, y] > 8 for y in range(height))
        if not col_has and start is None:
            start = x
        elif col_has and start is not None:
            empty.append((start, x - 1))
            start = None
    if start is not None:
        empty.append((start, limit - 1))
    if not empty:
        raise RuntimeError("未能识别图标与文字的分割位置")
    gap_start, gap_end = max(empty, key=lambda item: item[1] - item[0])
    return (gap_start + gap_end) // 2


def _resize_height(image: Image.Image, height: int) -> Image.Image:
    width = max(1, int(round(image.width * height / image.height)))
    return image.resize((width, height), Image.LANCZOS)


def _rounded_tile(mark_dark: Image.Image, size: int = 256, *, radius_ratio: float = 0.24, mark_ratio: float = 0.62) -> Image.Image:
    """奶油底方块 + 原始图标：radius_ratio=0 为满铺（maskable / apple-touch），>0 为圆角（favicon / PWA 图标）。"""
    tile = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    fill = (250, 247, 240, 255)
    if radius_ratio > 0:
        draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=int(size * radius_ratio), fill=fill)
    else:
        draw.rectangle((0, 0, size - 1, size - 1), fill=fill)
    target_h = int(size * mark_ratio)
    mark = _resize_height(mark_dark, target_h)
    if mark.width > int(size * 0.76):
        mark = mark.resize((int(size * 0.76), mark.height), Image.LANCZOS)
    pos = ((size - mark.width) // 2, (size - mark.height) // 2)
    tile.alpha_composite(mark, pos)
    return tile


def _logo_on_white(logo_dark: Image.Image, height: int = 260, pad: int = 40) -> Image.Image:
    logo = _resize_height(logo_dark, height)
    canvas = Image.new("RGB", (logo.width + pad * 2, logo.height + pad * 2), (255, 255, 255))
    canvas.paste(logo, (pad, pad), logo)
    return canvas


def main() -> None:
    if not SRC.exists():
        raise SystemExit(f"找不到 Logo 源图：{SRC}")
    BRAND_DIR.mkdir(parents=True, exist_ok=True)
    STATIC_BRAND_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    source = Image.open(SRC)
    dark, light, mask = _build_layers(source)
    print("已还原透明通道：", source.size)

    # 裁剪到内容区域
    dark_trim = dark.crop(mask.getbbox())
    light_trim = light.crop(mask.getbbox())
    mask_trim = mask.crop(mask.getbbox())
    split = _find_split(mask_trim)
    print(f"裁剪尺寸 {dark_trim.size}，图标/文字分割线 x={split}")

    mark_dark = dark_trim.crop((0, 0, split, dark_trim.height))
    mark_dark = mark_dark.crop(mark_dark.getbbox() or (0, 0, mark_dark.width, mark_dark.height))
    mark_light = light_trim.crop((0, 0, split, light_trim.height))
    mark_light = mark_light.crop(mark_light.getbbox() or (0, 0, mark_light.width, mark_light.height))

    outputs: list[tuple[Path, Image.Image]] = []

    # 品牌源素材（透明底，高度 240 适合文档/演示）
    outputs.append((BRAND_DIR / "vellora-logo-dark.png", _resize_height(dark_trim, 240)))
    outputs.append((BRAND_DIR / "vellora-logo-light.png", _resize_height(light_trim, 240)))
    outputs.append((BRAND_DIR / "vellora-mark-dark.png", _resize_height(mark_dark, 256)))
    outputs.append((BRAND_DIR / "vellora-mark-light.png", _resize_height(mark_light, 256)))

    # 网页侧边栏：深色背景用暖白版，高度 96（2x 显示）
    sidebar_logo = _resize_height(light_trim, 96)
    outputs.append((STATIC_BRAND_DIR / "vellora-logo-light.png", sidebar_logo))

    # favicon：奶油底圆角方块 + 原始藏蓝/亮绿图标
    tile = _rounded_tile(mark_dark, 256).resize((64, 64), Image.LANCZOS)
    outputs.append((STATIC_DIR / "favicon.png", tile))

    # PWA / 手机主屏幕图标（iPhone 与 Android「添加到主屏幕」使用）
    STATIC_ICONS_DIR.mkdir(parents=True, exist_ok=True)
    icon_master = _rounded_tile(mark_dark, 512, radius_ratio=0.24, mark_ratio=0.62)
    outputs.append((STATIC_ICONS_DIR / "icon-512.png", icon_master))
    outputs.append((STATIC_ICONS_DIR / "icon-192.png", icon_master.resize((192, 192), Image.LANCZOS)))
    maskable = _rounded_tile(mark_dark, 512, radius_ratio=0.0, mark_ratio=0.56)
    outputs.append((STATIC_ICONS_DIR / "icon-maskable-512.png", maskable))
    apple = _rounded_tile(mark_dark, 360, radius_ratio=0.0, mark_ratio=0.62).resize((180, 180), Image.LANCZOS)
    outputs.append((STATIC_ICONS_DIR / "apple-touch-icon.png", apple))

    # 文档/README：白底带留白
    outputs.append((DOCS_ASSETS_DIR / "vellora-logo.png", _logo_on_white(dark_trim, 260, 40)))

    for path, image in outputs:
        image.save(path, "PNG", optimize=True)
        print(f"已生成 {path.relative_to(ROOT)}  {image.size[0]}×{image.size[1]}  {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
