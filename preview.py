"""The preview pane shown on the right side."""
import io
import webbrowser

import customtkinter as ctk
from PIL import Image

import core
import theme as t
from widgets import button, font

MAX_IMAGE_HEIGHT = 300


class PreviewPane(ctk.CTkFrame):
    def __init__(self, master, on_download, on_close, on_retry):
        super().__init__(master, fg_color=t.CANVAS, corner_radius=0)
        self.on_download, self.on_retry = on_download, on_retry
        self.picture, self._width = None, 0
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 10))
        ctk.CTkLabel(head, text="PREVIEW", font=font(12, mono=True),
                     text_color=t.BODY).pack(side="left")
        button(head, "\u2715", on_close, width=32, height=28).pack(side="right")

        self.body = ctk.CTkScrollableFrame(
            self, fg_color=t.CANVAS, corner_radius=0,
            scrollbar_button_color=t.HAIRLINE, scrollbar_button_hover_color=t.MUTE)
        self.body.grid(row=1, column=0, sticky="nsew", padx=8)
        self.body.grid_columnconfigure(0, weight=1)
        self.image = ctk.CTkLabel(self.body, text="", height=180, fg_color=t.SOFT_2,
                                  corner_radius=t.CARD_RADIUS, font=font(13),
                                  text_color=t.MUTE)
        self.image.grid(row=0, column=0, sticky="ew", padx=8)
        self.title = self._text(1, font(18, "semibold"), t.INK, (14, 0))
        self.meta = self._text(2, font(12, mono=True), t.BODY, (8, 0))
        self.note = self._text(3, font(13), t.BODY, (10, 0))

        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=2, column=0, sticky="ew", padx=20, pady=16)
        foot.grid_columnconfigure(0, weight=1)
        self.action = button(foot, "Download", on_download, primary=True, height=44)
        self.action.grid(row=0, column=0, sticky="ew")
        self.watch = button(foot, "Open in browser", self._open, height=32)
        self.watch.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        self.url, self.state = "", "empty"
        self.bind("<Configure>", self._resize, add="+")

    def _text(self, row, text_font, color, pady):
        label = ctk.CTkLabel(self.body, text="", anchor="w", justify="left",
                             font=text_font, text_color=color, height=18,
                             wraplength=300)
        label.grid(row=row, column=0, sticky="ew", padx=8, pady=pady)
        return label

    def _open(self):
        if self.url:
            webbrowser.open(self.url)

    def _reset(self, url, state, placeholder):
        self.url, self.state, self.picture = url, state, None
        # CustomTkinter keeps the old picture unless it is cleared on the Tk label
        self.image.configure(image=None, text=placeholder, height=180)
        self.image._label.configure(image="")
        for label in (self.title, self.meta, self.note):
            label.configure(text="", text_color=t.BODY)
        self.title.configure(text_color=t.INK)

    def show_loading(self, url):
        self._reset(url, "loading", "Loading preview\u2026")
        self.note.configure(text="Reading the link. This can take a few seconds.")
        self.action.configure(text="Please wait", state="disabled",
                              fg_color=t.SOFT_2, command=self.on_download)

    def show_error(self, url, message):
        self._reset(url, "error", "No preview")
        self.title.configure(text="Could not load this link.")
        self.note.configure(text=message, text_color=t.ERROR)
        self.action.configure(text="Try again", state="normal", fg_color=t.INK,
                              command=self.on_retry)

    def show_info(self, url, info, site):
        self._reset(url, "ready", "No thumbnail")
        if info.get("thumbnail"):
            try:
                picture = Image.open(io.BytesIO(info["thumbnail"])).convert("RGB")
                picture.thumbnail((960, 960))
                self.picture = picture
                self.image.configure(text="")
            except Exception:
                pass  # unreadable image: keep the placeholder
        self.title.configure(text=info["title"][:200])
        parts = [site, info.get("uploader"), core.format_duration(info.get("duration"))]
        self.meta.configure(text="\n".join(str(p)[:60] for p in parts if p))
        notes = []
        if info.get("max_resolution"):
            notes.append(f"Video available up to {info['max_resolution']}p.")
        if info.get("count", 1) > 1:
            notes.append(f"This post has {info['count']} videos. The first is shown; "
                         "Download saves all of them.")
        if info.get("signin_skipped"):
            notes.append("Your browser's sign-in could not be read, so this was loaded "
                         "without it. Public posts work; private ones will not.")
        notes.append("Check that this is the right video, then download.")
        self.note.configure(text="\n\n".join(notes))
        self.action.configure(state="normal", fg_color=t.INK, command=self.on_download)
        self._width = 0
        self._resize()

    def set_choice(self, fmt, quality):
        if self.state == "ready":
            detail = "" if fmt == "M4A" else f" \u00b7 {quality}"
            self.action.configure(text=f"Download {fmt}{detail}")

    def _resize(self, _event=None):
        width = int(self.winfo_width() / self._get_widget_scaling())
        if width < 100 or abs(width - self._width) < 4:
            return
        self._width = width
        inner = max(180, width - 56)
        for label in (self.title, self.meta, self.note):
            label.configure(wraplength=inner)
        if self.picture:
            w, h = self.picture.size
            scale = min(inner / w, MAX_IMAGE_HEIGHT / h)
            size = (max(1, int(w * scale)), max(1, int(h * scale)))
            self._ctk_image = ctk.CTkImage(self.picture, size=size)
            self.image.configure(image=self._ctk_image, height=size[1])
