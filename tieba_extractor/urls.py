"""从各种贴吧链接/分享文本里解析 tid。"""

from __future__ import annotations

import re
import urllib.parse

_TIEBA_HOST_RE = re.compile(
    r"(?<![\w.-])(?:https?://)?(?:[\w-]+\.)*(?:tieba\.baidu\.com|tiebac\.baidu\.com|tieba\.com)"
    r"(?::\d+)?(?![\w.-])",
    re.IGNORECASE,
)
_TID_PATTERNS = (
    re.compile(r"/p/(\d{5,})", re.IGNORECASE),
    re.compile(r"[?&](?:tid|kz)=(\d{5,})", re.IGNORECASE),
)


class InvalidTiebaURL(ValueError):
    pass


def parse_tid(value: str) -> str:
    """支持完整链接、分享文本、纯数字 tid。"""
    if not value or not str(value).strip():
        raise InvalidTiebaURL("请提供贴吧帖子链接或 tid。")

    text = urllib.parse.unquote(str(value)).strip()
    if re.fullmatch(r"\d{5,}", text):
        return text
    # 分享文本里可能夹着说明文字，先确认它确实包含贴吧域名，避免误识别
    # 其他网站的 /p/123456。
    host_match = _TIEBA_HOST_RE.search(text)
    if not host_match:
        raise InvalidTiebaURL(f"无法从输入中识别贴吧 tid：{value!r}")
    tieba_text = text[host_match.start() :]
    for pattern in _TID_PATTERNS:
        match = pattern.search(tieba_text)
        if match:
            return match.group(1)
    raise InvalidTiebaURL(f"无法从输入中识别贴吧 tid：{value!r}")


def canonical_thread_url(tid: str) -> str:
    return f"https://tieba.baidu.com/p/{tid}"


def canonical_lz_url(tid: str) -> str:
    return f"https://tieba.baidu.com/p/{tid}?see_lz=1"
