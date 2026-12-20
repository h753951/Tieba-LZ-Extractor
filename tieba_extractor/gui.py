"""Tkinter 图形界面。"""

from __future__ import annotations

import os
import queue
import sys
import threading
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .service import ExtractOptions, ExtractResult, extract


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.worker: threading.Thread | None = None
        self.last_output: Path | None = None

        self.url_var = tk.StringVar()
        self.output_var = tk.StringVar(value=str(Path.cwd() / "exports"))
        self.download_var = tk.BooleanVar(value=True)
        self.zip_var = tk.BooleanVar(value=False)
        self.browser_var = tk.BooleanVar(value=False)
        self.headless_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="等待开始")

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._poll_queue)

    # ------------------------------------------------------------------ UI

    def _build_ui(self) -> None:
        self.root.title(f"百度贴吧 · 只看楼主提取器 {__version__}")
        self.root.geometry("860x660")
        self.root.minsize(720, 560)

        style = ttk.Style()
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 19, "bold"))
        style.configure("Sub.TLabel", foreground="#667085", font=("Microsoft YaHei UI", 9))
        style.configure("Hint.TLabel", foreground="#8a92a6", font=("Microsoft YaHei UI", 9))
        style.configure("Accent.TButton", font=("Microsoft YaHei UI", 10, "bold"))

        outer = ttk.Frame(self.root, padding=(22, 18, 22, 14))
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="百度贴吧 · 只看楼主提取器", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            outer,
            text="按原顺序提取楼主的文字与图片，导出 Markdown / HTML / TXT / JSON。",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(2, 16))

        form = ttk.LabelFrame(outer, text=" 帖子与保存位置 ", padding=(14, 12))
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)

        ttk.Label(form, text="帖子链接").grid(row=0, column=0, sticky="w", padx=(0, 10), pady=5)
        url_entry = ttk.Entry(form, textvariable=self.url_var)
        url_entry.grid(row=0, column=1, sticky="ew", pady=5)
        ttk.Button(form, text="粘贴", width=7, command=self._paste_url).grid(
            row=0, column=2, padx=(8, 0), pady=5
        )

        ttk.Label(form, text="保存到").grid(row=1, column=0, sticky="w", padx=(0, 10), pady=5)
        ttk.Entry(form, textvariable=self.output_var).grid(row=1, column=1, sticky="ew", pady=5)
        ttk.Button(form, text="选择…", width=7, command=self._browse_output).grid(
            row=1, column=2, padx=(8, 0), pady=5
        )

        ttk.Label(
            form,
            text="支持：tieba.baidu.com/p/数字、手机分享链接、含链接的整段分享文本，或直接输入 tid。",
            style="Hint.TLabel",
        ).grid(row=2, column=1, columnspan=2, sticky="w", pady=(0, 2))

        options = ttk.LabelFrame(outer, text=" 选项 ", padding=(14, 10))
        options.pack(fill="x", pady=(12, 0))
        ttk.Checkbutton(options, text="下载图片（按顺序编号）", variable=self.download_var).grid(
            row=0, column=0, sticky="w", padx=(0, 20)
        )
        ttk.Checkbutton(options, text="同时打包 ZIP", variable=self.zip_var).grid(
            row=0, column=1, sticky="w", padx=(0, 20)
        )
        browser_check = ttk.Checkbutton(
            options,
            text="浏览器模式（遇到百度安全验证时使用）",
            variable=self.browser_var,
            command=self._update_headless_state,
        )
        browser_check.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.headless_check = ttk.Checkbutton(
            options, text="无头模式（看不到验证窗口，一般不要勾选）", variable=self.headless_var
        )
        self.headless_check.grid(row=1, column=2, sticky="w", pady=(6, 0))
        self.headless_check.state(["disabled"])

        actions = ttk.Frame(outer)
        actions.pack(fill="x", pady=(16, 8))
        self.start_button = ttk.Button(
            actions, text="开始提取", style="Accent.TButton", command=self._start, width=16
        )
        self.start_button.pack(side="left")
        self.open_button = ttk.Button(
            actions, text="打开输出目录", command=self._open_output, state="disabled"
        )
        self.open_button.pack(side="left", padx=(10, 0))
        ttk.Label(actions, textvariable=self.status_var, style="Hint.TLabel").pack(
            side="right", padx=(10, 0)
        )

        self.progress = ttk.Progressbar(outer, mode="indeterminate")
        self.progress.pack(fill="x", pady=(2, 10))

        log_frame = ttk.LabelFrame(outer, text=" 运行日志 ", padding=(8, 6))
        log_frame.pack(fill="both", expand=True)
        self.log_text = tk.Text(
            log_frame,
            height=12,
            wrap="word",
            state="disabled",
            borderwidth=0,
            background="#fbfcfe",
            foreground="#344054",
            font=("Consolas", 9),
            padx=8,
            pady=6,
        )
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        ttk.Label(
            outer,
            text="仅提取公开帖子的楼主楼层；请遵守贴吧规则与版权要求，不要高频抓取。",
            style="Hint.TLabel",
        ).pack(anchor="w", pady=(8, 0))

        url_entry.focus_set()
        self.root.bind("<Return>", lambda _event: self._start())

    def _update_headless_state(self) -> None:
        if self.browser_var.get():
            self.headless_check.state(["!disabled"])
        else:
            self.headless_var.set(False)
            self.headless_check.state(["disabled"])

    def _paste_url(self) -> None:
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            return
        if text.strip():
            self.url_var.set(text.strip())

    def _browse_output(self) -> None:
        initial = self.output_var.get() or str(Path.cwd())
        chosen = filedialog.askdirectory(initialdir=initial, title="选择保存位置")
        if chosen:
            self.output_var.set(chosen)

    # ------------------------------------------------------------------ 运行

    def _start(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("缺少链接", "请先粘贴贴吧帖子链接。")
            return
        output = self.output_var.get().strip() or str(Path.cwd() / "exports")
        try:
            Path(output).expanduser().mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror("保存位置不可用", f"无法创建输出目录：\n{exc}")
            return

        self.start_button.state(["disabled"])
        self.open_button.state(["disabled"])
        self.progress.start(12)
        self.status_var.set("正在提取…")
        self._clear_log()
        self._log("开始提取")
        self._log(f"链接：{url}")

        options = ExtractOptions(
            output_root=Path(output),
            download_images=self.download_var.get(),
            make_zip=self.zip_var.get(),
            browser=self.browser_var.get(),
            headless=self.headless_var.get(),
        )
        self.worker = threading.Thread(
            target=self._worker,
            args=(url, options),
            daemon=True,
        )
        self.worker.start()

    def _worker(self, url: str, options: ExtractOptions) -> None:
        try:
            result = extract(url, options, progress=lambda message: self.queue.put(("log", message)))
            self.queue.put(("done", result))
        except Exception as exc:
            self.queue.put(("error", exc))

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "log":
                    self._log(str(payload))
                elif kind == "done":
                    self._on_done(payload)  # type: ignore[arg-type]
                elif kind == "error":
                    self._on_error(payload)  # type: ignore[arg-type]
        except queue.Empty:
            pass
        self.root.after(120, self._poll_queue)

    def _on_done(self, result: ExtractResult) -> None:
        self.progress.stop()
        self.start_button.state(["!disabled"])
        self.open_button.state(["!disabled"])
        self.last_output = result.output_dir
        self.status_var.set("提取完成")
        export = result.export
        self._log("")
        self._log("提取完成")
        self._log(f"标题：{result.thread.title}")
        self._log(f"楼主楼层：{len(result.thread.posts)}    图片：{export.downloaded_count}/{export.image_count}")
        self._log(f"输出目录：{export.output_dir}")
        if export.failed_count:
            self._log(f"有 {export.failed_count} 张图片下载失败，详见 metadata.json")
        messagebox.showinfo(
            "提取完成",
            f"已保存 {len(result.thread.posts)} 个楼主楼层、"
            f"{export.downloaded_count}/{export.image_count} 张图片。\n\n"
            f"{export.output_dir}",
        )

    def _on_error(self, exc: Exception) -> None:
        self.progress.stop()
        self.start_button.state(["!disabled"])
        self.status_var.set("提取失败")
        self._log("")
        self._log(f"失败：{exc}")
        hint = ""
        text = str(exc)
        if "安全验证" in text or "不是 JSON" in text:
            hint = "\n\n提示：勾选“浏览器模式”，在打开的浏览器窗口里完成验证后再试。"
        messagebox.showerror("提取失败", f"{exc}{hint}")

    def _open_output(self) -> None:
        if self.last_output and self.last_output.exists():
            self._open_path(self.last_output)

    @staticmethod
    def _open_path(path: Path) -> None:
        try:
            if os.name == "nt":
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                os.system(f'open "{path}"')
            else:
                os.system(f'xdg-open "{path}"')
        except Exception:
            pass

    # ------------------------------------------------------------------ 日志

    def _log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{stamp}] {message}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _on_close(self) -> None:
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno("仍在提取", "提取尚未完成，确定要退出吗？"):
                return
        self.root.destroy()


def main() -> None:
    if os.name == "nt":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # type: ignore[attr-defined]
        except Exception:
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
