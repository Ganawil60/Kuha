"""Kuha - video and audio downloader for Windows 10 and 11."""
import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
from PIL import ImageTk

import core
import errorlog
import theme as t
from images_page import ImagesPage
from preview import PreviewPane
from widgets import button, dropdown, font, load_fonts

APP = "Kuha"
LEFT_MIN, PREVIEW_MIN, SPLIT_WIDTH = 560, 320, 1240
SIGN_IN = ["No sign-in", "Firefox", "Chrome", "Edge", "Brave", "cookies.txt file"]
SETTINGS = Path(os.getenv("APPDATA") or Path.home() / ".config") / APP / "settings.json"
OLD_FOLDERS = [Path("C:/Downloads/Kuha"), Path.home() / "Downloads" / APP]
FOLDER_VERSION = 3


def default_folder():
    """Kuha folder inside the user's Downloads folder (This PC > Downloads)."""
    return core.downloads_dir() / APP


def load_settings():
    start = default_folder()
    data = {"folder": str(start), "folder_version": 0, "format": "MP4",
            "quality": {}, "tags": True, "signin": SIGN_IN[0], "cookie_file": ""}
    try:
        saved = json.loads(SETTINGS.read_text(encoding="utf-8"))
        data.update({k: v for k, v in saved.items()
                     if k in data and isinstance(v, type(data[k]))})
    except (OSError, ValueError, AttributeError):
        pass
    # earlier versions used other default folders: move those to the new one, once
    if data["folder_version"] < FOLDER_VERSION:
        if Path(data["folder"]) in OLD_FOLDERS:
            data["folder"] = str(start)
        data["folder_version"] = FOLDER_VERSION
    if data["format"] not in core.QUALITIES:
        data["format"] = "MP4"
    if data["signin"] not in SIGN_IN:
        data["signin"] = SIGN_IN[0]
    return data


def reveal(path):
    path = Path(path)
    if os.name == "nt":
        if path.is_file():
            subprocess.Popen(f'explorer /select,"{path}"')
        else:
            os.startfile(path)
    else:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, str(path if path.is_dir() else path.parent)])


class Row(ctk.CTkFrame):
    """One download in the list."""

    def __init__(self, master, app, job):
        super().__init__(master, fg_color=t.CANVAS, border_color=t.HAIRLINE,
                         border_width=1, corner_radius=t.CARD_RADIUS)
        self.app, self.job = app, job
        self.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(self, text=job["format"], width=44, height=24, font=font(12, mono=True),
                     fg_color=t.SOFT_2, corner_radius=4, text_color=t.INK
                     ).grid(row=0, column=0, rowspan=2, padx=(14, 12), pady=12)
        self.title = ctk.CTkLabel(self, text="", anchor="w", width=100,
                                  font=font(14, "medium"), text_color=t.INK, height=20)
        self.title.grid(row=0, column=1, sticky="ew", pady=(10, 0))
        self.status = ctk.CTkLabel(self, text="Queued", anchor="w", width=100,
                                   font=font(12, mono=True), text_color=t.MUTE, height=18)
        self.status.grid(row=1, column=1, sticky="ew", pady=(2, 0))
        self.actions = ctk.CTkFrame(self, fg_color="transparent")
        self.actions.grid(row=0, column=2, rowspan=2, padx=12)
        self.bar = ctk.CTkProgressBar(self, height=3, corner_radius=2,
                                      fg_color=t.HAIRLINE, progress_color=t.INK)
        self.set_progress(0)
        self.bar.grid(row=2, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 10))
        self.set_title(job["url"])
        self.show_actions("active")

    def set_progress(self, value):
        # Tk draws a dot at zero, so hide the fill until there is progress
        self.bar.configure(progress_color=t.INK if value else t.HAIRLINE)
        self.bar.set(value)

    def set_title(self, text):
        self.title.configure(text=text if len(text) <= 44 else text[:43] + "…")

    def set_status(self, text, color=t.MUTE):
        self.status.configure(text=text if len(text) <= 52 else text[:51] + "…",
                              text_color=color)

    def show_actions(self, state):
        for w in self.actions.winfo_children():
            w.destroy()
        if state == "active":
            button(self.actions, "Cancel", lambda: self.app.cancel(self.job),
                   width=72).pack(side="left")
            return
        if state == "done":
            button(self.actions, "Show file", lambda: reveal(self.job["files"][0]),
                   width=86).pack(side="left", padx=(0, 6))
        else:
            button(self.actions, "Retry", lambda: self.app.retry(self.job),
                   width=72).pack(side="left", padx=(0, 6))
        button(self.actions, "✕", lambda: self.app.remove(self.job),
               width=32).pack(side="left")


class Kuha(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=t.SOFT)
        load_fonts()
        ctk.set_appearance_mode("light")
        self.settings = load_settings()
        self.jobs, self.events, self.pending = [], queue.Queue(), queue.Queue()
        self.title(APP)
        self.geometry("920x760")
        self.minsize(LEFT_MIN, 660)
        self._set_icon()
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.preview_open, self.preview_token, self._normal_width = False, None, None
        self._nav()
        self._split()
        self._hero()
        self._composer()
        self._list()
        self._footer()
        self.images_page = ImagesPage(self, self, SIGN_IN)
        self.images_page.grid(row=2, column=0, sticky="nsew")
        self.images_page.grid_remove()
        self.images_page.signin.set(self.settings["signin"])
        self.show_folder()
        self.show_page("Video & audio")
        self.set_format(self.settings["format"])
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        # One worker: downloads run in order, which sites are less likely to block.
        threading.Thread(target=self._worker, daemon=True).start()
        self.after(100, self._poll)

    # ---------- layout ----------
    def _set_icon(self):
        try:
            ico = core.resource_dir() / "assets" / "kuha.ico"
            if os.name == "nt" and ico.is_file():
                self.iconbitmap(str(ico))
            else:
                self._icon = ImageTk.PhotoImage(t.app_icon(64))
                self.iconphoto(True, self._icon)
        except Exception:
            pass  # the icon is cosmetic

    def _nav(self):
        nav = ctk.CTkFrame(self, fg_color=t.CANVAS, corner_radius=0, height=56)
        nav.grid(row=0, column=0, sticky="ew")
        self._logo = ctk.CTkImage(t.app_icon(), size=(24, 24))
        ctk.CTkLabel(nav, text="  " + APP, image=self._logo, compound="left",
                     font=font(18, "semibold"), text_color=t.INK
                     ).pack(side="left", padx=20, pady=12)
        button(nav, "Open folder", self.open_folder, width=104).pack(side="right", padx=20)
        self.copy_button = button(nav, "Copy error", self.copy_error, width=96)
        self.copy_button.pack(side="right")
        self.tabs = {}
        for name in ("Video & audio", "Stories & photos"):
            tab = button(nav, name, lambda n=name: self.show_page(n), width=100)
            tab.pack(side="left", padx=(0, 6))
            self.tabs[name] = tab
        ctk.CTkFrame(self, height=1, fg_color=t.HAIRLINE, corner_radius=0
                     ).grid(row=1, column=0, sticky="ew")

    def show_page(self, name):
        if name == "Stories & photos":
            self.split.grid_remove()
            self.images_page.grid()
        else:
            self.images_page.grid_remove()
            self.split.grid()
        for label, tab in self.tabs.items():
            active = label == name
            tab.configure(fg_color=t.SOFT_2 if active else t.CANVAS,
                          text_color=t.INK if active else t.BODY, border_width=0)

    def copy_error(self):
        """Put the latest error report on the clipboard."""
        report = errorlog.last_report
        if report:
            self.clipboard_clear()
            self.clipboard_append(report)
        self.copy_button.configure(text="Copied" if report else "No errors")
        self.after(1800, lambda: self.copy_button.configure(text="Copy error"))

    def _split(self):
        """Two panes with a divider the user can drag."""
        self.split = tk.PanedWindow(
            self, orient="horizontal", bg=t.HAIRLINE, bd=0, sashwidth=6,
            sashrelief="flat", sashcursor="sb_h_double_arrow", opaqueresize=True)
        self.split.grid(row=2, column=0, sticky="nsew")
        self.left = ctk.CTkFrame(self.split, fg_color=t.SOFT, corner_radius=0)
        self.left.grid_columnconfigure(0, weight=1)
        self.left.grid_rowconfigure(2, weight=1)
        self.split.add(self.left, stretch="always", width=920,
                       minsize=self._px(LEFT_MIN))
        self.preview = PreviewPane(self.split, self.download_preview,
                                   self.close_preview, self.retry_preview)

    def _px(self, value):
        return int(value * self._get_window_scaling())

    def _hero(self):
        self.hero_label = ctk.CTkLabel(self.left, text="", height=156, width=1)
        self.hero_label.grid(row=0, column=0, sticky="ew")
        self._hero_width, self._hero_job = 0, None
        self.left.bind("<Configure>", self._on_resize, add="+")
        self._draw_hero(920)

    def _on_resize(self, event):
        width = int(event.width / self._get_window_scaling())
        if abs(width - self._hero_width) > 4:
            if self._hero_job:
                self.after_cancel(self._hero_job)
            self._hero_job = self.after(80, lambda: self._draw_hero(width))

    def _draw_hero(self, width):
        self._hero_width, self._hero_job = width, None
        self._hero_img = ctk.CTkImage(t.hero(width, 156), size=(width, 156))
        self.hero_label.configure(image=self._hero_img)

    def _composer(self):
        card = ctk.CTkFrame(self.left, fg_color=t.CANVAS, border_color=t.HAIRLINE,
                            border_width=1, corner_radius=12)
        card.grid(row=1, column=0, sticky="ew", padx=24)
        card.grid_columnconfigure(0, weight=1)

        top = ctk.CTkFrame(card, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 0))
        top.grid_columnconfigure(0, weight=1)
        self.url = ctk.CTkEntry(
            top, height=44, corner_radius=t.RADIUS, border_width=1,
            border_color=t.HAIRLINE, fg_color=t.CANVAS, text_color=t.INK,
            placeholder_text="Paste a video link", placeholder_text_color=t.MUTE,
            font=font(15))
        self.url.grid(row=0, column=0, sticky="ew")
        self.url.bind("<Return>", lambda _e: self.open_preview())
        button(top, "Paste", self.paste, width=72, height=44).grid(row=0, column=1, padx=8)
        button(top, "Preview", self.open_preview, primary=True, width=110, height=44
               ).grid(row=0, column=2)

        self.message = ctk.CTkLabel(card, text="", anchor="w", height=18,
                                    font=font(12), text_color=t.ERROR)
        self.message.grid(row=1, column=0, sticky="ew", padx=18, pady=(3, 3))

        row = ctk.CTkFrame(card, fg_color="transparent")
        row.grid(row=2, column=0, sticky="ew", padx=16)
        self.formats = ctk.CTkSegmentedButton(
            row, values=list(core.QUALITIES), command=self.set_format, height=32,
            width=210, corner_radius=t.RADIUS, font=font(13, "medium"),
            fg_color=t.SOFT_2, unselected_color=t.SOFT_2,
            unselected_hover_color=t.HAIRLINE, selected_color=t.INK,
            selected_hover_color=t.INK_HOVER, text_color=t.CANVAS)
        self.formats.pack(side="left")
        self.quality = dropdown(row, ["Best"], self.set_quality, 112)
        self.quality.pack(side="left", padx=10)
        self.tags = ctk.CTkCheckBox(
            row, text="Tags and cover art", font=font(13), text_color=t.BODY,
            checkbox_width=18, checkbox_height=18, corner_radius=4, border_width=1,
            border_color="#a1a1a1", fg_color=t.INK, hover_color=t.INK_HOVER,
            checkmark_color=t.CANVAS, command=self.save)
        if self.settings["tags"]:
            self.tags.select()
        self.tags.pack(side="left", padx=4)
        account = ctk.CTkFrame(card, fg_color="transparent")
        account.grid(row=3, column=0, sticky="ew", padx=16, pady=(10, 0))
        ctk.CTkLabel(account, text="SIGN-IN", font=font(11, mono=True),
                     text_color=t.MUTE).pack(side="left")
        self.signin = dropdown(account, SIGN_IN, self.set_signin, 150)
        self.signin.set(self.settings["signin"])
        self.signin.pack(side="left", padx=12)

        ctk.CTkFrame(card, height=1, fg_color=t.HAIRLINE, corner_radius=0).grid(
            row=4, column=0, sticky="ew", padx=1, pady=(14, 0))
        save = ctk.CTkFrame(card, fg_color="transparent")
        save.grid(row=5, column=0, sticky="ew", padx=16, pady=10)
        ctk.CTkLabel(save, text="SAVE TO", font=font(11, mono=True),
                     text_color=t.MUTE).pack(side="left")
        button(save, "Change", self.choose_folder, width=76, height=28).pack(side="right")
        self.folder_label = ctk.CTkLabel(save, text="", anchor="w", width=100,
                                         font=font(12, mono=True), text_color=t.BODY)
        self.folder_label.pack(side="left", fill="x", expand=True, padx=12)
        self.show_folder()

    def _list(self):
        wrap = ctk.CTkFrame(self.left, fg_color="transparent")
        wrap.grid(row=2, column=0, sticky="nsew", padx=24, pady=(14, 0))
        wrap.grid_columnconfigure(0, weight=1)
        wrap.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(wrap, text="DOWNLOADS", font=font(12, mono=True),
                     text_color=t.BODY).grid(row=0, column=0, sticky="w")
        button(wrap, "Clear finished", self.clear_finished, width=108, height=28
               ).grid(row=0, column=1, sticky="e")
        self.list = ctk.CTkScrollableFrame(
            wrap, fg_color=t.SOFT, corner_radius=0, scrollbar_button_color=t.HAIRLINE,
            scrollbar_button_hover_color=t.MUTE)
        self.list.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(8, 0))
        self.list.grid_columnconfigure(0, weight=1)
        self.empty = ctk.CTkLabel(
            self.list, text="No downloads yet.\nPaste a link above to start.",
            font=font(13), text_color=t.MUTE, height=90, fg_color=t.CANVAS,
            corner_radius=t.CARD_RADIUS)
        self.empty.grid(row=0, column=0, sticky="ew")

    def _footer(self):
        ctk.CTkLabel(self.left, text="Only download videos you own or have permission to save.",
                     font=font(11, mono=True), text_color=t.MUTE
                     ).grid(row=3, column=0, pady=6)

    # ---------- settings ----------
    def save(self):
        self.settings["tags"] = bool(self.tags.get())
        try:
            SETTINGS.parent.mkdir(parents=True, exist_ok=True)
            SETTINGS.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
        except OSError:
            pass  # settings are a convenience only

    def set_format(self, fmt):
        self.settings["format"] = fmt
        self.formats.set(fmt)
        # white text on the black segment, black text on the others
        for name, seg in self.formats._buttons_dict.items():
            seg.configure(text_color=t.CANVAS if name == fmt else t.INK)
        choices = core.QUALITIES[fmt]
        chosen = self.settings["quality"].get(fmt, choices[0])
        self.quality.configure(values=choices)
        self.quality.set(chosen if chosen in choices else choices[0])
        self.preview.set_choice(fmt, self.quality.get())
        self.save()

    def set_quality(self, value):
        self.settings["quality"][self.settings["format"]] = value
        self.preview.set_choice(self.settings["format"], value)
        self.save()

    def set_signin(self, value):
        if value == "cookies.txt file":
            path = filedialog.askopenfilename(
                title="Choose cookies.txt", filetypes=[("Text file", "*.txt")])
            if not path:
                self._sync_signin()
                return
            self.settings["cookie_file"] = path
        self.settings["signin"] = value
        self._sync_signin()
        self.save()

    def _sync_signin(self):
        # both pages share one sign-in choice
        self.signin.set(self.settings["signin"])
        self.images_page.signin.set(self.settings["signin"])

    def choose_folder(self):
        path = filedialog.askdirectory(initialdir=str(Path.home()))
        if path:
            self.settings["folder"] = str(Path(path))
            self.show_folder()
            self.save()

    def show_folder(self):
        text = self.settings["folder"]
        short = text if len(text) <= 42 else "…" + text[-41:]
        self.folder_label.configure(text=short)
        if hasattr(self, "images_page"):
            self.images_page.folder_label.configure(text="SAVE TO  " + short)

    def open_folder(self):
        try:
            path = Path(self.settings["folder"])
            path.mkdir(parents=True, exist_ok=True)
            reveal(path)
        except OSError as e:
            self.notify(f"Could not open the folder: {e}")

    # ---------- jobs ----------
    def notify(self, text):
        self.message.configure(text=text)

    def paste(self):
        try:
            text = self.clipboard_get()
        except Exception:
            self.notify("The clipboard has no text.")
            return
        self.url.delete(0, "end")
        self.url.insert(0, text.strip())
        self.notify("")

    def sign_in_options(self):
        signin = self.settings["signin"]
        return (signin if signin in SIGN_IN[1:5] else None,
                self.settings["cookie_file"] if signin == "cookies.txt file" else None)

    # ---------- preview ----------
    def open_preview(self):
        url = core.clean_url(self.url.get())
        if not url:
            return self.notify("Paste a link first.")
        if not core.detect_site(url):
            return self.notify("Use a YouTube, Facebook, X or Instagram link.")
        if core.is_playlist_only(url):
            return self.notify("Playlists are not supported. Paste a single video link.")
        self.notify("")
        self._show_pane()
        self._load_preview(url)

    def retry_preview(self):
        self._load_preview(self.preview.url)

    def _load_preview(self, url):
        token = self.preview_token = object()  # results of older requests are ignored
        self.preview.show_loading(url)
        browser, cookie_file = self.sign_in_options()

        def work():
            try:
                result = ("preview", core.fetch_info(url, browser, cookie_file))
            except Exception as e:
                result = ("preview_error", core.friendly_error(e))
            self.events.put((None, token, *result))

        # separate thread, so a preview never waits behind a running download
        threading.Thread(target=work, daemon=True).start()

    def _show_pane(self):
        if self.preview_open:
            return
        self.preview_open = True
        self.update_idletasks()
        scale = self._get_window_scaling()
        width = int(self.winfo_width() / scale)
        height = int(self.winfo_height() / scale)
        self._normal_width = None
        # widen the window to make room, as far as the screen allows
        if self.state() != "zoomed":
            screen = int(self.winfo_screenwidth() / scale)
            target = min(max(width, SPLIT_WIDTH), screen)
            if target > width:
                self._normal_width = width
                x = max(0, min(self.winfo_x(),
                               self.winfo_screenwidth() - self._px(target)))
                self.geometry(f"{target}x{height}+{x}+{max(0, self.winfo_y())}")
                width = target
        right = max(PREVIEW_MIN, min(400, width - LEFT_MIN - 6))
        self.split.add(self.preview, stretch="never", width=self._px(right),
                       minsize=self._px(PREVIEW_MIN))
        self.minsize(LEFT_MIN + PREVIEW_MIN + 6, 660)
        self.update_idletasks()
        self.split.sash_place(0, self._px(width - right - 6), 0)

    def close_preview(self):
        if not self.preview_open:
            return
        self.preview_open, self.preview_token = False, None
        self.split.forget(self.preview)
        self.minsize(LEFT_MIN, 660)
        if self._normal_width and self.state() != "zoomed":
            height = int(self.winfo_height() / self._get_window_scaling())
            self.geometry(f"{self._normal_width}x{height}")

    def download_preview(self):
        if self.preview.state == "ready":
            url = self.preview.url
            if core.clean_url(self.url.get()) == url:
                self.url.delete(0, "end")
            self.add_job(url)
            self.close_preview()

    # ---------- jobs ----------
    def add_job(self, url):
        browser, cookie_file = self.sign_in_options()
        job = {"url": url, "format": self.settings["format"],
               "quality": self.quality.get(),
               "folder": str(core.kind_folder(self.settings["folder"], self.settings["format"])),
               "tags": bool(self.tags.get()),
               "browser": browser, "cookie_file": cookie_file}
        self.notify("")
        self.empty.grid_remove()
        self._next_row = getattr(self, "_next_row", 0) + 1
        job["row"] = Row(self.list, self, job)
        job["row"].grid(row=self._next_row, column=0, sticky="ew", pady=(0, 8))
        self.jobs.append(job)
        self.start(job)

    def start(self, job):
        job.update(state="queued", cancel=threading.Event(), files=[])
        job["row"].set_status("Queued")
        job["row"].set_progress(0)
        job["row"].show_actions("active")
        self.pending.put((job, job["cancel"]))

    def retry(self, job):
        # use the current sign-in choice, so a sign-in error can be fixed and retried
        job["browser"], job["cookie_file"] = self.sign_in_options()
        self.start(job)

    def cancel(self, job):
        job["cancel"].set()
        if job["state"] == "queued":
            self.finish(job, "cancelled", "Cancelled")
        else:
            job["row"].set_status("Cancelling…")

    def remove(self, job):
        job["row"].destroy()
        self.jobs.remove(job)
        if not self.jobs:
            self.empty.grid()

    def clear_finished(self):
        for job in [j for j in self.jobs if j["state"] in ("done", "error", "cancelled")]:
            self.remove(job)

    def finish(self, job, state, text, color=t.MUTE):
        job["state"] = state
        job["row"].set_status(text, color)
        job["row"].set_progress(1 if state == "done" else 0)
        job["row"].show_actions("done" if state == "done" else "retry")

    def _worker(self):
        """Background thread. It never touches the UI directly."""
        while True:
            job, cancel = self.pending.get()
            if cancel.is_set():
                continue

            def update(job=job, cancel=cancel, **info):
                self.events.put((job, cancel, "progress", info))

            try:
                update(stage="Starting")
                files = core.download(
                    job["url"], job["format"], job["quality"], job["folder"], update,
                    cancel, job["tags"], job["browser"], job["cookie_file"])
                self.events.put((job, cancel, "done", files))
            except Exception as e:
                kind = "cancelled" if cancel.is_set() else "error"
                self.events.put((job, cancel, kind, core.friendly_error(e)))

    def _poll(self):
        while not self.events.empty():
            job, token, kind, data = self.events.get()
            if kind.startswith("images"):
                try:
                    self.images_page.handle(token, kind, data)
                except Exception:
                    self.images_page.get.configure(text="Get items", state="normal")
                    self.images_page.say("The images could not be displayed.", t.ERROR)
                continue
            if kind.startswith("preview"):
                if token is self.preview_token:
                    self._preview_result(kind, data)
                continue
            if token is not job.get("cancel") or job not in self.jobs:
                continue  # an old attempt, or the row was removed
            if kind == "done":
                job["files"] = data
                size = sum(f.stat().st_size for f in data if f.exists()) / 1048576
                extra = f" · {len(data)} files" if len(data) > 1 else ""
                job["row"].set_title(data[0].stem)
                self.finish(job, "done", f"Saved · {size:.1f} MB{extra}", t.LINK)
            elif kind == "error":
                self.finish(job, "error", data, t.ERROR)
            elif kind == "cancelled":
                self.finish(job, "cancelled", "Cancelled")
            elif job["state"] in ("queued", "running") and not token.is_set():
                job["state"] = "running"
                self._progress(job["row"], data)
        self.after(100, self._poll)

    def _preview_result(self, kind, data):
        url = self.preview.url
        try:
            if kind == "preview":
                self.preview.show_info(url, data, core.detect_site(url))
                self.preview.set_choice(self.settings["format"], self.quality.get())
            else:
                self.preview.show_error(url, data)
        except Exception:
            self.preview.show_error(url, "The preview could not be displayed.")

    def _progress(self, row, info):
        if info.get("title"):
            row.set_title(info["title"])
        text = info.get("stage", "")
        percent = info.get("percent")
        if percent is not None:
            row.set_progress(percent)
            if text == "Downloading":
                text += f" · {percent:.0%}"
        if info.get("speed"):
            text += f" · {info['speed'] / 1048576:.1f} MB/s"
        if info.get("eta") is not None:
            text += f" · {int(info['eta'])}s left"
        row.set_status(text, t.BODY)

    def on_close(self):
        active = [j for j in self.jobs if j["state"] in ("queued", "running")]
        if active or self.images_page.saving:
            from tkinter import messagebox
            if not messagebox.askyesno(APP, "Downloads are still running. Quit anyway?"):
                return
            for job in active:
                job["cancel"].set()
            self._wait_then_quit(active, 30)
        else:
            self.destroy()

    def _wait_then_quit(self, jobs, tries):
        # give the worker a moment to delete its temporary folder
        if tries and any(j["state"] == "running" for j in jobs):
            self.after(100, lambda: self._wait_then_quit(jobs, tries - 1))
        else:
            self.destroy()


if __name__ == "__main__":
    if os.name == "nt":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Kuha.Downloader")
    Kuha().mainloop()
