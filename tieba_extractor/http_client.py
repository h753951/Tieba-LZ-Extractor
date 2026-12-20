"""HTTP 访问层。

优先调用系统自带的 curl：它在 Windows 上通常可用，而且 TLS 指纹更接近
浏览器，能避开部分“Python requests 直接超时”的贴吧风控。没有 curl 时
自动退回标准库 urllib。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

_RETRY_STATUS = {429, 500, 502, 503, 504}


class HttpError(RuntimeError):
    """网络层错误。"""

    def __init__(self, message: str, status: int = 0, body: bytes = b"") -> None:
        super().__init__(message)
        self.status = status
        self.body = body


@dataclass
class HttpResponse:
    status: int
    body: bytes
    content_type: str = ""
    url: str = ""

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


class BaseHttpClient:
    def post_form(
        self,
        url: str,
        data: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> HttpResponse:
        raise NotImplementedError

    def get_bytes(
        self,
        url: str,
        headers: dict[str, str] | None = None,
    ) -> HttpResponse:
        raise NotImplementedError


class CurlHttpClient(BaseHttpClient):
    def __init__(
        self,
        timeout: float = 30,
        retries: int = 3,
        user_agent: str = DEFAULT_USER_AGENT,
        cookie: str = "",
        referer: str = "https://tieba.baidu.com/",
    ) -> None:
        self.timeout = timeout
        self.retries = max(0, retries)
        self.user_agent = user_agent
        self.cookie = _clean_cookie(cookie)
        self.referer = referer
        self.curl = shutil.which("curl") or "curl"

    def _base_args(self, url: str) -> list[str]:
        args = [
            self.curl,
            "--silent",
            "--show-error",
            "--location",
            "--connect-timeout",
            "15",
            "--max-time",
            str(max(10, int(self.timeout))),
            "-A",
            self.user_agent,
            "-H",
            "Accept-Language: zh-CN,zh;q=0.9",
        ]
        if self.cookie:
            args.extend(["-H", f"Cookie: {self.cookie}"])
        return args

    def _run(self, method: str, url: str, data: bytes | None, headers: dict[str, str] | None) -> HttpResponse:
        args = self._base_args(url)
        merged_headers = {"Referer": self.referer, **(headers or {})}
        for key, value in merged_headers.items():
            args.extend(["-H", f"{key}: {value}"])
        if method == "POST":
            args.extend(["--request", "POST", "--data-binary", "@-"])
        args.extend(["--write-out", "\n%{http_code}\n%{content_type}", url])

        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                proc = subprocess.run(
                    args,
                    input=data if method == "POST" else None,
                    capture_output=True,
                    timeout=self.timeout + 15,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                last_error = exc
                if attempt < self.retries:
                    time.sleep(min(2.0 * (attempt + 1), 6.0))
                    continue
                raise HttpError(f"curl 请求失败：{exc}") from exc

            if proc.returncode != 0:
                stderr = proc.stderr.decode("utf-8", errors="replace").strip()
                last_error = HttpError(f"curl 返回码 {proc.returncode}：{stderr[:300]}")
                if attempt < self.retries:
                    time.sleep(min(2.0 * (attempt + 1), 6.0))
                    continue
                raise last_error

            body, status, content_type = _split_curl_output(proc.stdout)
            if status in _RETRY_STATUS and attempt < self.retries:
                time.sleep(min(2.0 * (attempt + 1), 6.0))
                continue
            return HttpResponse(status=status, body=body, content_type=content_type, url=url)

        raise HttpError(f"请求失败：{last_error}")

    def post_form(
        self,
        url: str,
        data: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> HttpResponse:
        encoded = urllib.parse.urlencode(data).encode("utf-8")
        merged = {
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            "Accept": "application/json, text/plain, */*",
            "X-Requested-With": "XMLHttpRequest",
            **(headers or {}),
        }
        return self._run("POST", url, encoded, merged)

    def get_bytes(
        self,
        url: str,
        headers: dict[str, str] | None = None,
    ) -> HttpResponse:
        merged = {"Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8", **(headers or {})}
        return self._run("GET", url, None, merged)


class UrllibHttpClient(BaseHttpClient):
    """curl 不可用时的保底实现。"""

    def __init__(
        self,
        timeout: float = 30,
        retries: int = 3,
        user_agent: str = DEFAULT_USER_AGENT,
        cookie: str = "",
        referer: str = "https://tieba.baidu.com/",
    ) -> None:
        self.timeout = timeout
        self.retries = max(0, retries)
        self.user_agent = user_agent
        self.cookie = _clean_cookie(cookie)
        self.referer = referer

    def _request(
        self,
        method: str,
        url: str,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> HttpResponse:
        merged = {
            "User-Agent": self.user_agent,
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": self.referer,
        }
        if self.cookie:
            merged["Cookie"] = self.cookie
        merged.update(headers or {})

        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            try:
                request = urllib.request.Request(url, data=data, headers=merged, method=method)
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    body = response.read()
                    status = getattr(response, "status", 200)
                    content_type = response.headers.get("Content-Type", "")
                    if status in _RETRY_STATUS and attempt < self.retries:
                        time.sleep(min(2.0 * (attempt + 1), 6.0))
                        continue
                    return HttpResponse(status, body, content_type, url)
            except urllib.error.HTTPError as exc:
                body = exc.read() if exc.fp else b""
                if exc.code in _RETRY_STATUS and attempt < self.retries:
                    time.sleep(min(2.0 * (attempt + 1), 6.0))
                    continue
                return HttpResponse(exc.code, body, exc.headers.get("Content-Type", "") if exc.headers else "", url)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = exc
                if attempt < self.retries:
                    time.sleep(min(2.0 * (attempt + 1), 6.0))
                    continue
                raise HttpError(f"网络请求失败：{exc}") from exc
        raise HttpError(f"请求失败：{last_error}")

    def post_form(
        self,
        url: str,
        data: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> HttpResponse:
        encoded = urllib.parse.urlencode(data).encode("utf-8")
        merged = {
            "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
            "Accept": "application/json, text/plain, */*",
            "X-Requested-With": "XMLHttpRequest",
            **(headers or {}),
        }
        return self._request("POST", url, encoded, merged)

    def get_bytes(
        self,
        url: str,
        headers: dict[str, str] | None = None,
    ) -> HttpResponse:
        merged = {"Accept": "image/*,*/*;q=0.8", **(headers or {})}
        return self._request("GET", url, None, merged)


def _split_curl_output(output: bytes) -> tuple[bytes, int, str]:
    # -w 在 body 之后追加 "\n状态码\nContent-Type"；body 本身可以包含换行，
    # 因此从右侧只切两刀。
    lines = output.rsplit(b"\n", 2)
    if len(lines) != 3:
        return output, 0, ""
    body, status_bytes, content_type_bytes = lines
    try:
        status = int(status_bytes.strip() or b"0")
    except ValueError:
        status = 0
    content_type = content_type_bytes.decode("latin-1", errors="replace").strip()
    return body, status, content_type


def _clean_cookie(cookie: str) -> str:
    return " ".join((cookie or "").replace("\r", " ").replace("\n", " ").split())


def make_http_client(
    timeout: float = 30,
    retries: int = 3,
    cookie: str = "",
    prefer_curl: bool = True,
) -> BaseHttpClient:
    backend = os.environ.get("TIEBA_HTTP_BACKEND", "").strip().lower()
    if backend == "urllib":
        prefer_curl = False
    if prefer_curl and shutil.which("curl"):
        return CurlHttpClient(timeout=timeout, retries=retries, cookie=cookie)
    return UrllibHttpClient(timeout=timeout, retries=retries, cookie=cookie)
