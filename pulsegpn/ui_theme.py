# -*- coding: utf-8 -*-
"""Flat dark-indigo UI theme, supersampled PIL widgets, and Windows 11 dark caption styling."""

import ctypes
import math
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageFilter, ImageTk

# Exact palette derived from reference UI
P = {
    "BG_ROOT": "#1A1B2A",
    "BG_RAIL": "#735CE8",
    "BG_RAIL_HOVER": "#8470F2",
    "BG_RAIL_MUTED": "#402EA0",
    "BG_RAIL_AVATAR": "#5B46CE",
    "BG_DRAWER": "#222336",
    "BG_CARD": "#232539",
    "BG_CARD_ACTIVE": "#2E3047",
    "BG_CARD_HOVER": "#343652",
    "BG_CARD_MUTED": "#1C1D2D",
    "BG_BANNER": "#25273D",
    "BG_TRACK": "#32344C",
    "BG_INPUT": "#181927",
    "BORDER": "#2E3148",
    "ACCENT": "#735CE8",
    "ACCENT_HOVER": "#8672F2",
    "ACCENT_PRESSED": "#5D48CF",
    "GREEN": "#43D17A",
    "GREEN_BG": "#1D3530",
    "AMBER": "#F5A623",
    "AMBER_BG": "#362E1F",
    "RED": "#EF4444",
    "RED_BG": "#3A2029",
    "TEXT": "#F4F5FA",
    "TEXT_SUB": "#989CBA",
    "TEXT_MUTED": "#6C7091",
}

FONT_FAMILY = "Segoe UI"
FONT_MONO = "Consolas"


def _hex_to_rgb(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hex_to_colorref(hex_color):
    r, g, b = _hex_to_rgb(hex_color)
    return (b << 16) | (g << 8) | r


def apply_dark_titlebar(window):
    """Applies Windows 11 dark titlebar matching BG_ROOT."""
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        if not hwnd:
            hwnd = window.winfo_id()
        dwmapi = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
        cap_color = ctypes.c_int(_hex_to_colorref(P["BG_ROOT"]))
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap_color), ctypes.sizeof(cap_color))
        txt_color = ctypes.c_int(_hex_to_colorref(P["TEXT"]))
        dwmapi.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(txt_color), ctypes.sizeof(txt_color))
    except Exception:
        pass


def configure_ttk_styles(root):
    style = ttk.Style(root)
    style.theme_use("clam")

    style.configure("TFrame", background=P["BG_ROOT"])
    style.configure(
        "Dark.Treeview",
        background=P["BG_CARD"],
        foreground=P["TEXT"],
        fieldbackground=P["BG_CARD"],
        rowheight=34,
        font=(FONT_FAMILY, 9),
        borderwidth=0,
        relief="flat",
    )
    style.configure(
        "Dark.Treeview.Heading",
        background=P["BG_CARD"],
        foreground=P["TEXT_MUTED"],
        font=(FONT_FAMILY, 8, "bold"),
        borderwidth=0,
        relief="flat",
        padding=(8, 8),
    )
    style.map(
        "Dark.Treeview",
        background=[("selected", P["BG_CARD_ACTIVE"])],
        foreground=[("selected", P["TEXT"])],
    )
    style.map(
        "Dark.Treeview.Heading",
        background=[("active", P["BG_CARD_ACTIVE"])],
        foreground=[("active", P["TEXT"])],
    )
    style.layout("Dark.Treeview", [("Dark.Treeview.treearea", {"sticky": "nswe"})])

    style.configure(
        "Dark.TCombobox",
        fieldbackground=P["BG_INPUT"],
        background=P["BG_CARD_ACTIVE"],
        foreground=P["TEXT"],
        arrowcolor=P["TEXT_SUB"],
        bordercolor=P["BORDER"],
        lightcolor=P["BG_INPUT"],
        darkcolor=P["BG_INPUT"],
        padding=5,
    )
    style.map(
        "Dark.TCombobox",
        fieldbackground=[("readonly", P["BG_INPUT"])],
        foreground=[("readonly", P["TEXT"])],
        selectbackground=[("readonly", P["BG_INPUT"])],
        selectforeground=[("readonly", P["TEXT"])],
    )
    root.option_add("*TCombobox*Listbox.background", P["BG_CARD_ACTIVE"])
    root.option_add("*TCombobox*Listbox.foreground", P["TEXT"])
    root.option_add("*TCombobox*Listbox.selectBackground", P["ACCENT"])
    root.option_add("*TCombobox*Listbox.selectForeground", P["TEXT"])

    style.configure(
        "Slim.Vertical.TScrollbar",
        troughcolor=P["BG_DRAWER"],
        background=P["BG_TRACK"],
        bordercolor=P["BG_DRAWER"],
        arrowcolor=P["BG_DRAWER"],
        lightcolor=P["BG_TRACK"],
        darkcolor=P["BG_TRACK"],
        gripcount=0,
        width=6,
    )
    style.map("Slim.Vertical.TScrollbar", background=[("active", P["ACCENT"])])

    style.configure(
        "RootSlim.Vertical.TScrollbar",
        troughcolor=P["BG_ROOT"],
        background=P["BG_TRACK"],
        bordercolor=P["BG_ROOT"],
        arrowcolor=P["BG_ROOT"],
        lightcolor=P["BG_TRACK"],
        darkcolor=P["BG_TRACK"],
        gripcount=0,
        width=6,
    )
    style.map("RootSlim.Vertical.TScrollbar", background=[("active", P["ACCENT"])])

    style.configure(
        "CardSlim.Vertical.TScrollbar",
        troughcolor=P["BG_CARD"],
        background=P["BG_TRACK"],
        bordercolor=P["BG_CARD"],
        arrowcolor=P["BG_CARD"],
        lightcolor=P["BG_TRACK"],
        darkcolor=P["BG_TRACK"],
        gripcount=0,
        width=6,
    )
    style.map("CardSlim.Vertical.TScrollbar", background=[("active", P["ACCENT"])])


def render_rounded_rect(w, h, radius, fill, bg, outline=None, outline_w=1):
    w = max(4, int(w))
    h = max(4, int(h))
    s = 2
    img = Image.new("RGB", (w * s, h * s), _hex_to_rgb(bg))
    draw = ImageDraw.Draw(img)
    r = min(radius * s, (w * s) // 2, (h * s) // 2)
    box = [0, 0, w * s - 1, h * s - 1]
    if outline:
        draw.rounded_rectangle(
            box, radius=r, fill=_hex_to_rgb(fill), outline=_hex_to_rgb(outline), width=outline_w * s
        )
    else:
        draw.rounded_rectangle(box, radius=r, fill=_hex_to_rgb(fill))
    img = img.resize((w, h), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(img)


def render_banner_bg(w, h, radius=14, outer_bg=None, buttons=None):
    """Renders the reference's bottom banner card with curved violet arc, rings, and alpha-blended pill buttons."""
    w = max(40, int(w))
    h = max(30, int(h))
    s = 2
    W, H = w * s, h * s
    outer = _hex_to_rgb(outer_bg or P["BG_ROOT"])

    card = Image.new("RGBA", (W, H), _hex_to_rgb(P["BG_BANNER"]) + (255,))
    draw = ImageDraw.Draw(card)

    # Sweeping curved violet shape on left (matches reference banner)
    arc_w = int(W * 0.36)
    draw.ellipse([-int(arc_w * 0.32), -int(H * 0.95), arc_w, int(H * 1.35)], fill=_hex_to_rgb(P["ACCENT"]) + (255,))

    # Subtle concentric dark-indigo arcs on right half
    ring_cx = int(W * 0.72)
    ring_cy = int(H * 1.15)
    for rad, col in ((int(H * 1.55), "#2B2D47"), (int(H * 1.10), "#25273D"), (int(H * 0.75), "#2A2D46")):
        draw.ellipse([ring_cx - rad, ring_cy - rad, ring_cx + rad, ring_cy + rad], fill=_hex_to_rgb(col) + (255,))

    # Draw alpha-composited rounded buttons directly on the banner surface (zero corner seams!)
    for btn in (buttons or []):
        x0, y0, x1, y1, r_btn, fill_hex = btn
        draw.rounded_rectangle(
            [int(x0 * s), int(y0 * s), int(x1 * s), int(y1 * s)],
            radius=int(r_btn * s),
            fill=_hex_to_rgb(fill_hex) + (255,),
        )

    # Rounded mask
    mask = Image.new("L", (W, H), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([0, 0, W - 1, H - 1], radius=radius * s, fill=255)

    out = Image.new("RGB", (W, H), outer)
    out.paste(card.convert("RGB"), (0, 0), mask)
    out = out.resize((w, h), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(out)


def render_rail_icon(kind, fg_hex, bg_hex, size=24, badge=False):
    """Draws crisp geometric monochrome vector icons at 4x supersampling (zero emoji slop)."""
    s = 4
    S = size * s
    img = Image.new("RGB", (S, S), _hex_to_rgb(bg_hex))
    d = ImageDraw.Draw(img)
    fg = _hex_to_rgb(fg_hex)
    w = max(2, int(2.2 * s))
    pad = int(4 * s)

    if kind == "menu":
        d.line([pad, int(S * 0.37), S - pad, int(S * 0.37)], fill=fg, width=int(2.4 * s))
        d.line([pad, int(S * 0.63), S - pad, int(S * 0.63)], fill=fg, width=int(2.4 * s))
    elif kind == "home":
        # Minimalist house silhouette matching reference
        roof = [(S // 2, int(S * 0.16)), (int(S * 0.85), int(S * 0.48)), (int(S * 0.15), int(S * 0.48))]
        d.polygon(roof, fill=fg)
        d.rectangle([int(S * 0.24), int(S * 0.46), int(S * 0.76), int(S * 0.84)], fill=fg)
        d.rectangle([int(S * 0.43), int(S * 0.60), int(S * 0.57), int(S * 0.84)], fill=_hex_to_rgb(bg_hex))
    elif kind == "routes":
        # Node/route pulse icon (two connected endpoints + center pulse)
        r = int(2.6 * s)
        c1 = (int(S * 0.26), int(S * 0.72))
        c2 = (int(S * 0.50), int(S * 0.30))
        c3 = (int(S * 0.74), int(S * 0.66))
        d.line([c1, c2, c3], fill=fg, width=w)
        for cx, cy in (c1, c2, c3):
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fg)
    elif kind == "games":
        # Clean 2x2 grid icon matching reference's active white grid icon
        gap = int(2.2 * s)
        x0, y0 = int(S * 0.20), int(S * 0.20)
        x1, y1 = int(S * 0.80), int(S * 0.80)
        mx, my = S // 2, S // 2
        d.rounded_rectangle([x0, y0, mx - gap // 2, my - gap // 2], radius=2 * s, fill=fg)
        d.rounded_rectangle([mx + gap // 2, y0, x1, my - gap // 2], radius=2 * s, fill=fg)
        d.rounded_rectangle([x0, my + gap // 2, mx - gap // 2, y1], radius=2 * s, fill=fg)
        d.rounded_rectangle([mx + gap // 2, my + gap // 2, x1, y1], radius=2 * s, fill=fg)
    elif kind == "tweaks":
        # Equalizer / vertical bars matching reference bar-chart icon
        bw = int(3.0 * s)
        base = int(S * 0.82)
        bars = [(0.26, 0.44), (0.50, 0.20), (0.74, 0.54)]
        for rx, ry in bars:
            cx = int(S * rx)
            d.rounded_rectangle([cx - bw // 2, int(S * ry), cx + bw // 2, base], radius=s, fill=fg)
    elif kind == "network":
        # Signal / radar arcs + dot
        cx, cy = S // 2, int(S * 0.72)
        d.ellipse([cx - 2 * s, cy - 2 * s, cx + 2 * s, cy + 2 * s], fill=fg)
        for rad in (int(5.5 * s), int(9.5 * s)):
            d.arc([cx - rad, cy - rad, cx + rad, cy + rad], start=215, end=325, fill=fg, width=w)
    elif kind == "tools":
        # Clean minimalist gear / hexagon + hole
        cx, cy = S // 2, S // 2
        ro = int(7.5 * s)
        ri = int(3.2 * s)
        d.ellipse([cx - ro, cy - ro, cx + ro, cy + ro], fill=fg)
        tooth = int(2.0 * s)
        for dx, dy in ((0, -ro - s), (0, ro + s), (-ro - s, 0), (ro + s, 0),
                       (-int(ro * 0.78), -int(ro * 0.78)), (int(ro * 0.78), -int(ro * 0.78)),
                       (-int(ro * 0.78), int(ro * 0.78)), (int(ro * 0.78), int(ro * 0.78))):
            d.ellipse([cx + dx - tooth, cy + dy - tooth, cx + dx + tooth, cy + dy + tooth], fill=fg)
        d.ellipse([cx - ri, cy - ri, cx + ri, cy + ri], fill=_hex_to_rgb(bg_hex))
    elif kind == "avatar":
        # Bottom circular icon matching reference
        d.ellipse([2 * s, 2 * s, S - 2 * s, S - 2 * s], fill=_hex_to_rgb(P["BG_RAIL_AVATAR"]))
        cx = S // 2
        hr = int(3.2 * s)
        d.ellipse([cx - hr, int(S * 0.28), cx + hr, int(S * 0.28) + 2 * hr], fill=_hex_to_rgb(P["BG_RAIL_MUTED"]))
        d.pieslice([int(S * 0.24), int(S * 0.56), int(S * 0.76), int(S * 1.02)], start=180, end=360, fill=_hex_to_rgb(P["BG_RAIL_MUTED"]))

    if badge:
        br = int(3.4 * s)
        bx, by = int(S * 0.76), int(S * 0.22)
        d.ellipse([bx - br, by - br, bx + br, by + br], fill=_hex_to_rgb(P["RED"]))

    img = img.resize((size, size), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(img)


def render_app_icon(size=256):
    """Renders the PulseGPN indigo-violet squircle icon with live pulse mark at 1024px supersampling."""
    S = 1024
    bg = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # Diagonal indigo-violet gradient (#8A73FF -> #6B54E0 -> #26205C)
    grad_small = Image.new("RGB", (64, 64))
    px = grad_small.load()
    c0 = (138, 115, 255)
    c1 = (107, 84, 224)
    c2 = (38, 32, 92)
    for y in range(64):
        for x in range(64):
            t = max(0.0, min(1.0, (x * 0.55 + y * 0.85) / (63.0 * 1.40)))
            if t < 0.55:
                u = t / 0.55
                r = int(c0[0] + (c1[0] - c0[0]) * u)
                g = int(c0[1] + (c1[1] - c0[1]) * u)
                b = int(c0[2] + (c1[2] - c0[2]) * u)
            else:
                u = (t - 0.55) / 0.45
                r = int(c1[0] + (c2[0] - c1[0]) * u)
                g = int(c1[1] + (c2[1] - c1[1]) * u)
                b = int(c1[2] + (c2[2] - c1[2]) * u)
            px[x, y] = (r, g, b)
    grad = grad_small.resize((S, S), Image.Resampling.BICUBIC).convert("RGBA")

    # Subtle architectural arcs echoing the dashboard banner
    deco = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    dd = ImageDraw.Draw(deco)
    dd.ellipse([-220, -240, 620, 560], fill=(175, 160, 255, 52))
    dd.ellipse([360, 420, 1240, 1280], fill=(24, 22, 54, 96))
    dd.ellipse([510, 570, 1140, 1180], fill=(34, 31, 72, 76))
    grad = Image.alpha_composite(grad, deco)

    pad = 44
    rad = 228
    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([pad, pad, S - pad, S - pad], radius=rad, fill=255)
    bg.paste(grad, (0, 0), mask)

    # Crisp subtle specular rim
    rim = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rim)
    rd.rounded_rectangle(
        [pad + 4, pad + 4, S - pad - 4, S - pad - 4],
        radius=rad - 4,
        outline=(255, 255, 255, 50),
        width=8,
    )
    bg = Image.alpha_composite(bg, rim)

    # Symmetrically aligned latency pulse path + anchor & live target nodes
    pts = [
        (214, 512),
        (338, 512),
        (438, 278),
        (564, 746),
        (658, 512),
        (782, 512),
    ]
    stroke_w = 78

    def draw_rounded_polyline(draw, points, width, fill):
        r = width / 2.0
        for i in range(len(points) - 1):
            x0, y0 = points[i]
            x1, y1 = points[i + 1]
            dx, dy = x1 - x0, y1 - y0
            ln = math.hypot(dx, dy)
            if ln < 1e-3:
                continue
            nx, ny = -dy / ln * r, dx / ln * r
            draw.polygon(
                [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)],
                fill=fill,
            )
        for x, y in points:
            draw.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    # Soft elevation shadow clipped inside squircle
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    draw_rounded_polyline(sd, [(x, y + 26) for x, y in pts], stroke_w + 10, (18, 14, 46, 132))
    sd.ellipse([782 - 82, 512 + 26 - 82, 782 + 82, 512 + 26 + 82], fill=(18, 14, 46, 132))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=24))
    shadow_clipped = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    shadow_clipped.paste(shadow, (0, 0), mask)
    bg = Image.alpha_composite(bg, shadow_clipped)

    # Soft emerald glow behind right live node
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([782 - 125, 512 - 125, 782 + 125, 512 + 125], fill=(67, 209, 122, 115))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=34))
    glow_clipped = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    glow_clipped.paste(glow, (0, 0), mask)
    bg = Image.alpha_composite(bg, glow_clipped)

    # Crisp white pulse mark + endpoints
    fg = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fg)
    draw_rounded_polyline(fd, pts, stroke_w, (246, 247, 255, 255))

    lx, ly = pts[0]
    fd.ellipse([lx - 58, ly - 58, lx + 58, ly + 58], fill=(246, 247, 255, 255))
    fd.ellipse([lx - 26, ly - 26, lx + 26, ly + 26], fill=(115, 92, 232, 255))

    rx, ry = pts[-1]
    fd.ellipse([rx - 78, ry - 78, rx + 78, ry + 78], fill=(246, 247, 255, 255))
    fd.ellipse([rx - 52, ry - 52, rx + 52, ry + 52], fill=(67, 209, 122, 255))

    bg = Image.alpha_composite(bg, fg)
    return bg.resize((size, size), Image.Resampling.LANCZOS)


def generate_tray_icon():
    """High-DPI indigo-violet icon for Windows System Tray."""
    try:
        return render_app_icon(64)
    except Exception:
        return None


class RoundedCard(tk.Canvas):
    """Anti-aliased flat rounded container whose inner `body` Frame hosts child widgets."""

    def __init__(self, parent, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, outline=None, outline_w=1, pad_x=18, pad_y=14, **kwargs):
        super().__init__(parent, bg=outer_bg, highlightthickness=0, bd=0, **kwargs)
        self._fill = fill
        self._outer_bg = outer_bg
        self._radius = radius
        self._outline = outline
        self._outline_w = outline_w
        self._pad_x = pad_x
        self._pad_y = pad_y
        self._img = None
        self._last_size = (0, 0)
        self._bg_item = None

        self.body = tk.Frame(self, bg=fill, bd=0, highlightthickness=0)
        self._win_id = self.create_window(pad_x, pad_y, window=self.body, anchor="nw")
        self.bind("<Configure>", self._on_resize)

    def set_style(self, fill=None, outline=None):
        changed = False
        if fill is not None and fill != self._fill:
            self._fill = fill
            self.body.configure(bg=fill)
            changed = True
        if outline != self._outline:
            self._outline = outline
            changed = True
        if changed:
            self._last_size = (0, 0)
            self._redraw(self.winfo_width(), self.winfo_height())

    def _on_resize(self, event):
        w, h = event.width, event.height
        if w < 10 or h < 10:
            return
        self.itemconfigure(self._win_id, width=max(1, w - 2 * self._pad_x), height=max(1, h - 2 * self._pad_y))
        if (w, h) != self._last_size:
            self._redraw(w, h)

    def _redraw(self, w, h):
        if w < 10 or h < 10:
            return
        self._last_size = (w, h)
        self._img = render_rounded_rect(w, h, self._radius, self._fill, self._outer_bg, self._outline, self._outline_w)
        if self._bg_item is None:
            self._bg_item = self.create_image(0, 0, image=self._img, anchor="nw")
            self.tag_lower(self._bg_item)
        else:
            self.itemconfigure(self._bg_item, image=self._img)


class RoundedButton(tk.Canvas):
    """Crisp flat rounded button with hover and disabled states."""

    def __init__(
        self,
        parent,
        text,
        command=None,
        width=120,
        height=36,
        radius=9,
        fill=P["ACCENT"],
        hover_fill=P["ACCENT_HOVER"],
        fg=P["TEXT"],
        outer_bg=P["BG_CARD"],
        font=(FONT_FAMILY, 9, "bold"),
    ):
        super().__init__(parent, width=width, height=height, bg=outer_bg, highlightthickness=0, bd=0, cursor="hand2")
        self._text = text
        self._command = command
        self._cw = width
        self._ch = height
        self._r = radius
        self._fill = fill
        self._hover_fill = hover_fill
        self._fg = fg
        self._outer_bg = outer_bg
        self._font = font
        self._hovered = False
        self._enabled = True
        self._img = None
        self._img_id = None
        self._txt_id = None
        self._draw()

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonRelease-1>", self._on_click)
        self.bind("<Configure>", self._on_conf)

    def _on_conf(self, event):
        if event.width > 8 and event.height > 8 and (event.width != self._cw or event.height != self._ch):
            self._cw, self._ch = event.width, event.height
            self._draw()

    def _draw(self):
        col = self._hover_fill if (self._hovered and self._enabled) else (self._fill if self._enabled else P["BG_TRACK"])
        fg = self._fg if self._enabled else P["TEXT_MUTED"]
        self._img = render_rounded_rect(self._cw, self._ch, self._r, col, self._outer_bg)
        if self._img_id is None:
            self._img_id = self.create_image(0, 0, image=self._img, anchor="nw")
            self._txt_id = self.create_text(self._cw // 2, self._ch // 2, text=self._text, fill=fg, font=self._font)
        else:
            self.itemconfigure(self._img_id, image=self._img)
            self.coords(self._txt_id, self._cw // 2, self._ch // 2)
            self.itemconfigure(self._txt_id, text=self._text, fill=fg)

    def set_text(self, text):
        self._text = text
        self._draw()

    def set_colors(self, fill, hover_fill=None, fg=None):
        self._fill = fill
        if hover_fill:
            self._hover_fill = hover_fill
        if fg:
            self._fg = fg
        self._draw()

    def set_enabled(self, enabled):
        self._enabled = bool(enabled)
        self.configure(cursor="hand2" if self._enabled else "arrow")
        self._draw()

    def _on_enter(self, _):
        self._hovered = True
        self._draw()

    def _on_leave(self, _):
        self._hovered = False
        self._draw()

    def _on_click(self, _):
        if self._enabled and self._command:
            self._command()


class ThickPillBar(tk.Canvas):
    """Reference hero analytics progress bar (rounded track + thick solid violet fill + bold inner label)."""

    def __init__(self, parent, height=48, radius=10, outer_bg=P["BG_CARD"], **kwargs):
        super().__init__(parent, height=height, bg=outer_bg, highlightthickness=0, bd=0, **kwargs)
        self._h = height
        self._r = radius
        self._outer_bg = outer_bg
        self._pct = 0.0
        self._label = "--"
        self._right_label = ""
        self._fill_color = P["ACCENT"]
        self._img = None
        self.bind("<Configure>", lambda e: self._redraw())

    def set_value(self, pct, label=None, right_label=None, fill_color=None):
        self._pct = max(0.0, min(100.0, float(pct)))
        if label is not None:
            self._label = label
        if right_label is not None:
            self._right_label = right_label
        if fill_color is not None:
            self._fill_color = fill_color
        self._redraw()

    def _redraw(self):
        w = self.winfo_width()
        h = self.winfo_height() or self._h
        if w < 30 or h < 16:
            return
        s = 2
        W, H = w * s, h * s
        img = Image.new("RGB", (W, H), _hex_to_rgb(self._outer_bg))
        d = ImageDraw.Draw(img)
        r = self._r * s
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=r, fill=_hex_to_rgb(P["BG_TRACK"]))
        if self._pct > 0:
            min_fill_w = max(int(88 * s), int(W * (self._pct / 100.0)))
            fw = min(W - 1, min_fill_w)
            d.rounded_rectangle([0, 0, fw, H - 1], radius=r, fill=_hex_to_rgb(self._fill_color))
        img = img.resize((w, h), Image.Resampling.LANCZOS)
        self._img = ImageTk.PhotoImage(img)
        self.delete("all")
        self.create_image(0, 0, image=self._img, anchor="nw")
        self.create_text(18, h // 2, text=self._label, fill=P["TEXT"], font=(FONT_FAMILY, 13, "bold"), anchor="w")
        if self._right_label:
            self.create_text(w - 16, h // 2, text=self._right_label, fill=P["TEXT_SUB"], font=(FONT_FAMILY, 9), anchor="e")


class MiniPillBar(tk.Canvas):
    """Compact horizontal pill progress bar matching the middle-left table in the reference."""

    def __init__(self, parent, width=96, height=10, outer_bg=P["BG_CARD"], **kwargs):
        super().__init__(parent, width=width, height=height, bg=outer_bg, highlightthickness=0, bd=0, **kwargs)
        self._cw = width
        self._ch = height
        self._outer_bg = outer_bg
        self._pct = 0.0
        self._fill = P["ACCENT"]
        self._img = None

    def set_value(self, pct, fill=None):
        self._pct = max(0.0, min(100.0, float(pct)))
        if fill:
            self._fill = fill
        self._redraw()

    def _redraw(self):
        w, h = self._cw, self._ch
        s = 2
        W, H = w * s, h * s
        img = Image.new("RGB", (W, H), _hex_to_rgb(self._outer_bg))
        d = ImageDraw.Draw(img)
        r = H // 2
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=r, fill=_hex_to_rgb(P["BG_TRACK"]))
        if self._pct > 0:
            fw = max(H, int(W * (self._pct / 100.0)))
            d.rounded_rectangle([0, 0, min(W - 1, fw), H - 1], radius=r, fill=_hex_to_rgb(self._fill))
        img = img.resize((w, h), Image.Resampling.LANCZOS)
        self._img = ImageTk.PhotoImage(img)
        self.delete("all")
        self.create_image(0, 0, image=self._img, anchor="nw")


class FlatSwitch(tk.Canvas):
    """Clean pill toggle switch."""

    def __init__(self, parent, variable, command=None, outer_bg=P["BG_CARD"], width=38, height=20):
        super().__init__(parent, width=width, height=height, bg=outer_bg, highlightthickness=0, bd=0, cursor="hand2")
        self._var = variable
        self._cmd = command
        self._cw = width
        self._ch = height
        self._outer_bg = outer_bg
        self._img = None
        self.bind("<ButtonRelease-1>", self._toggle)
        self._var.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _toggle(self, _):
        self._var.set(not bool(self._var.get()))
        if self._cmd:
            self._cmd()

    def _draw(self):
        on = bool(self._var.get())
        s = 2
        W, H = self._cw * s, self._ch * s
        img = Image.new("RGB", (W, H), _hex_to_rgb(self._outer_bg))
        d = ImageDraw.Draw(img)
        track = P["ACCENT"] if on else P["BG_TRACK"]
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=H // 2, fill=_hex_to_rgb(track))
        pad = 3 * s
        knob_d = H - 2 * pad
        kx = (W - pad - knob_d) if on else pad
        d.ellipse([kx, pad, kx + knob_d, pad + knob_d], fill=_hex_to_rgb(P["TEXT"]))
        img = img.resize((self._cw, self._ch), Image.Resampling.LANCZOS)
        self._img = ImageTk.PhotoImage(img)
        self.delete("all")
        self.create_image(0, 0, image=self._img, anchor="nw")


class ScrollableFrame(tk.Frame):
    """Mousewheel-enabled vertical scrollable container."""

    def __init__(self, parent, bg=P["BG_DRAWER"], **kwargs):
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0, **kwargs)
        self.canvas = tk.Canvas(self, bg=bg, bd=0, highlightthickness=0)
        sb_style = "RootSlim.Vertical.TScrollbar" if bg == P["BG_ROOT"] else ("CardSlim.Vertical.TScrollbar" if bg == P["BG_CARD"] else "Slim.Vertical.TScrollbar")
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, style=sb_style)
        self.inner = tk.Frame(self.canvas, bg=bg, bd=0, highlightthickness=0)

        self._win_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Enter>", self._bind_wheel)
        self.canvas.bind("<Leave>", self._unbind_wheel)

    def _on_inner_configure(self, _):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._win_id, width=event.width)

    def _bind_wheel(self, _):
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_wheel(self, _):
        self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event):
        if self.canvas.bbox("all"):
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
