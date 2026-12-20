"""通用小工具。"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

CN_TZ = timezone(timedelta(hours=8))

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_WINDOWS_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_URL_SAFE_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".avif"}


def safe_filename(name: str, max_length: int = 80, fallback: str = "tieba_thread") -> str:
    """把标题变成 Windows 上安全、可读的文件夹名。"""
    name = (name or "").strip()
    name = _INVALID_FILENAME_CHARS.sub("_", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        name = fallback
    if name.upper() in _RESERVED_WINDOWS_NAMES:
        name = f"_{name}"
    if len(name) > max_length:
        name = name[:max_length].rstrip(" .")
    return name or fallback


def unique_directory(parent: Path, base_name: str) -> Path:
    """如果目录已存在，自动追加时间戳/序号，避免覆盖旧结果。"""
    parent.mkdir(parents=True, exist_ok=True)
    candidate = parent / base_name
    if not candidate.exists():
        return candidate
    stamp = datetime.now(CN_TZ).strftime("%Y%m%d_%H%M%S")
    candidate = parent / f"{base_name}_{stamp}"
    counter = 2
    while candidate.exists():
        candidate = parent / f"{base_name}_{stamp}_{counter}"
        counter += 1
    return candidate


def timestamp_to_datetime(value: object) -> datetime | None:
    """贴吧时间戳（秒）转中国时区时间；非法值返回 None。"""
    try:
        ts = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if ts <= 0:
        return None
    try:
        return datetime.fromtimestamp(ts, tz=CN_TZ)
    except (OverflowError, OSError, ValueError):
        return None


def format_datetime(value: datetime | None, fmt: str = "%Y-%m-%d %H:%M") -> str:
    return value.strftime(fmt) if value else "时间未知"


def now_cn() -> datetime:
    return datetime.now(CN_TZ)


def human_size(num_bytes: int) -> str:
    value = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def guess_extension_from_url(url: str) -> str:
    """从 URL 路径猜扩展名，失败时返回 .jpg。"""
    path = url.split("?", 1)[0].split("#", 1)[0].lower()
    for suffix in _URL_SAFE_SUFFIXES:
        if path.endswith(suffix):
            return ".jpg" if suffix == ".jpeg" else suffix
    return ".jpg"


def guess_image_extension(data: bytes, url: str = "") -> str:
    """优先按文件头判断真实图片格式，其次看 URL。"""
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data.startswith(b"BM"):
        return ".bmp"
    if len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12] in (b"avif", b"avis"):
        return ".avif"
    return guess_extension_from_url(url)


def looks_like_image(data: bytes) -> bool:
    if len(data) < 32:
        return False
    if data.startswith(b"\xff\xd8\xff") or data.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if data.startswith((b"GIF87a", b"GIF89a")):
        return True
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    if data.startswith(b"BM"):
        return True
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return True
    return False


def shorten(text: str, length: int = 80) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= length else text[: length - 1] + "…"
