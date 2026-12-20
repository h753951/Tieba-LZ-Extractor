"""百度贴吧 PC 网页接口的签名算法。

接口：POST https://tieba.baidu.com/c/f/pb/page_pc
签名：把参数按 key 升序拼成 ``k=vk2=v2...``，末尾接固定盐，再取 MD5。
该算法来自贴吧 PC 端当前前端代码，仅用于正常频率地读取公开帖子。
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

PC_SIGN_SALT = "36770b1f34c9bbf2e7d1a99d2b82fa9e"
_EXCLUDED_KEYS = {"sign", "sig"}


def build_sign(params: Mapping[str, Any]) -> str:
    parts: list[str] = []
    for key in sorted(params.keys()):
        if key in _EXCLUDED_KEYS:
            continue
        value = params[key]
        if value is None:
            continue
        parts.append(f"{key}={value}")
    raw = "".join(parts) + PC_SIGN_SALT
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def with_sign(params: Mapping[str, Any]) -> dict[str, Any]:
    result = {k: v for k, v in params.items() if k not in _EXCLUDED_KEYS}
    result["sign"] = build_sign(result)
    return result
