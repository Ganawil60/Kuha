"""Shared styled controls."""
import customtkinter as ctk

import theme as t


def load_fonts():
    for f in t.FONT_DIR.glob("*.ttf"):
        ctk.FontManager.load_font(str(f))


def font(size=14, weight="regular", mono=False):
    # On Windows each Geist weight registers as its own family name.
    if mono:
        return ctk.CTkFont("Geist Mono", size)
    family = {"regular": "Geist", "medium": "Geist Medium",
              "semibold": "Geist SemiBold"}[weight]
    return ctk.CTkFont(family, size)


def button(master, text, command, primary=False, width=90, height=32, **kw):
    return ctk.CTkButton(
        master, text=text, command=command, width=width, height=height,
        corner_radius=t.RADIUS, font=font(14, "medium"),
        fg_color=t.INK if primary else t.CANVAS,
        hover_color=t.INK_HOVER if primary else t.SOFT_2,
        text_color=t.CANVAS if primary else t.INK,
        text_color_disabled=t.MUTE,
        border_width=0 if primary else 1, border_color=t.HAIRLINE, **kw)


def dropdown(master, values, command, width):
    return ctk.CTkOptionMenu(
        master, values=values, command=command, width=width, height=32,
        corner_radius=t.RADIUS, font=font(13), dropdown_font=font(13),
        fg_color=t.SOFT_2, button_color=t.SOFT_2, button_hover_color=t.HAIRLINE,
        text_color=t.INK, dropdown_fg_color=t.CANVAS, dropdown_text_color=t.INK,
        dropdown_hover_color=t.SOFT_2)
