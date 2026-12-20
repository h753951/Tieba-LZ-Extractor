"""数据模型：帖子、楼层、内容块与图片。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class ContentBlock:
    """一个楼层里按原顺序排列的内容块。"""

    kind: str = "text"  # text / image / link / emoticon / video / other
    text: str = ""
    image_urls: list[str] = field(default_factory=list)
    href: str = ""
    width: int = 0
    height: int = 0
    # 导出阶段回填
    image_index: int = 0
    local_path: str = ""
    image_error: str = ""
    image_skipped: bool = False
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def is_image(self) -> bool:
        return self.kind == "image"

    @property
    def primary_image_url(self) -> str:
        return self.image_urls[0] if self.image_urls else ""


@dataclass
class Post:
    """一个楼层（只保留楼主的楼层）。"""

    pid: int
    floor: int
    author_id: int
    author_name: str
    created_at: datetime | None = None
    blocks: list[ContentBlock] = field(default_factory=list)
    title: str = ""
    agree_num: int = 0
    reply_num: int = 0
    thread_id: str = ""

    @property
    def images(self) -> list[ContentBlock]:
        return [b for b in self.blocks if b.is_image]

    @property
    def plain_text(self) -> str:
        parts: list[str] = []
        for block in self.blocks:
            if block.kind in ("text", "emoticon", "video"):
                if block.text:
                    parts.append(block.text)
            elif block.kind == "link" and block.text:
                parts.append(block.text)
        return "\n".join(parts).strip()

    @property
    def url(self) -> str:
        if not self.thread_id:
            return ""
        if not self.pid:
            return f"https://tieba.baidu.com/p/{self.thread_id}"
        return f"https://tieba.baidu.com/p/{self.thread_id}?pid={self.pid}"


@dataclass
class Thread:
    """一个主题帖，posts 仅包含楼主楼层。"""

    tid: str
    title: str
    forum_name: str
    author_id: int
    author_name: str
    source_url: str
    created_at: datetime | None = None
    reply_num: int = 0
    valid_post_num: int = 0
    agree_num: int = 0
    total_pages: int = 1
    fetched_pages: int = 1
    posts: list[Post] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def image_count(self) -> int:
        return sum(len(post.images) for post in self.posts)

    @property
    def text_length(self) -> int:
        return sum(len(post.plain_text) for post in self.posts)
