"""图片下载与 Markdown / TXT / HTML / JSON 导出。"""

from __future__ import annotations

import html
import json
import shutil
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from .http_client import BaseHttpClient
from .models import ContentBlock, Post, Thread
from .utils import (
    format_datetime,
    guess_image_extension,
    looks_like_image,
    now_cn,
)


@dataclass
class ExportResult:
    output_dir: Path
    markdown_path: Path
    text_path: Path
    html_path: Path
    metadata_path: Path
    image_count: int = 0
    downloaded_count: int = 0
    failed_count: int = 0
    zip_path: Path | None = None
    warnings: list[str] = field(default_factory=list)


class Exporter:
    def __init__(
        self,
        client: BaseHttpClient,
        progress: Callable[[str], None] | None = None,
        image_delay: float = 0.15,
    ) -> None:
        self.client = client
        self.progress = progress or (lambda _message: None)
        self.image_delay = max(0.0, image_delay)

    def export(
        self,
        thread: Thread,
        output_dir: Path,
        download_images: bool = True,
        make_zip: bool = False,
    ) -> ExportResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        extracted_at = now_cn()
        total_images = self._assign_image_numbers(thread)
        images_dir = output_dir / "images"
        downloaded = 0
        failed = 0

        if total_images and download_images:
            images_dir.mkdir(parents=True, exist_ok=True)
            width = max(3, len(str(total_images)))
            for post in thread.posts:
                for block in post.blocks:
                    if not block.is_image:
                        continue
                    filename = f"{block.image_index:0{width}d}"
                    self.progress(f"下载图片 {block.image_index}/{total_images}……")
                    error = self._download_block_image(thread, block, images_dir, filename)
                    if error:
                        failed += 1
                        block.image_error = error
                        self.progress(f"图片 {block.image_index} 下载失败：{error}")
                    else:
                        downloaded += 1
                    if block.image_index < total_images and self.image_delay:
                        time.sleep(self.image_delay)
        elif total_images:
            for post in thread.posts:
                for block in post.blocks:
                    if block.is_image:
                        block.image_skipped = True

        if failed:
            thread.warnings.append(f"{failed} 张图片下载失败，已在文档中保留原图链接。")

        markdown_path = output_dir / "article.md"
        text_path = output_dir / "article.txt"
        html_path = output_dir / "article.html"
        metadata_path = output_dir / "metadata.json"

        _write_text(markdown_path, self._render_markdown(thread))
        _write_text(text_path, self._render_text(thread))
        _write_text(html_path, self._render_html(thread, extracted_at))
        _write_text(metadata_path, self._render_metadata(thread, extracted_at, download_images))

        zip_path = None
        if make_zip:
            zip_path = output_dir.parent / f"{output_dir.name}.zip"
            archive_base = zip_path.with_suffix("")
            created = shutil.make_archive(
                str(archive_base),
                "zip",
                root_dir=str(output_dir.parent),
                base_dir=output_dir.name,
            )
            zip_path = Path(created)
            self.progress(f"已打包：{zip_path}")

        return ExportResult(
            output_dir=output_dir,
            markdown_path=markdown_path,
            text_path=text_path,
            html_path=html_path,
            metadata_path=metadata_path,
            image_count=total_images,
            downloaded_count=downloaded,
            failed_count=failed,
            zip_path=zip_path,
            warnings=list(thread.warnings),
        )

    # ------------------------------------------------------------------ 图片

    @staticmethod
    def _assign_image_numbers(thread: Thread) -> int:
        index = 0
        for post in thread.posts:
            for block in post.blocks:
                if block.is_image:
                    index += 1
                    block.image_index = index
                    block.local_path = ""
                    block.image_error = ""
                    block.image_skipped = False
        return index

    def _download_block_image(
        self,
        thread: Thread,
        block: ContentBlock,
        images_dir: Path,
        filename_base: str,
    ) -> str:
        last_error = "没有可用的图片地址"
        for url in block.image_urls:
            try:
                response = self.client.get_bytes(url, headers={"Referer": thread.source_url})
            except Exception as exc:  # 网络异常不中断整篇导出
                last_error = f"{type(exc).__name__}: {exc}"
                continue
            if response.status != 200:
                last_error = f"HTTP {response.status}"
                continue
            if not looks_like_image(response.body):
                last_error = f"返回内容不是图片（{response.content_type or 'unknown'}）"
                continue
            extension = guess_image_extension(response.body, url)
            file_path = images_dir / f"{filename_base}{extension}"
            try:
                file_path.write_bytes(response.body)
            except OSError as exc:
                last_error = f"写入文件失败：{exc}"
                continue
            block.local_path = f"images/{file_path.name}"
            return ""
        return last_error

    # ------------------------------------------------------------------ 渲染

    def _image_record(self, block: ContentBlock, post: Post) -> dict:
        return {
            "index": block.image_index,
            "floor": post.floor,
            "source_url": block.primary_image_url,
            "alternate_urls": block.image_urls[1:],
            "filename": block.local_path,
            "downloaded": bool(block.local_path),
            "skipped": block.image_skipped,
            "error": block.image_error,
        }

    def _render_markdown(self, thread: Thread) -> str:
        lines: list[str] = [
            f"# {thread.title}",
            "",
            f"> **贴吧**：{thread.forum_name}　**楼主**：{thread.author_name}",
            f"> **来源**：<{thread.source_url}>",
            f"> **发布时间**：{format_datetime(thread.created_at)}　"
            f"**回复数**：{thread.reply_num}　**楼主楼层**：{len(thread.posts)}　"
            f"**图片**：{thread.image_count}",
            f"> **提取时间**：{format_datetime(now_cn())}　**范围**：只看楼主",
            "",
            "---",
            "",
        ]

        for post in thread.posts:
            heading = f"## 第 {post.floor} 楼"
            if post.floor == 1:
                heading += " · 首楼"
            if post.created_at:
                heading += f" · {format_datetime(post.created_at)}"
            lines.extend([heading, ""])
            body = self._render_post_markdown(post)
            if body:
                lines.extend([body, ""])
            lines.extend(["---", ""])

        lines.append("*由 Tieba-LZ-Extractor 提取，仅包含楼主内容与图片。*")
        lines.append("")
        return "\n".join(lines)

    def _render_post_markdown(self, post: Post) -> str:
        parts: list[str] = []
        for block in post.blocks:
            if block.kind == "image":
                parts.append(self._markdown_image(block))
            elif block.kind == "link":
                label = block.text or block.href
                parts.append(f"[{label}](<{block.href}>)")
            elif block.kind == "video":
                if block.href:
                    parts.append(f"[{block.text or '视频'}](<{block.href}>)")
                elif block.text:
                    parts.append(_markdown_text(block.text))
            elif block.text:
                parts.append(_markdown_text(block.text))
        return "\n\n".join(part for part in parts if part.strip())

    @staticmethod
    def _markdown_image(block: ContentBlock) -> str:
        label = f"图片 {block.image_index:03d}"
        if block.local_path:
            return f"![{label}]({block.local_path})"
        url = block.primary_image_url
        if not url:
            return f"> {label}：没有可用的图片地址"
        if block.image_error:
            return (
                f"![{label}（下载失败）](<{url}>)\n\n"
                f"> {label}下载失败：{block.image_error}。可点击上方链接查看原图。"
            )
        return f"![{label}](<{url}>)"

    def _render_text(self, thread: Thread) -> str:
        lines: list[str] = [
            thread.title,
            "=" * min(60, max(10, len(thread.title) * 2)),
            f"贴吧：{thread.forum_name}",
            f"楼主：{thread.author_name}",
            f"来源：{thread.source_url}",
            f"发布时间：{format_datetime(thread.created_at)}",
            f"回复数：{thread.reply_num}    楼主楼层：{len(thread.posts)}    图片：{thread.image_count}",
            f"提取时间：{format_datetime(now_cn())}    范围：只看楼主",
            "",
        ]
        for post in thread.posts:
            lines.append(f"【第 {post.floor} 楼】 {format_datetime(post.created_at)}")
            lines.append("-" * 48)
            for block in post.blocks:
                if block.kind == "image":
                    label = f"[图片 {block.image_index:03d}]"
                    if block.local_path:
                        lines.append(f"{label} {block.local_path}")
                    elif block.image_error:
                        lines.append(f"{label} 下载失败：{block.image_error} {block.primary_image_url}")
                    else:
                        lines.append(f"{label} {block.primary_image_url}")
                elif block.kind == "link":
                    lines.append(f"{block.text or block.href}  {block.href}")
                elif block.text:
                    lines.append(block.text)
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    def _render_html(self, thread: Thread, extracted_at: datetime) -> str:
        title = html.escape(thread.title)
        post_html: list[str] = []
        for post in thread.posts:
            blocks_html: list[str] = []
            for block in post.blocks:
                if block.kind == "image":
                    blocks_html.append(self._html_image(block))
                elif block.kind == "link":
                    blocks_html.append(
                        f'<p class="link"><a href="{html.escape(block.href, quote=True)}">'
                        f"{html.escape(block.text or block.href)}</a></p>"
                    )
                elif block.kind == "video":
                    if block.href:
                        blocks_html.append(
                            f'<p class="link"><a href="{html.escape(block.href, quote=True)}">'
                            f"{html.escape(block.text or '视频')}</a></p>"
                        )
                    elif block.text:
                        blocks_html.append(f'<div class="text">{html.escape(block.text)}</div>')
                elif block.text:
                    blocks_html.append(f'<div class="text">{html.escape(block.text)}</div>')
            post_html.append(
                f"""
        <section class="post">
          <div class="post-head">
            <span class="floor">第 {post.floor} 楼</span>
            <span class="date">{html.escape(format_datetime(post.created_at))}</span>
            {f'<span class="agree">赞 {post.agree_num}</span>' if post.agree_num else ''}
          </div>
          {''.join(blocks_html) or '<p class="empty">（本楼没有可显示的内容）</p>'}
        </section>"""
            )

        css = """
        :root { color-scheme: light dark; }
        * { box-sizing: border-box; }
        body {
            margin: 0; padding: 32px 18px 60px;
            background: #f5f6f8; color: #24292f;
            font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", system-ui, sans-serif;
            line-height: 1.85;
        }
        main { max-width: 880px; margin: 0 auto; background: #fff; border-radius: 14px;
               padding: 34px 40px 46px; box-shadow: 0 10px 35px rgba(0,0,0,.07); }
        h1 { margin: 0 0 14px; font-size: 29px; line-height: 1.4; }
        .meta { color: #667085; font-size: 13.5px; border-bottom: 1px solid #e7e9ee;
                padding-bottom: 18px; margin-bottom: 8px; }
        .meta a { color: #2f6feb; text-decoration: none; word-break: break-all; }
        .badge { display: inline-block; background: #eef4ff; color: #2f6feb; border-radius: 999px;
                 padding: 1px 10px; margin-left: 6px; font-size: 12px; }
        .post { border-bottom: 1px solid #eceef2; padding: 22px 0 18px; }
        .post:last-child { border-bottom: 0; }
        .post-head { display: flex; gap: 12px; align-items: center; color: #667085;
                     font-size: 13px; margin-bottom: 13px; }
        .floor { color: #1f5fce; font-weight: 700; }
        .agree { margin-left: auto; }
        .text { font-size: 16.5px; white-space: pre-wrap; overflow-wrap: anywhere; margin: 0 0 14px; }
        .text:last-child { margin-bottom: 0; }
        .link { margin: 0 0 14px; }
        .link a { color: #2f6feb; }
        figure { margin: 16px 0 20px; text-align: center; }
        figure img { max-width: 100%; height: auto; border-radius: 8px; vertical-align: middle; }
        figcaption { color: #8a92a6; font-size: 12.5px; margin-top: 7px; }
        .missing { border: 1px dashed #d0d5dd; border-radius: 8px; padding: 18px; color: #8a92a6; }
        footer { color: #8a92a6; font-size: 12.5px; text-align: center; margin-top: 26px; }
        @media (max-width: 560px) {
            body { padding: 0 0 24px; background: #fff; }
            main { border-radius: 0; padding: 22px 16px 32px; box-shadow: none; }
            h1 { font-size: 23px; }
            .text { font-size: 16px; }
        }
        @media (prefers-color-scheme: dark) {
            body { background: #101318; color: #e6e8ee; }
            main { background: #171b22; box-shadow: none; }
            .meta, .post-head, figcaption, footer { color: #98a2b3; }
            .post { border-color: #262b35; }
            .floor, .meta a, .link a { color: #7aa7ff; }
            .badge { background: #1d2a44; color: #9bb9ff; }
        }
        @media print {
            body { background: #fff; padding: 0; }
            main { box-shadow: none; max-width: none; }
        }
        """

        meta = (
            f'贴吧：{html.escape(thread.forum_name)}　'
            f"楼主：{html.escape(thread.author_name)}"
            f'<span class="badge">只看楼主</span><br>'
            f'来源：<a href="{html.escape(thread.source_url, quote=True)}">{html.escape(thread.source_url)}</a><br>'
            f"发布时间：{html.escape(format_datetime(thread.created_at))}　"
            f"回复数：{thread.reply_num}　楼主楼层：{len(thread.posts)}　图片：{thread.image_count}<br>"
            f"提取时间：{html.escape(format_datetime(extracted_at))}"
        )
        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{css}</style>
</head>
<body>
<main>
  <h1>{title}</h1>
  <div class="meta">{meta}</div>
  {''.join(post_html)}
  <footer>由 Tieba-LZ-Extractor 提取 · 仅包含楼主内容与图片</footer>
</main>
</body>
</html>
"""

    @staticmethod
    def _html_image(block: ContentBlock) -> str:
        label = f"图片 {block.image_index:03d}"
        if block.local_path:
            src = html.escape(block.local_path, quote=True)
            return (
                f'<figure><a href="{src}"><img src="{src}" alt="{label}" loading="lazy"></a>'
                f"<figcaption>{label}</figcaption></figure>"
            )
        url = html.escape(block.primary_image_url, quote=True)
        if not block.primary_image_url:
            return f'<p class="missing">{label}：没有可用的图片地址</p>'
        if block.image_skipped:
            return (
                f'<figure><a href="{url}"><img src="{url}" alt="{label}" loading="lazy"></a>'
                f"<figcaption>{label}（未下载，使用原图链接）</figcaption></figure>"
            )
        reason = html.escape(block.image_error or "未下载")
        return (
            f'<figure class="missing">图片 {block.image_index:03d} 未保存（{reason}）<br>'
            f'<a href="{url}">查看原图</a></figure>'
        )

    def _render_metadata(self, thread: Thread, extracted_at: datetime, download_images: bool) -> str:
        image_records: list[dict] = []
        post_records: list[dict] = []
        for post in thread.posts:
            post_images = []
            for block in post.blocks:
                if block.is_image:
                    record = self._image_record(block, post)
                    image_records.append(record)
                    post_images.append(record)
            post_records.append(
                {
                    "floor": post.floor,
                    "pid": post.pid,
                    "author_id": post.author_id,
                    "author_name": post.author_name,
                    "created_at": post.created_at.isoformat() if post.created_at else None,
                    "url": post.url,
                    "text": post.plain_text,
                    "agree_num": post.agree_num,
                    "reply_num": post.reply_num,
                    "images": post_images,
                }
            )

        downloaded_count = sum(1 for image in image_records if image["downloaded"])
        skipped_count = sum(1 for image in image_records if image["skipped"])
        data = {
            "schema_version": 1,
            "generator": "Tieba-LZ-Extractor",
            "source_url": thread.source_url,
            "tid": thread.tid,
            "title": thread.title,
            "forum": thread.forum_name,
            "author": {"id": thread.author_id, "name": thread.author_name},
            "created_at": thread.created_at.isoformat() if thread.created_at else None,
            "extracted_at": extracted_at.isoformat(),
            "only_original_poster": True,
            "stats": {
                "posts": len(thread.posts),
                "images": thread.image_count,
                "images_downloaded": downloaded_count,
                "images_skipped": skipped_count,
                "images_failed": thread.image_count - downloaded_count - skipped_count,
                "text_length": thread.text_length,
                "reply_num": thread.reply_num,
                "valid_post_num": thread.valid_post_num,
                "total_pages": thread.total_pages,
                "fetched_pages": thread.fetched_pages,
            },
            "downloads": {
                "images_enabled": download_images,
                "markdown": "article.md",
                "text": "article.txt",
                "html": "article.html",
            },
            "posts": post_records,
            "images": image_records,
            "warnings": thread.warnings,
        }
        return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _markdown_text(text: str) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    result: list[str] = []
    for index, line in enumerate(lines):
        result.append(line.rstrip())
        if index < len(lines) - 1 and line.strip() and lines[index + 1].strip():
            result[-1] = result[-1] + "  "
    return "\n".join(result).strip("\n")


def _write_text(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8", newline="\n")
