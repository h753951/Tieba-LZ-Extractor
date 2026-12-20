"""可选的浏览器模式。

有些网络环境会被百度安全验证拦截。这个模式会打开本机 Chrome/Edge，
让用户在窗口里完成一次验证，然后在浏览器上下文里调用贴吧接口。
需要额外安装 playwright（见 requirements-browser.txt）。
"""

from __future__ import annotations

import os
import shutil
import urllib.parse
from pathlib import Path
from typing import Any, Callable

from .http_client import DEFAULT_USER_AGENT, HttpResponse


class BrowserUnavailable(RuntimeError):
    pass


class BrowserSecurityCheck(RuntimeError):
    pass


def _find_browser() -> str | None:
    env_path = os.environ.get("TIEBA_BROWSER_PATH", "").strip()
    if env_path and Path(env_path).is_file():
        return env_path

    candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
        Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
        / "Microsoft/Edge/Application/msedge.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    for name in ("chrome", "chrome.exe", "msedge", "msedge.exe"):
        found = shutil.which(name)
        if found:
            return found
    return None


class BrowserHttpClient:
    """在已打开的真实浏览器里执行同源 fetch，接口签名仍由 Python 计算。"""

    def __init__(
        self,
        headless: bool = False,
        wait_seconds: int = 180,
        progress: Callable[[str], None] | None = None,
    ) -> None:
        self.headless = headless
        self.wait_seconds = max(0, wait_seconds)
        self.progress = progress or (lambda _message: None)
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None

    def __enter__(self) -> "BrowserHttpClient":
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise BrowserUnavailable(
                "浏览器模式需要 playwright。请先运行：py -m pip install -r requirements-browser.txt"
            ) from exc

        self._playwright = sync_playwright().start()
        executable = _find_browser()
        launch_kwargs: dict[str, Any] = {
            "headless": self.headless,
            "args": ["--disable-blink-features=AutomationControlled"],
        }
        if executable:
            launch_kwargs["executable_path"] = executable
        try:
            self._browser = self._playwright.chromium.launch(**launch_kwargs)
        except Exception as exc:
            self.close()
            raise BrowserUnavailable(
                "启动浏览器失败。请确认已安装 Chrome/Edge，或安装 Playwright 浏览器。"
                f"原始错误：{exc}"
            ) from exc

        self._context = self._browser.new_context(
            user_agent=DEFAULT_USER_AGENT,
            locale="zh-CN",
            viewport={"width": 1366, "height": 900},
        )
        self._page = self._context.new_page()
        self._page.set_default_timeout(60_000)
        self._page.goto("https://tieba.baidu.com/", wait_until="domcontentloaded", timeout=60_000)
        self._ensure_not_blocked()
        return self

    def _is_security_page(self) -> bool:
        assert self._page is not None
        try:
            title = self._page.title()
        except Exception:
            return True
        if "百度安全验证" in title:
            return True
        try:
            body = self._page.inner_text("body", timeout=2_000)
        except Exception:
            body = ""
        return "百度安全验证" in body or "请完成下方验证" in body

    def _ensure_not_blocked(self) -> None:
        if not self._is_security_page():
            self.progress("浏览器已就绪。")
            return
        if self.headless:
            raise BrowserSecurityCheck(
                "无头浏览器触发了百度安全验证。请去掉 --headless，改为有窗口模式后手动完成验证。"
            )
        self.progress(
            f"检测到百度安全验证，请在打开的浏览器窗口里完成验证（最多等待 {self.wait_seconds} 秒）……"
        )
        assert self._page is not None
        elapsed = 0
        while elapsed < self.wait_seconds:
            self._page.wait_for_timeout(2_000)
            elapsed += 2
            if not self._is_security_page():
                self.progress("验证完成，继续提取。")
                return
        raise BrowserSecurityCheck(
            "等待百度安全验证超时。请重新运行，并在浏览器窗口里完成验证后保持窗口打开。"
        )

    def post_form(
        self,
        url: str,
        data: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> HttpResponse:
        if self._page is None:
            raise BrowserUnavailable("浏览器尚未启动。")
        parsed = urllib.parse.urlparse(url)
        path = parsed.path
        if parsed.query:
            path += "?" + parsed.query
        body = urllib.parse.urlencode(data)
        script = """
        async ({ path, body }) => {
            const response = await fetch(path, {
                method: 'POST',
                credentials: 'include',
                headers: {
                    'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
                    'Accept': 'application/json, text/plain, */*',
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body
            });
            const text = await response.text();
            return { status: response.status, text, contentType: response.headers.get('content-type') || '' };
        }
        """
        try:
            result = self._page.evaluate(script, {"path": path, "body": body})
        except Exception as exc:
            raise BrowserUnavailable(f"浏览器内请求失败：{exc}") from exc

        status = int(result.get("status", 0))
        text = str(result.get("text", ""))
        if status == 200 and text.lstrip().startswith("<"):
            # 被跳转到了验证页，接口没有返回 JSON。
            raise BrowserSecurityCheck("接口返回了网页而不是 JSON，可能再次触发了百度安全验证。")
        return HttpResponse(
            status=status,
            body=text.encode("utf-8"),
            content_type=str(result.get("contentType", "")),
            url=url,
        )

    def get_bytes(self, url: str, headers: dict[str, str] | None = None) -> HttpResponse:
        raise BrowserUnavailable("浏览器模式只负责接口请求，图片下载请使用 HTTP 客户端。")

    def close(self) -> None:
        for obj in (self._context, self._browser):
            try:
                if obj is not None:
                    obj.close()
            except Exception:
                pass
        if self._playwright is not None:
            try:
                self._playwright.stop()
            except Exception:
                pass
        self._context = None
        self._browser = None
        self._page = None
        self._playwright = None

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
