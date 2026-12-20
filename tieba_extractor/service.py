"""提取流程编排。"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .api import TiebaAPI
from .browser_client import BrowserHttpClient
from .exporter import ExportResult, Exporter
from .http_client import make_http_client
from .models import Thread
from .parser import parse_thread_pages
from .urls import canonical_thread_url, parse_tid
from .utils import safe_filename, unique_directory


@dataclass
class ExtractOptions:
    output_root: Path = field(default_factory=Path.cwd)
    cookie: str = ""
    download_images: bool = True
    make_zip: bool = False
    browser: bool = False
    headless: bool = False
    wait_seconds: int = 180
    timeout: float = 30.0
    retries: int = 3
    delay: float = 0.8
    image_delay: float = 0.15
    max_pages: int = 200
    force: bool = False


@dataclass
class ExtractResult:
    thread: Thread
    export: ExportResult

    @property
    def output_dir(self) -> Path:
        return self.export.output_dir


def extract(
    url: str,
    options: ExtractOptions | None = None,
    progress: Callable[[str], None] | None = None,
) -> ExtractResult:
    options = options or ExtractOptions()
    progress = progress or (lambda _message: None)
    tid = parse_tid(url)
    progress(f"帖子 tid：{tid}")

    pages = None
    browser_client: BrowserHttpClient | None = None
    try:
        if options.browser:
            progress("启动浏览器模式……")
            browser_client = BrowserHttpClient(
                headless=options.headless,
                wait_seconds=options.wait_seconds,
                progress=progress,
            )
            browser_client.__enter__()
            api = TiebaAPI(
                browser_client,
                delay=options.delay,
                max_pages=options.max_pages,
                progress=progress,
            )
            pages = api.fetch_thread(tid)
        else:
            client = make_http_client(
                timeout=options.timeout,
                retries=options.retries,
                cookie=options.cookie,
            )
            api = TiebaAPI(
                client,
                delay=options.delay,
                max_pages=options.max_pages,
                progress=progress,
            )
            pages = api.fetch_thread(tid)
    finally:
        if browser_client is not None:
            browser_client.close()

    assert pages is not None
    progress("整理楼主楼层与图文顺序……")
    thread = parse_thread_pages(pages, fallback_tid=tid)
    thread.source_url = canonical_thread_url(tid)

    output_root = Path(options.output_root).expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    base_name = safe_filename(f"{thread.title}_{thread.tid}")
    target = output_root / base_name
    if target.exists():
        if options.force:
            progress(f"覆盖已有路径：{target}")
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
        else:
            target = unique_directory(output_root, base_name)

    progress(
        f"共 {len(thread.posts)} 个楼主楼层、{thread.image_count} 张图片，"
        f"开始写入 {target} ……"
    )

    # 浏览器模式只负责接口；图片仍走 HTTP 客户端，便于流式保存。
    image_client = make_http_client(
        timeout=options.timeout,
        retries=options.retries,
        cookie=options.cookie,
    )
    exporter = Exporter(
        client=image_client,
        progress=progress,
        image_delay=options.image_delay,
    )
    export_result = exporter.export(
        thread,
        target,
        download_images=options.download_images,
        make_zip=options.make_zip,
    )
    progress(
        f"完成：{len(thread.posts)} 楼，图片下载 {export_result.downloaded_count}/{export_result.image_count}。"
    )
    return ExtractResult(thread=thread, export=export_result)
