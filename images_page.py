"""The Instagram Images page: list the images in a post, pick some, save them."""
import io
import threading

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageOps

import core
import fb_story
import ig_images
import theme as t
from widgets import button, dropdown, font

CARD, THUMB = 184, 160


def card_picture(item):
    """The square thumbnail for a card. Videos get a play icon on top."""
    if item.get("data"):
        source = Image.open(io.BytesIO(item["data"]))
    elif item.get("thumb"):
        try:
            source = Image.open(io.BytesIO(item["thumb"]))
        except Exception:
            source = None
    else:
        source = None
    size = source.size if source else None
    if source is None:
        base = Image.new("RGB", (THUMB * 2, THUMB * 2), t.INK)
    else:
        with source:
            base = ImageOps.pad(source.convert("RGB"), (THUMB * 2, THUMB * 2),
                                color=t.SOFT_2)
    if item["kind"] == "video":
        layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        c, r = THUMB, 46
        d.ellipse((c - r, c - r, c + r, c + r), fill=(23, 23, 23, 190))
        d.polygon([(c - 15, c - 26), (c - 15, c + 26), (c + 28, c)],
                  fill=(255, 255, 255, 255))
        base = Image.alpha_composite(base.convert("RGBA"), layer).convert("RGB")
    return base, size


class ImagesPage(ctk.CTkFrame):
    def __init__(self, master, app, sign_in_choices):
        super().__init__(master, fg_color=t.SOFT, corner_radius=0)
        self.app = app
        self.images, self.selected, self.cards = [], set(), []
        self.token, self.columns, self.saving = None, 0, False
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=24, pady=(22, 14))
        ctk.CTkLabel(head, text="Stories and photos.", font=font(30, "semibold"),
                     text_color=t.INK).pack(anchor="w")
        ctk.CTkLabel(head, text="Paste an Instagram post or story link, or a Facebook story link. Photos and videos.",
                     font=font(14), text_color=t.BODY).pack(anchor="w")

        card = ctk.CTkFrame(self, fg_color=t.CANVAS, border_color=t.HAIRLINE,
                            border_width=1, corner_radius=12)
        card.grid(row=1, column=0, sticky="ew", padx=24)
        card.grid_columnconfigure(0, weight=1)
        top = ctk.CTkFrame(card, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 0))
        top.grid_columnconfigure(0, weight=1)
        self.url = ctk.CTkEntry(
            top, height=44, corner_radius=t.RADIUS, border_width=1,
            border_color=t.HAIRLINE, fg_color=t.CANVAS, text_color=t.INK,
            placeholder_text="Paste an Instagram or Facebook story link",
            placeholder_text_color=t.MUTE, font=font(15))
        self.url.grid(row=0, column=0, sticky="ew")
        self.url.bind("<Return>", lambda _e: self.load())
        button(top, "Paste", self.paste, width=72, height=44).grid(row=0, column=1, padx=8)
        self.get = button(top, "Get items", self.load, primary=True, width=120, height=44)
        self.get.grid(row=0, column=2)
        account = ctk.CTkFrame(card, fg_color="transparent")
        account.grid(row=1, column=0, sticky="ew", padx=16, pady=(10, 0))
        ctk.CTkLabel(account, text="SIGN-IN", font=font(11, mono=True),
                     text_color=t.MUTE).pack(side="left")
        self.signin = dropdown(account, sign_in_choices, app.set_signin, 150)
        self.signin.pack(side="left", padx=12)
        ctk.CTkLabel(account, text="Needed for stories", font=font(12),
                     text_color=t.MUTE).pack(side="left")
        self.status = ctk.CTkLabel(card, text="", anchor="w", justify="left", height=18,
                                   wraplength=500, font=font(12), text_color=t.BODY)
        self.status.grid(row=2, column=0, sticky="ew", padx=18, pady=(8, 10))

        tools = ctk.CTkFrame(self, fg_color="transparent")
        tools.grid(row=2, column=0, sticky="ew", padx=24, pady=(14, 8))
        self.count = ctk.CTkLabel(tools, text="ITEMS", font=font(12, mono=True),
                                  text_color=t.BODY)
        self.count.pack(side="left")
        self.none_button = button(tools, "Clear selection", self.select_none,
                                  width=112, height=28)
        self.none_button.pack(side="right")
        self.all_button = button(tools, "Select all", self.select_all,
                                 width=86, height=28)
        self.all_button.pack(side="right", padx=8)

        self.gallery = ctk.CTkScrollableFrame(
            self, fg_color=t.SOFT, corner_radius=0, scrollbar_button_color=t.HAIRLINE,
            scrollbar_button_hover_color=t.MUTE)
        self.gallery.grid(row=3, column=0, sticky="nsew", padx=18)
        self.empty = ctk.CTkLabel(
            self.gallery, text="Nothing here yet.\nPaste a post or story link above to start.",
            font=font(13), text_color=t.MUTE, height=120, fg_color=t.CANVAS,
            corner_radius=t.CARD_RADIUS)
        self.empty.pack(fill="x", padx=6)
        self.grid_frame = ctk.CTkFrame(self.gallery, fg_color="transparent")
        self.bind("<Configure>", self._resize, add="+")

        ctk.CTkFrame(self, height=1, fg_color=t.HAIRLINE, corner_radius=0
                     ).grid(row=4, column=0, sticky="ew", pady=(8, 0))
        foot = ctk.CTkFrame(self, fg_color=t.CANVAS, corner_radius=0)
        foot.grid(row=5, column=0, sticky="ew")
        self.download = button(foot, "Download selected", self.save_selected,
                               primary=True, width=200, height=44)
        self.download.pack(side="right", padx=24, pady=12)
        self.show_button = button(foot, "Show saved", app.open_folder, width=100)
        self.folder_label = ctk.CTkLabel(foot, text="", anchor="w", width=100,
                                         font=font(12, mono=True), text_color=t.BODY)
        self.folder_label.pack(side="left", fill="x", expand=True, padx=24)
        self._update_selection()

    # ---------- loading ----------
    def say(self, text, color=t.BODY):
        self.status.configure(text=text, text_color=color)

    def paste(self):
        try:
            text = self.clipboard_get()
        except Exception:
            return self.say("The clipboard has no text.", t.ERROR)
        self.url.delete(0, "end")
        self.url.insert(0, text.strip())
        self.say("")

    def load(self):
        url = core.clean_url(self.url.get())
        if not url:
            return self.say("Paste a link first.", t.ERROR)
        if ig_images.is_post_link(url):
            engine, explain = ig_images.list_images, ig_images.friendly_error
        elif fb_story.is_story_link(url):
            engine, explain = fb_story.list_images, fb_story.friendly_error
        elif core.detect_site(url) == "Facebook":
            return self.say("Only Facebook story links work here (facebook.com/stories/...). "
                            "Other Facebook photos are not supported.", t.ERROR)
        else:
            return self.say("Use an Instagram post or story link, or a Facebook story "
                            "link. Profiles are not supported.", t.ERROR)
        self.clear()
        token = self.token = object()  # results of older requests are ignored
        browser, cookie_file = self.app.sign_in_options()
        self.say("Reading the post. This can take a while.")
        self.get.configure(text="Loading…", state="disabled")

        def work():
            def progress(done, total):
                self.app.events.put((None, token, "images_progress", (done, total)))
            try:
                result = ("images_ready", engine(
                    url, browser, cookie_file, progress,
                    lambda: token is not self.token))
            except Exception as e:
                result = ("images_error", explain(e))
            self.app.events.put((None, token, *result))

        threading.Thread(target=work, daemon=True).start()

    def handle(self, token, kind, data):
        """Called on the UI thread with results from the worker threads."""
        if kind == "images_saved" or kind == "images_save_error":
            self.saving = False
            self._update_selection()
            if kind == "images_saved":
                saved, errors = data
                if saved:
                    self.show_button.pack(side="right", before=self.folder_label)
                text = (f"Saved {len(saved)} item{'s' if len(saved) != 1 else ''}"
                        if saved else "Nothing was saved")
                if errors:
                    text += f". {len(errors)} failed: {errors[0]}"
                self.say(text + ("." if not errors else ""), t.ERROR if errors else t.LINK)
            else:
                self.say(data, t.ERROR)
            return
        if token is not self.token:
            return
        if kind == "images_progress":
            return self.say(f"Reading item {data[0]} of {data[1]}…")
        self.get.configure(text="Get items", state="normal")
        if kind == "images_error":
            return self.say(data, t.ERROR)
        images, failed = data
        self.show(images)
        photos = sum(1 for i in images if i["kind"] == "image")
        videos = len(images) - photos
        parts = ([f"{photos} photo{'s' if photos != 1 else ''}"] if photos else []) + \
                ([f"{videos} video{'s' if videos != 1 else ''}"] if videos else [])
        note = f"Found {' and '.join(parts)}. Click the ones you want, then download."
        if failed:
            note += f" {failed} could not be loaded."
        self.say(note)

    # ---------- gallery ----------
    def clear(self):
        for card in self.cards:
            card["frame"].destroy()
        self.images, self.selected, self.cards, self.columns = [], set(), [], 0
        self.grid_frame.pack_forget()
        self.empty.pack(fill="x", padx=6)
        self.show_button.pack_forget()
        self._update_selection()

    def show(self, images):
        self.images = images
        self.empty.pack_forget()
        self.grid_frame.pack(fill="x")
        for index, image in enumerate(images):
            frame = ctk.CTkFrame(self.grid_frame, width=CARD, fg_color=t.CANVAS,
                                 border_width=1, border_color=t.HAIRLINE,
                                 corner_radius=t.CARD_RADIUS)
            thumb, size = card_picture(image)
            photo = ctk.CTkImage(thumb, size=(THUMB, THUMB))
            label = (f"Video {index + 1}  \u00b7  mp4" if image["kind"] == "video"
                     else f"Photo {index + 1}  \u00b7  {size[0]}\u00d7{size[1]}")
            view = ctk.CTkLabel(frame, text="", image=photo, cursor="hand2")
            view.pack(padx=12, pady=(12, 6))
            view.bind("<Button-1>", lambda _e, i=index: self.toggle(i))
            check = ctk.CTkCheckBox(
                frame, text=label,
                font=font(11, mono=True), text_color=t.BODY, checkbox_width=18,
                checkbox_height=18, corner_radius=4, border_width=1,
                border_color="#a1a1a1", fg_color=t.INK, hover_color=t.INK_HOVER,
                checkmark_color=t.CANVAS,
                command=lambda i=index: self._from_checkbox(i))
            check.pack(anchor="w", padx=12, pady=(0, 12))
            self.cards.append({"frame": frame, "check": check, "photo": photo})
        self._layout()
        self._update_selection()

    def _resize(self, _event=None):
        if self.cards:
            self._layout()

    def _layout(self):
        width = self.winfo_width() / self._get_widget_scaling()
        columns = max(2, int((width - 56) // (CARD + 12)))
        if columns != self.columns:
            self.columns = columns
            for i, card in enumerate(self.cards):
                card["frame"].grid(row=i // columns, column=i % columns,
                                   padx=6, pady=6, sticky="n")

    def toggle(self, index):
        self.selected ^= {index}
        self._update_selection()

    def _from_checkbox(self, index):
        if self.cards[index]["check"].get():
            self.selected.add(index)
        else:
            self.selected.discard(index)
        self._update_selection()

    def select_all(self):
        self.selected = set(range(len(self.cards)))
        self._update_selection()

    def select_none(self):
        self.selected = set()
        self._update_selection()

    def _update_selection(self):
        for index, card in enumerate(self.cards):
            on = index in self.selected
            card["check"].select() if on else card["check"].deselect()
            card["frame"].configure(border_width=2 if on else 1,
                                    border_color=t.INK if on else t.HAIRLINE)
        total, chosen = len(self.cards), len(self.selected)
        self.count.configure(
            text=f"{chosen} OF {total} SELECTED" if total else "ITEMS")
        state = "normal" if total else "disabled"
        self.all_button.configure(state=state)
        self.none_button.configure(state=state)
        ready = chosen > 0 and not self.saving
        self.download.configure(
            text=f"Download selected ({chosen})" if chosen else "Download selected",
            state="normal" if ready else "disabled",
            fg_color=t.INK if ready else t.SOFT_2)

    # ---------- saving ----------
    def save_selected(self):
        if not self.selected or self.saving:
            return
        chosen = [self.images[i] for i in sorted(self.selected)]
        folder = self.app.settings["folder"]
        self.saving = True
        self._update_selection()
        self.say("Saving…")

        def work():
            try:
                result = ("images_saved", ig_images.save_items(chosen, folder))
            except OSError as e:
                result = ("images_save_error", f"Could not save: {e}"[:180])
            self.app.events.put((None, None, *result))

        threading.Thread(target=work, daemon=True).start()
