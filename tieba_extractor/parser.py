"""把贴吧 page_pc 接口返回的 JSON 整理成 Thread / Post / ContentBlock。"""

from __future__ import annotations

import html
import re
from typing import Any, Iterable

from .models import ContentBlock, Post, Thread
from .utils import timestamp_to_datetime


class ParseError(RuntimeError):
    pass


_IMAGE_KEYS = ("origin_src", "big_cdn_src", "cdn_src", "cdn_src_active", "src")
_WHITESPACE_RE = re.compile(r"[ \t]+\n")


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    value = html.unescape(value).replace("\r\n", "\n").replace("\r", "\n")
    value = _WHITESPACE_RE.sub("\n", value)
    return value.strip("\ufeff")


def _absolute_url(url: Any) -> str:
    text = html.unescape(str(url or "")).strip()
    if not text or text.startswith("data:"):
        return ""
    if text.startswith("//"):
        return "https:" + text
    if text.startswith("http://"):
        return "https://" + text[len("http://") :]
    return text


def _image_urls(item: dict[str, Any]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for key in _IMAGE_KEYS:
        url = _absolute_url(item.get(key))
        if url and url not in seen:
            seen.add(url)
            result.append(url)
    return result


def _parse_bsize(value: Any) -> tuple[int, int]:
    if not isinstance(value, str) or "," not in value:
        return 0, 0
    width, _, height = value.partition(",")
    return _as_int(width.strip()), _as_int(height.strip())


def _parse_item(item: Any) -> list[ContentBlock]:
    if not isinstance(item, dict):
        return []
    item_type = _as_int(item.get("type"), -1)
    text = _clean_text(item.get("text"))
    urls = _image_urls(item)
    blocks: list[ContentBlock] = []

    if urls:
        width, height = _parse_bsize(item.get("bsize"))
        blocks.append(
            ContentBlock(
                kind="image",
                image_urls=urls,
                width=width,
                height=height,
                raw=item,
            )
        )
        if text:
            blocks.append(ContentBlock(kind="text", text=text, raw=item))
        return blocks

    href = _absolute_url(item.get("url") or item.get("href") or item.get("schema"))

    if item_type == 1 and href:
        blocks.append(ContentBlock(kind="link", text=text or href, href=href, raw=item))
        return blocks
    if item_type == 4:
        blocks.append(ContentBlock(kind="video", text=text or "[视频]", href=href, raw=item))
        return blocks
    if item_type == 5:
        blocks.append(ContentBlock(kind="video", text=text or "[语音]", href=href, raw=item))
        return blocks

    if text:
        # type 2 常见于表情/召唤；保留原文本（例如 image_emoticon3）。
        blocks.append(ContentBlock(kind="emoticon" if item_type == 2 else "text", text=text, raw=item))
    elif href:
        blocks.append(ContentBlock(kind="link", text=href, href=href, raw=item))
    return blocks


def parse_content(items: Iterable[Any]) -> list[ContentBlock]:
    result: list[ContentBlock] = []
    for item in items or []:
        result.extend(_parse_item(item))
    return result


def _user_names(payload: dict[str, Any]) -> dict[int, str]:
    names: dict[int, str] = {}
    for user in payload.get("user_list") or []:
        if not isinstance(user, dict):
            continue
        user_id = _as_int(user.get("id"))
        if not user_id:
            continue
        name = user.get("name_show") or user.get("name") or user.get("display_name")
        if name:
            names[user_id] = str(name)
    return names


def _check_payload(payload: dict[str, Any]) -> None:
    code = _as_int(payload.get("error_code"), 0)
    if code != 0:
        message = payload.get("error_msg") or "未知错误"
        raise ParseError(f"贴吧接口返回错误 {code}：{message}")


def _post_from_raw(
    raw: dict[str, Any],
    author_name: str,
    thread_id: str,
    default_floor: int = 0,
) -> Post | None:
    blocks = parse_content(raw.get("content") or [])
    if not blocks:
        return None
    agree = raw.get("agree") if isinstance(raw.get("agree"), dict) else {}
    return Post(
        pid=_as_int(raw.get("id")),
        floor=_as_int(raw.get("floor"), default_floor),
        author_id=_as_int(raw.get("author_id")),
        author_name=author_name,
        created_at=timestamp_to_datetime(raw.get("time")),
        blocks=blocks,
        title=_clean_text(raw.get("title")),
        agree_num=_as_int(agree.get("agree_num")),
        reply_num=_as_int(raw.get("sub_post_number")),
        thread_id=thread_id,
    )


def parse_thread_pages(payloads: list[dict[str, Any]], fallback_tid: str = "") -> Thread:
    """合并多页 JSON，只保留楼主楼层。"""
    if not payloads:
        raise ParseError("没有拿到任何贴吧页面数据。")

    first_payload = payloads[0]
    _check_payload(first_payload)

    thread_raw = first_payload.get("thread") or {}
    forum_raw = first_payload.get("forum") or first_payload.get("display_forum") or {}
    first_floor = first_payload.get("first_floor") or {}

    author_raw = thread_raw.get("author") or {}
    op_id = _as_int(first_floor.get("author_id") or author_raw.get("id"))
    op_name = str(author_raw.get("name_show") or author_raw.get("name") or "").strip()

    tid = str(thread_raw.get("id") or fallback_tid or "").strip()
    if not tid:
        raise ParseError("接口数据里没有帖子 id。")

    title = _clean_text(thread_raw.get("title")) or f"贴吧帖子 {tid}"
    title = re.sub(r"\s+", " ", title).strip()
    forum_name = re.sub(r"\s+", " ", str(forum_raw.get("name") or "")).strip() or "未知贴吧"

    # 没有 first_floor 的极少数情况下，用第一条楼主楼层兜底。
    if not op_id:
        for payload in payloads:
            for raw in payload.get("post_list") or []:
                if isinstance(raw, dict) and _as_int(raw.get("author_id")):
                    op_id = _as_int(raw.get("author_id"))
                    break
            if op_id:
                break
    if not op_id:
        raise ParseError("无法确定楼主身份，帖子可能已被删除或需要登录。")

    user_names: dict[int, str] = {}
    for payload in payloads:
        _check_payload(payload)
        user_names.update(_user_names(payload))
    if not op_name:
        op_name = user_names.get(op_id) or "楼主"
    user_names[op_id] = op_name

    posts: list[Post] = []
    seen_pids: set[int] = set()
    warnings: list[str] = []

    def add_raw(raw: Any, default_floor: int = 0) -> None:
        if not isinstance(raw, dict):
            return
        author_id = _as_int(raw.get("author_id"))
        if author_id != op_id:
            return
        pid = _as_int(raw.get("id"))
        if pid and pid in seen_pids:
            return
        post = _post_from_raw(raw, user_names.get(author_id, op_name), tid, default_floor)
        if post is None:
            return
        if pid:
            seen_pids.add(pid)
        posts.append(post)

    # 首楼只取第一页，避免翻页时重复。
    add_raw(first_floor, 1)
    for payload in payloads:
        _check_payload(payload)
        for raw in payload.get("post_list") or []:
            add_raw(raw)

    if not posts:
        raise ParseError("没有提取到楼主的可见内容。帖子可能被吞、被折叠，或需要登录/Cookie。")

    if posts and all(post.floor > 0 for post in posts):
        posts.sort(key=lambda post: post.floor)

    page_raw = first_payload.get("page") or {}
    total_pages = max(1, _as_int(page_raw.get("total_page"), 1))
    if len(payloads) > total_pages:
        total_pages = len(payloads)
    if len(payloads) < total_pages:
        warnings.append(f"帖子共有 {total_pages} 页，本次只读取了前 {len(payloads)} 页。")

    agree = thread_raw.get("agree") if isinstance(thread_raw.get("agree"), dict) else {}
    thread = Thread(
        tid=tid,
        title=title,
        forum_name=forum_name,
        author_id=op_id,
        author_name=op_name,
        source_url=f"https://tieba.baidu.com/p/{tid}",
        created_at=timestamp_to_datetime(thread_raw.get("create_time") or first_floor.get("time")),
        reply_num=_as_int(thread_raw.get("reply_num")),
        valid_post_num=_as_int(thread_raw.get("valid_post_num")),
        agree_num=_as_int(thread_raw.get("agree_num") or agree.get("agree_num")),
        total_pages=total_pages,
        fetched_pages=len(payloads),
        posts=posts,
        warnings=warnings,
    )

    return thread
