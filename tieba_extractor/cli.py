"""命令行入口。"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from .api import TiebaAPIError
from .browser_client import BrowserSecurityCheck, BrowserUnavailable
from .http_client import HttpError
from .parser import ParseError
from .service import ExtractOptions, extract
from .urls import InvalidTiebaURL


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tieba-lz",
        description="百度贴吧“只看楼主”图文提取器：按顺序导出楼主文字与图片。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            '  py run.py "https://tieba.baidu.com/p/8535062401"\n'
            '  py run.py "https://tieba.baidu.com/p/8535062401" -o D:\\exports --zip\n'
            '  py run.py "https://tieba.baidu.com/p/8535062401" --browser\n'
        ),
    )
    parser.add_argument("url", help="帖子链接、含链接的分享文本，或纯数字 tid")
    parser.add_argument("-o", "--output", default=".", help="输出根目录（默认当前目录）")
    parser.add_argument("--cookie", default="", help="可选：浏览器 Cookie 字符串，如 BDUSS=...")
    parser.add_argument("--no-images", action="store_true", help="不下载图片，只在文档里保留原图链接")
    parser.add_argument("--zip", action="store_true", help="导出完成后额外打包 zip")
    parser.add_argument("--force", action="store_true", help="若同名输出目录已存在，先删除再写入")
    parser.add_argument("--max-pages", type=int, default=200, help="最多读取多少页（默认 200）")
    parser.add_argument("--delay", type=float, default=0.8, help="翻页间隔秒数（默认 0.8）")
    parser.add_argument("--timeout", type=float, default=30, help="单次网络超时秒数（默认 30）")
    parser.add_argument("--retries", type=int, default=3, help="网络失败重试次数（默认 3）")
    parser.add_argument("--browser", action="store_true", help="使用本机 Chrome/Edge 绕过安全验证（需 playwright）")
    parser.add_argument("--headless", action="store_true", help="浏览器无头模式（遇到安全验证时无法手动完成）")
    parser.add_argument("--wait", type=int, default=180, help="浏览器模式等待手动验证的秒数（默认 180）")
    parser.add_argument("--open", action="store_true", help="完成后打开输出文件夹")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_console()
    parser = build_parser()
    args = parser.parse_args(argv)

    def progress(message: str) -> None:
        print(f"  · {message}", flush=True)

    options = ExtractOptions(
        output_root=Path(args.output),
        cookie=args.cookie,
        download_images=not args.no_images,
        make_zip=args.zip,
        browser=args.browser,
        headless=args.headless,
        wait_seconds=args.wait,
        timeout=args.timeout,
        retries=args.retries,
        delay=args.delay,
        max_pages=args.max_pages,
        force=args.force,
    )

    print("百度贴吧 · 只看楼主提取器")
    print(f"输入：{args.url}")
    try:
        result = extract(args.url, options, progress=progress)
    except KeyboardInterrupt:
        print("\n已取消。", file=sys.stderr)
        return 130
    except (InvalidTiebaURL, TiebaAPIError, ParseError, HttpError, BrowserUnavailable, BrowserSecurityCheck) as exc:
        print(f"\n[失败] {exc}", file=sys.stderr)
        _print_hint(exc)
        return 2
    except Exception as exc:  # 给普通用户一个干净的报错，而不是整段 traceback
        print(f"\n[失败] 未预期的错误：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 3

    thread = result.thread
    export = result.export
    print("\n提取完成")
    print(f"  标题：{thread.title}")
    print(f"  贴吧：{thread.forum_name}    楼主：{thread.author_name}")
    print(f"  楼主楼层：{len(thread.posts)}    图片：{export.downloaded_count}/{export.image_count}")
    print(f"  输出目录：{export.output_dir}")
    print(f"  Markdown：{export.markdown_path.name}")
    print(f"  HTML：{export.html_path.name}")
    print(f"  纯文本：{export.text_path.name}")
    print(f"  元数据：{export.metadata_path.name}")
    if export.zip_path:
        print(f"  ZIP：{export.zip_path}")
    if export.failed_count:
        print(f"  注意：{export.failed_count} 张图片下载失败，详见 metadata.json。")

    if args.open:
        _open_folder(export.output_dir)
    return 0


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass


def _open_folder(path: Path) -> None:
    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            os.system(f'open "{path}"')
        else:
            os.system(f'xdg-open "{path}"')
    except Exception:
        pass


def _print_hint(exc: Exception) -> None:
    text = str(exc)
    if "无头" in text:
        print("提示：请去掉 --headless，使用有窗口的浏览器模式手动完成验证。", file=sys.stderr)
    elif "安全验证" in text or "不是 JSON" in text:
        print("提示：当前网络可能被百度要求验证。可以尝试加 --browser，在打开的窗口里完成验证。", file=sys.stderr)
    elif "110001" in text or "签名" in text:
        print("提示：贴吧接口可能更新了签名规则，请更新项目；也可先用 --browser 模式。", file=sys.stderr)
    elif "超时" in text or "Timeout" in text:
        print("提示：可尝试加大 --timeout，或改用 --browser 模式。", file=sys.stderr)
