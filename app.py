# -*- coding: utf-8 -*-
"""
QSV to MP4 — 桌面交互界面
复用 qsv_engine.py 完成无损流拷贝封装；界面基于 tkinter（标准库，零第三方依赖）。
"""

import os
import queue
import shutil
import sys
import threading
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO

# ffmpeg / ffprobe 查找顺序：打包内置 bin → 源码开发目录 vendor → 系统 PATH
def _resource_base() -> str:
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))

_base = _resource_base()
_exec_dir = os.path.dirname(os.path.abspath(sys.executable))
_candidate_bins = [
    os.path.join(_base, "bin"),                                   # PyInstaller _MEIPASS/bin
    os.path.normpath(os.path.join(_exec_dir, "..", "Frameworks", "bin")),  # .app/Contents/Frameworks/bin
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"),     # 开发态
    "/opt/homebrew/bin",
    "/usr/local/bin",
    "/usr/bin",
]

# 按优先级顺序拼装，避免循环 prepend 造成顺序反转
_existing = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
_priority = [d for d in _candidate_bins if os.path.isdir(d)]
os.environ["PATH"] = os.pathsep.join(_priority + [p for p in _existing if p not in _priority])

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import qsv_engine as engine


def human_size(n: int) -> str:
    if n <= 0:
        return "—"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


class QsvApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("QSV to MP4 转换器")
        root.geometry("900x660")
        root.minsize(760, 560)

        # 待转换文件：{path: state}
        self.files: dict[str, str] = {}
        self.out_dir: str | None = None
        self.worker: threading.Thread | None = None
        self.busy = False
        self.q: queue.Queue = queue.Queue()

        self._build_ui()
        self._poll_queue()

        # 启动时检查 ffmpeg
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            messagebox.showwarning(
                "缺少 ffmpeg",
                "未在系统 PATH 中找到 ffmpeg / ffprobe。\n"
                "请先安装：brew install ffmpeg",
            )

    # ─────────────────────────── UI ───────────────────────────

    def _build_ui(self):
        # 顶部操作按钮
        bar = ttk.Frame(self.root, padding=(10, 8, 10, 4))
        bar.pack(fill=tk.X)

        ttk.Button(bar, text="添加 QSV 文件", command=self.add_files).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="添加文件夹", command=self.add_folder).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="移除选中", command=self.remove_selected).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="清空列表", command=self.clear_list).pack(side=tk.LEFT, padx=2)

        # 选项行
        opt = ttk.Frame(self.root, padding=(10, 2, 10, 4))
        opt.pack(fill=tk.X)

        self.recursive = tk.BooleanVar(value=False)
        self.skip_existing = tk.BooleanVar(value=True)
        ttk.Checkbutton(opt, text="递归扫描子文件夹", variable=self.recursive).pack(side=tk.LEFT, padx=2)
        ttk.Checkbutton(opt, text="跳过已存在的 MP4", variable=self.skip_existing).pack(side=tk.LEFT, padx=12)

        self.out_label = ttk.Label(opt, text="输出目录：与源文件同目录", foreground="#555")
        self.out_label.pack(side=tk.LEFT, padx=12)
        ttk.Button(opt, text="更改…", command=self.choose_out_dir).pack(side=tk.LEFT)

        # 文件列表
        list_frame = ttk.Frame(self.root, padding=(10, 4, 10, 4))
        list_frame.pack(fill=tk.BOTH, expand=True)

        cols = ("state", "name", "size", "path")
        self.tree = ttk.Treeview(list_frame, columns=cols, show="headings", selectmode="extended")
        self.tree.heading("state", text="状态")
        self.tree.heading("name", text="文件名")
        self.tree.heading("size", text="大小")
        self.tree.heading("path", text="路径")
        self.tree.column("state", width=80, anchor="center")
        self.tree.column("name", width=320)
        self.tree.column("size", width=90, anchor="center")
        self.tree.column("path", width=360)

        self.tree.tag_configure("wait", foreground="#555")
        self.tree.tag_configure("doing", foreground="#1a6dd6")
        self.tree.tag_configure("ok", foreground="#1a7f37")
        self.tree.tag_configure("fail", foreground="#cf222e")

        vsb = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        # 进度 + 开始按钮
        bottom = ttk.Frame(self.root, padding=(10, 4, 10, 4))
        bottom.pack(fill=tk.X)

        self.progress = ttk.Progressbar(bottom, mode="determinate")
        self.progress.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

        self.status = ttk.Label(bottom, text="就绪", width=18, anchor="e")
        self.status.pack(side=tk.LEFT)
        self.start_btn = ttk.Button(bottom, text="开始转换", command=self.start_convert)
        self.start_btn.pack(side=tk.LEFT, padx=(8, 0))

        # 日志区
        log_frame = ttk.LabelFrame(self.root, text="日志", padding=(6, 4))
        log_frame.pack(fill=tk.BOTH, expand=False, padx=10, pady=(4, 10))
        self.log = tk.Text(log_frame, height=10, wrap="word", state=tk.DISABLED,
                           background="#1e1e1e", foreground="#d4d4d4", font=("Menlo", 11))
        log_sb = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.log.yview)
        self.log.configure(yscrollcommand=log_sb.set)
        self.log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        log_sb.pack(side=tk.RIGHT, fill=tk.Y)

    # ───────────────────────── 列表操作 ─────────────────────────

    def _add_paths(self, paths: list[str]):
        added = 0
        for p in paths:
            p = os.path.abspath(p)
            if not p.lower().endswith(".qsv"):
                continue
            if p in self.files:
                continue
            self.files[p] = "待转换"
            name = os.path.basename(p)
            try:
                size = human_size(os.path.getsize(p))
            except OSError:
                size = "—"
            self.tree.insert("", tk.END, iid=p, values=("待转换", name, size, p), tags=("wait",))
            added += 1
        return added

    def add_files(self):
        paths = filedialog.askopenfilenames(
            title="选择 QSV 文件", filetypes=[("QSV 视频", "*.qsv"), ("所有文件", "*.*")]
        )
        if paths:
            n = self._add_paths(list(paths))
            self._log(f"添加 {n} 个文件")

    def add_folder(self):
        d = filedialog.askdirectory(title="选择包含 QSV 的文件夹")
        if not d:
            return
        found = engine._find_qsv_files([d], recursive=self.recursive.get())
        n = self._add_paths(found)
        self._log(f"扫描文件夹，添加 {n} 个 QSV 文件")

    def remove_selected(self):
        for iid in self.tree.selection():
            self.tree.delete(iid)
            self.files.pop(iid, None)

    def clear_list(self):
        if self.busy:
            return
        self.tree.delete(*self.tree.get_children())
        self.files.clear()

    def choose_out_dir(self):
        d = filedialog.askdirectory(title="选择输出目录")
        if d:
            self.out_dir = d
            self.out_label.config(text=f"输出目录：{d}")

    # ───────────────────────── 转换 ─────────────────────────

    def start_convert(self):
        if self.busy:
            return
        pending = [p for p, s in self.files.items() if s in ("待转换", "失败")]
        if not pending:
            messagebox.showinfo("提示", "列表里没有需要转换的文件。")
            return
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            messagebox.showerror("缺少 ffmpeg", "请先安装 ffmpeg / ffprobe（brew install ffmpeg）。")
            return

        self.busy = True
        self.start_btn.config(state=tk.DISABLED)
        self.progress.config(maximum=len(pending), value=0)
        self._set_status(f"0 / {len(pending)}")

        self.worker = threading.Thread(
            target=self._worker, args=(pending,), daemon=True
        )
        self.worker.start()

    def _worker(self, pending: list[str]):
        total = len(pending)
        ok = fail = 0
        for idx, path in enumerate(pending, 1):
            self.q.put(("state", path, "转换中…", "doing"))
            buf = StringIO()
            try:
                with redirect_stdout(buf), redirect_stderr(buf):
                    success = engine.convert_one(
                        path,
                        output_dir=self.out_dir,
                        skip_existing=self.skip_existing.get(),
                        verbose=False,
                    )
            except Exception as exc:  # 兜底，不让线程崩
                success = False
                buf.write(f"[EXCEPTION] {exc}\n")

            self.q.put(("log", buf.getvalue()))
            if success:
                ok += 1
                self.q.put(("state", path, "成功", "ok"))
            else:
                fail += 1
                self.q.put(("state", path, "失败", "fail"))
            self.q.put(("progress", idx, total, ok, fail))

        self.q.put(("finished", ok, fail))

    # ───────────────────────── 队列回传 ─────────────────────────

    def _poll_queue(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "state":
                    _, path, state, tag = msg
                    if self.tree.exists(path):
                        name = os.path.basename(path)
                        size = human_size(os.path.getsize(path)) if os.path.exists(path) else "—"
                        self.tree.item(path, values=(state, name, size, path), tags=(tag,))
                elif kind == "log":
                    self._log(msg[1])
                elif kind == "progress":
                    _, idx, total, ok, fail = msg
                    self.progress.config(value=idx)
                    self._set_status(f"{idx} / {total}  成功 {ok} 失败 {fail}")
                elif kind == "finished":
                    _, ok, fail = msg
                    self.busy = False
                    self.start_btn.config(state=tk.NORMAL)
                    self._set_status(f"完成：成功 {ok}，失败 {fail}")
                    self._log(f"==== 结束：成功 {ok}，失败 {fail} ====")
                    if fail:
                        messagebox.showwarning("转换结束", f"{fail} 个文件失败，详见日志。")
        except queue.Empty:
            pass
        self.root.after(120, self._poll_queue)

    def _set_status(self, text: str):
        self.status.config(text=text)

    def _log(self, text: str):
        if not text.strip():
            return
        self.log.config(state=tk.NORMAL)
        self.log.insert(tk.END, text if text.endswith("\n") else text + "\n")
        self.log.see(tk.END)
        self.log.config(state=tk.DISABLED)


def main():
    root = tk.Tk()
    QsvApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
