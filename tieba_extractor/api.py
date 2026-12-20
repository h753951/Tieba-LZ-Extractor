"""贴吧 page_pc 接口客户端。"""

from __future__ import annotations

import json
import random
import time
from typing import Any, Callable

from .http_client import BaseHttpClient
from .signer import with_sign

PAGE_API = "https://tieba.baidu.com/c/f/pb/page_pc"


class TiebaAPIError(RuntimeError):
    def __init__(self, message: str, code: int = 0) -> None:
        super().__init__(message)
        self.code = code


class TiebaAPI:
    def __init__(
        self,
        client: BaseHttpClient,
        delay: float = 0.8,
        max_pages: int = 200,
        progress: Callable[[str], None] | None = None,
    ) -> None:
        self.client = client
        self.delay = max(0.0, delay)
        self.max_pages = max(1, max_pages)
        self.progress = progress or (lambda _message: None)

    def _params(self, tid: str, pn: int) -> dict[str, Any]:
        return with_sign(
            {
                "pn": pn,
                "lz": 1,  # 只看楼主
                "r": 2,
                "mark_type": 0,
                "back": 0,
                "fr": "",
                "kz": tid,
                "session_request_times": 1,
                "subapp_type": "pc",
                "_client_type": 20,
            }
        )

    def fetch_page(self, tid: str, pn: int = 1) -> dict[str, Any]:
        params = self._params(tid, pn)
        referer = f"https://tieba.baidu.com/p/{tid}?see_lz=1"
        response = self.client.post_form(
            PAGE_API,
            params,
            headers={"Referer": referer},
        )

        if response.status != 200:
            snippet = response.text[:160].replace("\n", " ")
            raise TiebaAPIError(f"贴吧接口 HTTP {response.status}：{snippet or '无响应内容'}", response.status)

        try:
            payload = json.loads(response.text)
        except json.JSONDecodeError as exc:
            snippet = response.text[:160].replace("\n", " ")
            raise TiebaAPIError(
                "贴吧接口没有返回 JSON，可能触发了百度安全验证。"
                f"响应片段：{snippet!r}"
            ) from exc
        if not isinstance(payload, dict):
            raise TiebaAPIError("贴吧接口返回了意料之外的数据结构。")

        try:
            code = int(payload.get("error_code") or 0)
        except (TypeError, ValueError):
            code = 0
        if code != 0:
            message = payload.get("error_msg") or "未知错误"
            hint = ""
            if code in (110001, 110002):
                hint = "（通常是签名/风控问题；可尝试更新项目，或改用 --browser 模式）"
            raise TiebaAPIError(f"贴吧接口错误 {code}：{message}{hint}", code)

        page_info = payload.get("page") or {}
        if not payload.get("thread") and not payload.get("first_floor") and not payload.get("post_list"):
            raise TiebaAPIError("贴吧接口返回了空数据，帖子可能已删除或需要登录。")
        try:
            returned_page = int(page_info.get("current_page") or pn)
        except (TypeError, ValueError):
            returned_page = pn
        if returned_page != pn:
            # 不致命，但记录下来方便排查。
            self.progress(f"提示：请求第 {pn} 页，接口返回第 {returned_page} 页。")
        return payload

    def fetch_thread(self, tid: str) -> list[dict[str, Any]]:
        self.progress("正在读取第 1 页……")
        first = self.fetch_page(tid, 1)
        page_info = first.get("page") or {}
        total_pages = max(1, int(page_info.get("total_page") or 1))
        if total_pages > self.max_pages:
            self.progress(
                f"帖子共有 {total_pages} 页，超过 --max-pages {self.max_pages}，只提取前 {self.max_pages} 页。"
            )
            total_pages = self.max_pages

        pages = [first]
        pn = 2
        while pn <= total_pages:
            self.progress(f"正在读取第 {pn}/{total_pages} 页……")
            if self.delay:
                time.sleep(self.delay + random.uniform(0.05, 0.35))
            page = self.fetch_page(tid, pn)
            pages.append(page)
            page_info = page.get("page") or {}
            returned_total = max(1, int(page_info.get("total_page") or total_pages))
            if returned_total < total_pages:
                total_pages = returned_total
            if page_info.get("has_more") == 0 and pn >= total_pages:
                break
            pn += 1
        return pages
