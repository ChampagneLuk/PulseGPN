# -*- coding: utf-8 -*-
"""PulseGPN main desktop interface — flat dark-indigo dashboard matching the reference layout."""

from collections import deque
import os
import queue
import re
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import ImageTk

from . import APP_NAME, APP_VERSION
from .config import (
    DNS_SERVERS,
    GLOBAL_DATACENTERS,
    SYSTEM_TWEAKS,
    get_datacenters_for_game,
    resolve_asset_path,
)
from .games import GameCatalogManager
from .network import NetworkEngine, compute_route_quality
from .tweaks import SystemTweaksManager
from .ui_theme import (
    FONT_FAMILY,
    FONT_MONO,
    FlatSwitch,
    MiniPillBar,
    P,
    RoundedButton,
    RoundedCard,
    ScrollableFrame,
    ThickPillBar,
    apply_dark_titlebar,
    configure_ttk_styles,
    generate_tray_icon,
    render_app_icon,
    render_banner_bg,
    render_rail_icon,
)

try:
    import pystray
    PYSTRAY_AVAILABLE = True
except Exception:
    PYSTRAY_AVAILABLE = False


CONTINENT_CYCLE = [
    ("ALL", "Global (35)"),
    ("NA", "North America"),
    ("SA", "South America"),
    ("EU", "Europe"),
    ("AS", "Asia & ME"),
    ("OC", "Oceania"),
    ("AF", "Africa"),
]


class PulseGpnApp:
    def __init__(self, root):
        self.root = root
        self.root.title(f"{APP_NAME} {APP_VERSION}")
        self.root.geometry("1240x780")
        self.root.minsize(1040, 680)
        self.root.configure(bg=P["BG_ROOT"])

        # Thread-safe UI dispatch & lifecycle flags
        self._ui_queue = queue.Queue()
        self._telemetry_queue = queue.Queue(maxsize=32)
        self._stop_event = threading.Event()
        self._reprobe_cancel = threading.Event()
        self._closing = False
        self._in_tray = False
        self._poll_after_id = None
        self._telemetry_after_id = None
        self._match_after_id = None

        # Core engines
        self.net = NetworkEngine(self.append_log)
        self.catalog = GameCatalogManager(self.append_log)
        self.tweaks = SystemTweaksManager(self.net, self.append_log)

        # Runtime state
        self.log_buffer = deque(maxlen=400)
        self.ping_history = deque(maxlen=40)
        self.loss_history = deque(maxlen=10)
        self._last_loss = 0
        self.routes_active = False
        self.live_graph_active = True
        self.drawer_visible = True
        self.active_page = "overview"

        self.all_games = []
        self.installed_games = []
        self.selected_game_obj = None
        self.catalog_mode = "installed"
        self.filtered_library = []

        self.current_continent = "ALL"
        self.matrix_continent_idx = 0
        self.active_game_dcs = [dict(dc) for dc in GLOBAL_DATACENTERS]
        self.ranked_routes = []
        self.selected_dc_ids = {2129}
        self.primary_dc = dict(GLOBAL_DATACENTERS[0])
        self.backup_dcs = []
        self.sort_col = "min"
        self.sort_rev = False
        self._reprobing = False
        self._reprobe_gen = 0
        self._reprobe_progress_text = ""

        # Tk Variables
        self.region_lock_var = tk.BooleanVar(value=True)
        self.multi_node_var = tk.BooleanVar(value=False)
        self.hotswap_var = tk.BooleanVar(value=True)
        self.drawer_search_var = tk.StringVar()
        self.lib_search_var = tk.StringVar()
        self.tweak_vars = {}

        # Image references kept alive to prevent GC
        self._rail_icons = {}
        self._app_icon_photos = []
        self._banner_img = None
        self._node_hitboxes = []
        self._drawer_cards = []
        self._top_table_rows = []
        self._node_hover_dc = None

        # Restore saved timer preference if user explicitly configured one earlier
        saved_tr = self.catalog.load_preference("custom_timer_resolution_ms", "0.0")
        try:
            if saved_tr and float(saved_tr) > 0:
                self.tweaks.set_timer_resolution(float(saved_tr))
        except Exception:
            pass

        configure_ttk_styles(self.root)
        self._apply_window_icon()
        self._build_shell()
        apply_dark_titlebar(self.root)

        self.tray_icon = None
        self._init_tray()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close_request)

        # Start single UI dispatcher + background prober + initial data load
        self._poll_after_id = self.root.after(40, self._poll_ui_queue)
        threading.Thread(target=self._initial_bootstrap_worker, daemon=True, name="Bootstrap").start()
        threading.Thread(target=self._live_prober_worker, daemon=True, name="LiveProber").start()
        self._schedule_telemetry_tick(900)
        self._match_after_id = self.root.after(4000, self._match_watcher_tick)

    # ------------------------------------------------------------------
    # THREAD-SAFE LOGGING & UI QUEUE
    # ------------------------------------------------------------------
    def dispatch_ui(self, fn, *args, **kwargs):
        if self._closing:
            return
        try:
            self._ui_queue.put_nowait(("call", fn, args, kwargs))
        except Exception:
            pass

    def append_log(self, message):
        ts = time.strftime("%H:%M:%S")
        line = f"[{ts}] {message}"
        try:
            self._ui_queue.put_nowait(("log", line))
        except Exception:
            pass

    def _poll_ui_queue(self):
        if self._closing:
            return
        try:
            for _ in range(60):
                item = self._ui_queue.get_nowait()
                if item[0] == "log":
                    line = item[1]
                    self.log_buffer.append(line)
                    if hasattr(self, "log_text"):
                        self.log_text.configure(state="normal")
                        self.log_text.insert("end", line + "\n")
                        # Keep text widget bounded to 400 lines
                        line_cnt = int(self.log_text.index("end-1c").split(".")[0])
                        if line_cnt > 420:
                            self.log_text.delete("1.0", f"{line_cnt - 400}.0")
                        self.log_text.see("end")
                        self.log_text.configure(state="disabled")
                elif item[0] == "call":
                    _, fn, args, kwargs = item
                    try:
                        fn(*args, **kwargs)
                    except Exception:
                        pass
        except queue.Empty:
            pass
        if not self._closing:
            self._poll_after_id = self.root.after(50, self._poll_ui_queue)

    # ------------------------------------------------------------------
    # MAIN SHELL: VIOLET RAIL + CONTEXT DRAWER + WORKSPACE
    # ------------------------------------------------------------------
    def _build_shell(self):
        # 1. Leftmost solid violet icon rail
        self.rail = tk.Frame(self.root, bg=P["BG_RAIL"], width=62)
        self.rail.pack(side="left", fill="y")
        self.rail.pack_propagate(False)

        # Top menu button (collapses/expands drawer)
        self._rail_icons["menu"] = render_rail_icon("menu", P["TEXT"], P["BG_RAIL"], size=22)
        menu_btn = tk.Label(self.rail, image=self._rail_icons["menu"], bg=P["BG_RAIL"], cursor="hand2")
        menu_btn.pack(pady=(22, 34))
        menu_btn.bind("<ButtonRelease-1>", lambda e: self._toggle_drawer())

        # Centered navigation icons matching reference
        self.rail_nav_widgets = {}
        nav_spec = [
            ("overview", "home", "Overview"),
            ("routes", "routes", "Routes"),
            ("games", "games", "Games"),
            ("tweaks", "tweaks", "Tweaks"),
            ("network", "network", "Network"),
            ("tools", "tools", "Tools & Logs"),
        ]
        nav_wrap = tk.Frame(self.rail, bg=P["BG_RAIL"])
        nav_wrap.pack(fill="x", pady=6)

        for key, icon_name, tip in nav_spec:
            self._rail_icons[(key, True, False)] = render_rail_icon(icon_name, P["TEXT"], P["BG_RAIL"], size=22, badge=False)
            self._rail_icons[(key, False, False)] = render_rail_icon(icon_name, P["BG_RAIL_MUTED"], P["BG_RAIL"], size=22, badge=False)
            self._rail_icons[(key, True, True)] = render_rail_icon(icon_name, P["TEXT"], P["BG_RAIL"], size=22, badge=True)
            self._rail_icons[(key, False, True)] = render_rail_icon(icon_name, P["BG_RAIL_MUTED"], P["BG_RAIL"], size=22, badge=True)

            btn = tk.Label(nav_wrap, bg=P["BG_RAIL"], cursor="hand2", height=44)
            btn.pack(fill="x", pady=4)
            btn.bind("<ButtonRelease-1>", lambda e, k=key: self.switch_page(k))
            self._attach_tooltip(btn, tip)
            self.rail_nav_widgets[key] = btn

        # Bottom circular avatar / tray button
        self._rail_icons["avatar"] = render_rail_icon("avatar", P["TEXT"], P["BG_RAIL"], size=34)
        avatar_btn = tk.Label(self.rail, image=self._rail_icons["avatar"], bg=P["BG_RAIL"], cursor="hand2")
        avatar_btn.pack(side="bottom", pady=20)
        avatar_btn.bind("<ButtonRelease-1>", lambda e: self.minimize_to_tray() if self.tray_icon else self.switch_page("network"))
        self._attach_tooltip(avatar_btn, "Minimize to Tray" if PYSTRAY_AVAILABLE else "Active Network")

        # 2. Secondary left drawer (matches "Tasks" panel in reference)
        self.drawer = tk.Frame(self.root, bg=P["BG_DRAWER"], width=282)
        self.drawer.pack(side="left", fill="y")
        self.drawer.pack_propagate(False)
        self._build_drawer()

        # 3. Main right workspace
        self.workspace = tk.Frame(self.root, bg=P["BG_ROOT"])
        self.workspace.pack(side="left", fill="both", expand=True)

        self.pages = {}
        for key, _, _ in nav_spec:
            self.pages[key] = tk.Frame(self.workspace, bg=P["BG_ROOT"])

        self._build_page_overview(self.pages["overview"])
        self._build_page_routes(self.pages["routes"])
        self._build_page_games(self.pages["games"])
        self._build_page_tweaks(self.pages["tweaks"])
        self._build_page_network(self.pages["network"])
        self._build_page_tools(self.pages["tools"])

        self.switch_page("overview")

    def _toggle_drawer(self):
        if self.drawer_visible:
            self.drawer.pack_forget()
            self.drawer_visible = False
        else:
            self.drawer.pack(side="left", fill="y", before=self.workspace)
            self.drawer_visible = True

    def _update_rail_icons(self):
        has_badge = bool(self.routes_active)
        for key, lbl in self.rail_nav_widgets.items():
            is_act = (key == self.active_page)
            show_badge = (key == "routes" and has_badge)
            lbl.configure(image=self._rail_icons[(key, is_act, show_badge)])

    def switch_page(self, page_key):
        if page_key not in self.pages:
            return
        self.active_page = page_key
        for k, frame in self.pages.items():
            frame.pack_forget()
        self.pages[page_key].pack(fill="both", expand=True, padx=26, pady=22)
        self._update_rail_icons()
        if page_key == "tweaks":
            self._refresh_tweaks_state()
        elif page_key == "network":
            self._refresh_adapters_view()

    # ------------------------------------------------------------------
    # CONTEXT DRAWER (LEFT GAMES / ROUTES LIST)
    # ------------------------------------------------------------------
    def _build_drawer(self):
        hdr = tk.Frame(self.drawer, bg=P["BG_DRAWER"])
        hdr.pack(fill="x", padx=20, pady=(20, 10))
        tk.Label(hdr, text="Games", bg=P["BG_DRAWER"], fg=P["TEXT"], font=(FONT_FAMILY, 16, "bold")).pack(side="left")

        add_btn = RoundedButton(
            hdr, text="+ Bind .exe", command=self.browse_custom_game,
            width=86, height=28, radius=7,
            fill=P["BG_CARD_ACTIVE"], hover_fill=P["ACCENT"], fg=P["TEXT_SUB"],
            outer_bg=P["BG_DRAWER"], font=(FONT_FAMILY, 8, "bold"),
        )
        add_btn.pack(side="right")

        # Clean compact search input
        search_wrap = RoundedCard(self.drawer, fill=P["BG_INPUT"], outer_bg=P["BG_DRAWER"], radius=9, pad_x=10, pad_y=6, height=34)
        search_wrap.pack(fill="x", padx=18, pady=(0, 12))
        search_wrap.pack_propagate(False)
        ent = tk.Entry(
            search_wrap.body, textvariable=self.drawer_search_var,
            bg=P["BG_INPUT"], fg=P["TEXT"], insertbackground=P["ACCENT"],
            relief="flat", bd=0, font=(FONT_FAMILY, 9),
        )
        ent.pack(fill="both", expand=True)
        self._attach_placeholder(ent, "Filter games...")

        self.drawer_scroll = ScrollableFrame(self.drawer, bg=P["BG_DRAWER"])
        self.drawer_scroll.pack(fill="both", expand=True, padx=(14, 6), pady=(0, 12))
        self.drawer_search_var.trace_add("write", lambda *_: self._render_drawer_cards())

    def _attach_placeholder(self, entry, text):
        entry._ph = text
        entry._has_ph = True
        entry.insert(0, text)
        entry.configure(fg=P["TEXT_MUTED"])

        def on_in(_):
            if getattr(entry, "_has_ph", False):
                entry._has_ph = False
                entry.delete(0, "end")
                entry.configure(fg=P["TEXT"])

        def on_out(_):
            if not entry.get():
                entry._has_ph = True
                entry.insert(0, text)
                entry.configure(fg=P["TEXT_MUTED"])

        entry.bind("<FocusIn>", on_in)
        entry.bind("<FocusOut>", on_out)

    def _render_drawer_cards(self):
        inner = self.drawer_scroll.inner
        for w in inner.winfo_children():
            w.destroy()
        self._drawer_cards.clear()

        q = self.drawer_search_var.get().strip().lower()
        if q == "filter games...":
            q = ""

        games = self.installed_games if self.installed_games else self.all_games[:20]
        if q:
            pool = self.installed_games + [g for g in self.all_games if g["slug"] not in {x["slug"] for x in self.installed_games}]
            games = [g for g in pool if q in g.get("title", "").lower() or q in g.get("exe", "").lower()][:24]

        active_items = []
        standby_items = []
        sel_slug = self.selected_game_obj["slug"] if self.selected_game_obj else ""

        for g in games:
            if g.get("is_running") or g.get("slug") == sel_slug:
                active_items.append(g)
            else:
                standby_items.append(g)

        if active_items:
            tk.Label(inner, text="ACTIVE", bg=P["BG_DRAWER"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(anchor="w", padx=6, pady=(4, 8))
            for g in active_items[:4]:
                self._add_drawer_card(inner, g, is_active_section=True)

        if standby_items:
            tk.Label(inner, text="DETECTED", bg=P["BG_DRAWER"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(anchor="w", padx=6, pady=(14, 8))
            for g in standby_items[:18]:
                self._add_drawer_card(inner, g, is_active_section=False)

    def _add_drawer_card(self, parent, game_obj, is_active_section):
        is_sel = bool(self.selected_game_obj and self.selected_game_obj.get("slug") == game_obj.get("slug"))
        fill = P["BG_CARD_ACTIVE"] if is_active_section else P["BG_CARD_MUTED"]
        outline = P["ACCENT"] if is_sel else None

        card = RoundedCard(parent, fill=fill, outer_bg=P["BG_DRAWER"], radius=12, outline=outline, outline_w=1, pad_x=14, pad_y=11, height=84)
        card.pack(fill="x", padx=4, pady=5)
        card.pack_propagate(False)

        top = tk.Frame(card.body, bg=fill)
        top.pack(fill="x")

        title = game_obj.get("title", "Game")
        if len(title) > 20:
            title = title[:19] + "…"
        t_lbl = tk.Label(top, text=title, bg=fill, fg=P["TEXT"], font=(FONT_FAMILY, 10, "bold"), anchor="w")
        t_lbl.pack(side="left")

        if game_obj.get("is_running"):
            meta_txt, meta_fg = "LIVE", P["GREEN"]
        elif is_sel and self.routes_active:
            meta_txt, meta_fg = self.primary_dc.get("code", "ON"), P["ACCENT"]
        else:
            meta_txt, meta_fg = game_obj.get("install_source", "Ready"), P["TEXT_MUTED"]

        m_lbl = tk.Label(top, text=meta_txt, bg=fill, fg=meta_fg, font=(FONT_FAMILY, 8, "bold"), anchor="e")
        m_lbl.pack(side="right")

        exe = game_obj.get("exe", "")
        ports = game_obj.get("ports", "UDP/TCP")
        sub_txt = f"{exe}\n{ports}"
        s_lbl = tk.Label(card.body, text=sub_txt, bg=fill, fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8), justify="left", anchor="nw")
        s_lbl.pack(fill="both", expand=True, pady=(5, 0))

        def on_click(_):
            self.select_game(game_obj)

        for widget in (card, card.body, top, t_lbl, m_lbl, s_lbl):
            widget.configure(cursor="hand2")
            widget.bind("<ButtonRelease-1>", on_click)

        self._drawer_cards.append(card)

    # ------------------------------------------------------------------
    # PAGE 1: OVERVIEW (FAITHFUL TO REFERENCE LAYOUT)
    # ------------------------------------------------------------------
    def _build_page_overview(self, parent):
        # Section 1: LIVE TELEMETRY
        sec1_hdr = tk.Frame(parent, bg=P["BG_ROOT"])
        sec1_hdr.pack(fill="x", pady=(0, 8))
        tk.Label(sec1_hdr, text="LIVE TELEMETRY", bg=P["BG_ROOT"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(side="left")

        self.ov_live_toggle = RoundedButton(
            sec1_hdr, text="Live: On", command=self.toggle_live_graph,
            width=74, height=24, radius=7,
            fill=P["BG_CARD"], hover_fill=P["BG_CARD_ACTIVE"], fg=P["GREEN"],
            outer_bg=P["BG_ROOT"], font=(FONT_FAMILY, 8, "bold"),
        )
        self.ov_live_toggle.pack(side="right")

        # Top Wide Analytics Card
        self.analytics_card = RoundedCard(parent, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, pad_x=22, pad_y=18, height=168)
        self.analytics_card.pack(fill="x", pady=(0, 18))
        self.analytics_card.pack_propagate(False)

        a_top = tk.Frame(self.analytics_card.body, bg=P["BG_CARD"])
        a_top.pack(fill="x")

        a_left = tk.Frame(a_top, bg=P["BG_CARD"])
        a_left.pack(side="left", fill="x", expand=True)

        self.ov_metric_sub = tk.Label(
            a_left, text="Active Route Latency",
            bg=P["BG_CARD"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 9), anchor="w",
        )
        self.ov_metric_sub.pack(fill="x")

        hero_row = tk.Frame(a_left, bg=P["BG_CARD"])
        hero_row.pack(fill="x", pady=(2, 0))
        self.ov_hero_ping = tk.Label(
            hero_row, text="-- ms",
            bg=P["BG_CARD"], fg=P["TEXT"], font=(FONT_FAMILY, 24, "bold"), anchor="w",
        )
        self.ov_hero_ping.pack(side="left")

        self.ov_sub_stats = tk.Label(
            hero_row, text="Avg --  ·  Min --  ·  Jitter --  ·  Loss --",
            bg=P["BG_CARD"], fg=P["TEXT_SUB"], font=(FONT_FAMILY, 9), anchor="w",
        )
        self.ov_sub_stats.pack(side="left", padx=(16, 0), pady=(8, 0))

        # Subtle flat sparkline in top-right of Analytics card
        self.spark_canvas = tk.Canvas(a_top, width=210, height=54, bg=P["BG_CARD_MUTED"], highlightthickness=0, bd=0)
        self.spark_canvas.pack(side="right", padx=(12, 0))

        # Signature thick violet pill bar (matches 23% bar in reference)
        self.hero_bar = ThickPillBar(self.analytics_card.body, height=48, radius=10, outer_bg=P["BG_CARD"])
        self.hero_bar.pack(fill="x", pady=(14, 0))
        self.hero_bar.set_value(0, "--%", "Waiting for probe...")

        # Section 2: Middle 2-Column Grid (Top Datacenters table + Node Matrix grid)
        mid = tk.Frame(parent, bg=P["BG_ROOT"])
        mid.pack(fill="both", expand=True, pady=(0, 18))
        mid.columnconfigure(0, weight=16)
        mid.columnconfigure(1, weight=10)
        mid.rowconfigure(1, weight=1)

        # Left header + quick continent filter
        ml_hdr = tk.Frame(mid, bg=P["BG_ROOT"])
        ml_hdr.grid(row=0, column=0, sticky="ew", padx=(0, 18), pady=(0, 8))
        tk.Label(ml_hdr, text="TOP DATACENTERS", bg=P["BG_ROOT"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(side="left")

        self.ov_cont_pills = {}
        pill_bar = tk.Frame(ml_hdr, bg=P["BG_ROOT"])
        pill_bar.pack(side="right")
        for code in ("ALL", "NA", "SA", "EU", "AS"):
            lbl = tk.Label(
                pill_bar, text=code, bg=P["BG_ROOT"], fg=P["TEXT_MUTED"],
                font=(FONT_FAMILY, 8, "bold"), padx=6, pady=2, cursor="hand2",
            )
            lbl.pack(side="left")
            lbl.bind("<ButtonRelease-1>", lambda e, c=code: self.set_continent_filter(c))
            self.ov_cont_pills[code] = lbl

        # Right header
        mr_hdr = tk.Frame(mid, bg=P["BG_ROOT"])
        mr_hdr.grid(row=0, column=1, sticky="ew", pady=(0, 8))
        tk.Label(mr_hdr, text="NODE MATRIX", bg=P["BG_ROOT"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(side="left")
        self.ov_matrix_hint = tk.Label(mr_hdr, text="Click node to route", bg=P["BG_ROOT"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8))
        self.ov_matrix_hint.pack(side="right")

        # Left card: clean 4-column table matching reference (single aligned grid!)
        self.top_dc_card = RoundedCard(mid, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, pad_x=20, pad_y=16)
        self.top_dc_card.grid(row=1, column=0, sticky="nsew", padx=(0, 18))

        self.top_dc_rows_frame = tk.Frame(self.top_dc_card.body, bg=P["BG_CARD"])
        self.top_dc_rows_frame.pack(fill="both", expand=True)
        self.top_dc_rows_frame.columnconfigure(0, weight=5, minsize=140)
        self.top_dc_rows_frame.columnconfigure(1, weight=2, minsize=68)
        self.top_dc_rows_frame.columnconfigure(2, weight=3, minsize=104)
        self.top_dc_rows_frame.columnconfigure(3, weight=2, minsize=54)

        # Right card: Compact circular Node Matrix (visual counterpart to Calendar in reference)
        self.matrix_card = RoundedCard(mid, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, pad_x=16, pad_y=14)
        self.matrix_card.grid(row=1, column=1, sticky="nsew")

        mc_hdr = tk.Frame(self.matrix_card.body, bg=P["BG_CARD"])
        mc_hdr.pack(fill="x", pady=(0, 8))
        prev_b = tk.Label(mc_hdr, text="<", bg=P["BG_CARD"], fg=P["TEXT_SUB"], font=(FONT_FAMILY, 10, "bold"), padx=8, cursor="hand2")
        prev_b.pack(side="left")
        prev_b.bind("<ButtonRelease-1>", lambda e: self._cycle_matrix_continent(-1))

        self.matrix_title_lbl = tk.Label(mc_hdr, text="Global (35)", bg=P["BG_CARD"], fg=P["TEXT"], font=(FONT_FAMILY, 10, "bold"))
        self.matrix_title_lbl.pack(side="left", expand=True)

        next_b = tk.Label(mc_hdr, text=">", bg=P["BG_CARD"], fg=P["TEXT_SUB"], font=(FONT_FAMILY, 10, "bold"), padx=8, cursor="hand2")
        next_b.pack(side="right")
        next_b.bind("<ButtonRelease-1>", lambda e: self._cycle_matrix_continent(1))

        self.node_grid_canvas = tk.Canvas(self.matrix_card.body, bg=P["BG_CARD"], highlightthickness=0, bd=0, cursor="hand2")
        self.node_grid_canvas.pack(fill="both", expand=True)
        self.node_grid_canvas.bind("<Configure>", lambda e: self._draw_node_matrix())
        self.node_grid_canvas.bind("<ButtonRelease-1>", self._on_node_matrix_click)
        self.node_grid_canvas.bind("<Motion>", self._on_node_matrix_hover)
        self.node_grid_canvas.bind("<Leave>", lambda e: self._on_node_matrix_leave())

        # Section 3: Bottom Signature Action Banner (curved violet arc + seamless canvas pill buttons)
        self.banner_canvas = tk.Canvas(parent, height=92, bg=P["BG_ROOT"], highlightthickness=0, bd=0)
        self.banner_canvas.pack(fill="x")
        self.banner_canvas.bind("<Configure>", self._redraw_banner)
        self.banner_canvas.bind("<Motion>", self._on_banner_motion)
        self.banner_canvas.bind("<Leave>", self._on_banner_leave)
        self.banner_canvas.bind("<ButtonRelease-1>", self._on_banner_click)
        self.banner_title_text = "Select a game and datacenter to route traffic"
        self.banner_sub_text = "Hardware ICMP probe ready · No active route overrides"
        self._banner_action_label = "Apply Route"
        self._banner_hover = None
        self._banner_hitboxes = {}

        self._refresh_continent_pills()

    def _redraw_banner(self, event=None):
        w = self.banner_canvas.winfo_width()
        h = self.banner_canvas.winfo_height() or 92
        if w < 100 or h < 40:
            return

        # Compute crisp button rectangles composited directly onto banner surface
        bh = 34
        by0 = (h - bh) // 2 + 4
        by1 = by0 + bh
        act_x1 = w - 26
        act_x0 = act_x1 - 118
        rep_x1 = act_x0 - 10
        rep_x0 = rep_x1 - 96

        rep_fill = P["BG_TRACK"] if self._reprobing else (P["BG_CARD_HOVER"] if self._banner_hover == "reprobe" else P["BG_CARD_ACTIVE"])
        act_fill = P["ACCENT_HOVER"] if self._banner_hover == "action" else P["ACCENT"]
        btns = [
            (rep_x0, by0, rep_x1, by1, 8, rep_fill),
            (act_x0, by0, act_x1, by1, 8, act_fill),
        ]

        self._banner_img = render_banner_bg(w, h, radius=14, outer_bg=P["BG_ROOT"], buttons=btns)
        self.banner_canvas.delete("all")
        self.banner_canvas.create_image(0, 0, image=self._banner_img, anchor="nw")

        self.banner_canvas.create_text(
            30, h // 2 - 11, text=self.banner_title_text,
            fill=P["TEXT"], font=(FONT_FAMILY, 11, "bold"), anchor="w",
        )
        self.banner_canvas.create_text(
            30, h // 2 + 12, text=self.banner_sub_text,
            fill="#E0E2F5", font=(FONT_FAMILY, 9), anchor="w",
        )

        # Button labels
        rep_fg = P["TEXT_MUTED"] if self._reprobing else P["TEXT"]
        self.banner_canvas.create_text((rep_x0 + rep_x1) // 2, (by0 + by1) // 2, text="Re-Probe", fill=rep_fg, font=(FONT_FAMILY, 9, "bold"))
        self.banner_canvas.create_text((act_x0 + act_x1) // 2, (by0 + by1) // 2, text=self._banner_action_label, fill=P["TEXT"], font=(FONT_FAMILY, 9, "bold"))

        # Top-right close / clear button (stops active routes)
        cx, cy = w - 22, 18
        close_fg = P["TEXT"] if self._banner_hover == "close" else P["TEXT_SUB"]
        self.banner_canvas.create_text(cx, cy, text="×", fill=close_fg, font=(FONT_FAMILY, 13))

        self._banner_hitboxes = {
            "reprobe": (rep_x0, by0, rep_x1, by1),
            "action": (act_x0, by0, act_x1, by1),
            "close": (cx - 12, cy - 12, cx + 12, cy + 12),
        }

    def _on_banner_motion(self, event):
        hit = None
        for name, (x0, y0, x1, y1) in self._banner_hitboxes.items():
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                hit = name
                break
        if hit != self._banner_hover:
            self._banner_hover = hit
            self.banner_canvas.configure(cursor="hand2" if hit else "arrow")
            self._redraw_banner()

    def _on_banner_leave(self, _):
        if self._banner_hover is not None:
            self._banner_hover = None
            self.banner_canvas.configure(cursor="arrow")
            self._redraw_banner()

    def _on_banner_click(self, event):
        for name, (x0, y0, x1, y1) in self._banner_hitboxes.items():
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                if name == "close":
                    self.stop_all_routes()
                elif name == "reprobe" and not self._reprobing:
                    self.run_reprobe_all()
                elif name == "action":
                    self._banner_primary_action()
                return

    def _banner_primary_action(self):
        if self.routes_active:
            self.launch_selected_game()
        else:
            self.apply_selected_routes()

    def _refresh_continent_pills(self):
        for code, lbl in self.ov_cont_pills.items():
            if code == self.current_continent:
                lbl.configure(fg=P["TEXT"], bg=P["ACCENT"])
            else:
                lbl.configure(fg=P["TEXT_MUTED"], bg=P["BG_ROOT"])

    def _apply_window_icon(self):
        try:
            ico_path = resolve_asset_path(os.path.join("assets", "pulsegpn.ico"))
            if ico_path:
                self.root.iconbitmap(default=ico_path)
        except Exception:
            pass
        try:
            p64 = ImageTk.PhotoImage(render_app_icon(64))
            p32 = ImageTk.PhotoImage(render_app_icon(32))
            self._app_icon_photos = [p64, p32]
            self.root.iconphoto(True, p64, p32)
        except Exception:
            pass

    def _active_game_slug(self):
        return (self.selected_game_obj.get("slug") or "global").lower() if self.selected_game_obj else "global"

    def _update_matrix_title(self):
        cont_code, label = CONTINENT_CYCLE[self.matrix_continent_idx]
        dcs = self.active_game_dcs or GLOBAL_DATACENTERS
        if cont_code == "ALL":
            self.matrix_title_lbl.configure(text=f"Servers ({len(dcs)})")
        else:
            cnt = sum(1 for dc in dcs if dc["continent"] == cont_code)
            self.matrix_title_lbl.configure(text=f"{label} ({cnt})")

    def _cycle_matrix_continent(self, delta):
        self.matrix_continent_idx = (self.matrix_continent_idx + delta) % len(CONTINENT_CYCLE)
        self._update_matrix_title()
        self._draw_node_matrix()

    def _draw_node_matrix(self):
        c = self.node_grid_canvas
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 60 or h < 60:
            return
        c.delete("all")
        self._node_hitboxes.clear()

        cont_code, _ = CONTINENT_CYCLE[self.matrix_continent_idx]
        dcs = self.active_game_dcs or GLOBAL_DATACENTERS
        nodes = [dc for dc in dcs if cont_code == "ALL" or dc["continent"] == cont_code]
        if not nodes:
            c.create_text(w // 2, h // 2, text="No servers in region", fill=P["TEXT_MUTED"], font=(FONT_FAMILY, 9))
            return

        cols = 7
        rows = max(1, (len(nodes) + cols - 1) // cols)

        cell_w = w / cols
        cell_h = min(38, max(26, (h - 24) / max(rows, 5)))
        start_y = max(8, (h - rows * cell_h) / 2 - 4)
        rad = min(13, int(min(cell_w, cell_h) * 0.40))

        pri_id = self.primary_dc.get("dcId") if self.primary_dc else None
        backup_ids = {b["dcId"] for b in self.backup_dcs}
        slug = self._active_game_slug()

        for idx, dc in enumerate(nodes):
            r = idx // cols
            col = idx % cols
            cx = cell_w * (col + 0.5)
            cy = start_y + cell_h * (r + 0.5)
            dc_id = dc["dcId"]
            ping_info = self.net.get_cached_ping(dc_id, game_slug=slug)
            reachable = bool(ping_info and ping_info.get("min", 999) < 900)

            if dc_id == pri_id:
                c.create_oval(cx - rad, cy - rad, cx + rad, cy + rad, fill=P["ACCENT"], outline="")
                fg = P["TEXT"]
                font = (FONT_FAMILY, 8, "bold")
            elif dc_id in backup_ids or dc_id in self.selected_dc_ids:
                c.create_oval(cx - rad, cy - rad, cx + rad, cy + rad, fill=P["BG_CARD_ACTIVE"], outline=P["ACCENT"], width=1.5)
                fg = P["TEXT"]
                font = (FONT_FAMILY, 8, "bold")
            elif self._node_hover_dc == dc_id:
                c.create_oval(cx - rad, cy - rad, cx + rad, cy + rad, fill=P["BG_CARD_ACTIVE"], outline="")
                fg = P["TEXT"]
                font = (FONT_FAMILY, 8, "bold")
            else:
                fg = P["TEXT_SUB"] if reachable else P["TEXT_MUTED"]
                font = (FONT_FAMILY, 8, "bold" if reachable else "normal")

            c.create_text(cx, cy, text=dc["code"], fill=fg, font=font)
            self._node_hitboxes.append((cx - rad - 3, cy - rad - 3, cx + rad + 3, cy + rad + 3, dc))

    def _on_node_matrix_hover(self, event):
        hit = None
        for x0, y0, x1, y1, dc in self._node_hitboxes:
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                hit = dc
                break
        new_id = hit["dcId"] if hit else None
        if new_id != self._node_hover_dc:
            self._node_hover_dc = new_id
            if hit:
                p = self.net.get_cached_ping(hit["dcId"], game_slug=self._active_game_slug())
                p_txt = f"{p['min']:.0f} ms" if (p and p.get("min", 999) < 900) else "unprobed"
                self.ov_matrix_hint.configure(text=f"{hit['city']} · {p_txt}", fg=P["TEXT_SUB"])
            else:
                self.ov_matrix_hint.configure(text="Click node to route", fg=P["TEXT_MUTED"])
            self._draw_node_matrix()

    def _on_node_matrix_leave(self):
        if self._node_hover_dc is not None:
            self._node_hover_dc = None
            self.ov_matrix_hint.configure(text="Click node to route", fg=P["TEXT_MUTED"])
            self._draw_node_matrix()

    def _on_node_matrix_click(self, event):
        for x0, y0, x1, y1, dc in self._node_hitboxes:
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                self._select_datacenter(dc["dcId"])
                return

    def _render_top_dc_table(self):
        grid = self.top_dc_rows_frame
        for w in grid.winfo_children():
            w.destroy()
        self._top_table_rows.clear()

        # Header row inside the SAME grid so all columns align pixel-perfectly
        tk.Label(grid, text="Datacenter", bg=P["BG_CARD"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8), anchor="w", padx=6).grid(row=0, column=0, sticky="w", pady=(0, 8))
        tk.Label(grid, text="Ping", bg=P["BG_CARD"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8), anchor="w").grid(row=0, column=1, sticky="w", pady=(0, 8))
        tk.Label(grid, text="Stability", bg=P["BG_CARD"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8), anchor="w", padx=4).grid(row=0, column=2, sticky="w", pady=(0, 8))
        tk.Label(grid, text="Quality", bg=P["BG_CARD"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8), anchor="e", padx=6).grid(row=0, column=3, sticky="e", pady=(0, 8))

        pri_id = self.primary_dc.get("dcId") if self.primary_dc else None
        rows = self.ranked_routes[:6]
        if not rows or self._reprobing:
            g_title = self.selected_game_obj.get("title", "game") if self.selected_game_obj else "game"
            n_srv = len(self.active_game_dcs)
            msg = self._reprobe_progress_text or f"Benchmarking {g_title} ({n_srv} servers)..."
            tk.Label(grid, text=msg, bg=P["BG_CARD"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 9)).grid(row=1, column=0, columnspan=4, pady=24)
            return

        grid_r = 1
        for idx, r in enumerate(rows):
            dc = r["dc"]
            is_pri = (dc["dcId"] == pri_id)
            row_bg = P["BG_CARD_ACTIVE"] if is_pri else P["BG_CARD"]

            if idx > 0:
                tk.Frame(grid, bg=P["BORDER"], height=1).grid(row=grid_r, column=0, columnspan=4, sticky="ew")
                grid_r += 1

            # Background strip for primary row highlight
            if is_pri:
                bg_strip = tk.Frame(grid, bg=row_bg)
                bg_strip.grid(row=grid_r, column=0, columnspan=4, sticky="nsew", pady=1)

            name_txt = f"{dc['city']}, {dc['country']}"
            n_lbl = tk.Label(grid, text=name_txt, bg=row_bg, fg=P["TEXT"] if is_pri else P["TEXT_SUB"], font=(FONT_FAMILY, 9, "bold" if is_pri else "normal"), anchor="w", padx=6, pady=9, cursor="hand2")
            n_lbl.grid(row=grid_r, column=0, sticky="nsew", pady=1)

            ping_txt = f"{r['min']:.0f} ms" if r["min"] < 900 else "--"
            p_lbl = tk.Label(grid, text=ping_txt, bg=row_bg, fg=P["TEXT_SUB"], font=(FONT_MONO, 9), anchor="w", pady=9, cursor="hand2")
            p_lbl.grid(row=grid_r, column=1, sticky="nsew", pady=1)

            bar_wrap = tk.Frame(grid, bg=row_bg, cursor="hand2")
            bar_wrap.grid(row=grid_r, column=2, sticky="nsew", pady=1)
            bar = MiniPillBar(bar_wrap, width=88, height=8, outer_bg=row_bg)
            bar.set_value(r["quality"], fill=P["ACCENT"])
            bar.pack(anchor="w", padx=4, pady=15)

            q = r["quality"]
            q_col = P["GREEN"] if q >= 70 else (P["AMBER"] if q >= 45 else P["RED"])
            q_txt = f"{q}%" if r["min"] < 900 else "--"
            q_lbl = tk.Label(grid, text=q_txt, bg=row_bg, fg=q_col, font=(FONT_FAMILY, 9, "bold"), anchor="e", padx=6, pady=9, cursor="hand2")
            q_lbl.grid(row=grid_r, column=3, sticky="nsew", pady=1)

            dc_id = dc["dcId"]
            for w in (n_lbl, p_lbl, bar_wrap, bar, q_lbl):
                w.bind("<ButtonRelease-1>", lambda e, did=dc_id: self._select_datacenter(did))
            self._top_table_rows.append(bar)
            grid_r += 1

    def _draw_sparkline(self):
        c = self.spark_canvas
        w = int(c.cget("width"))
        h = int(c.cget("height"))
        c.delete("all")
        pts = list(self.ping_history)
        if not self.live_graph_active:
            c.create_text(w // 2, h // 2, text="Paused", fill=P["TEXT_MUTED"], font=(FONT_FAMILY, 8))
            return
        if len(pts) < 2:
            c.create_text(w // 2, h // 2, text="Measuring...", fill=P["TEXT_MUTED"], font=(FONT_FAMILY, 8))
            return
        lo = max(0.0, min(pts) - 5.0)
        hi = max(lo + 15.0, max(pts) + 5.0)
        step = (w - 16) / max(1, len(pts) - 1)
        coords = []
        for i, v in enumerate(pts):
            x = 8 + i * step
            y = h - 8 - ((v - lo) / (hi - lo)) * (h - 16)
            coords.extend([x, y])
        cur = pts[-1]
        col = P["GREEN"] if cur < 75 else (P["AMBER"] if cur < 130 else P["RED"])
        c.create_line(coords, fill=col, width=2, smooth=True)

    # ------------------------------------------------------------------
    # PAGE 2: ROUTE TUNER (FULL 35-DATACENTER MATRIX)
    # ------------------------------------------------------------------
    def _build_page_routes(self, parent):
        hdr = tk.Frame(parent, bg=P["BG_ROOT"])
        hdr.pack(fill="x", pady=(0, 10))
        tk.Label(hdr, text="ROUTE TUNER", bg=P["BG_ROOT"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(side="left")
        self.rt_reprobe_lbl = tk.Label(hdr, text="", bg=P["BG_ROOT"], fg=P["ACCENT"], font=(FONT_FAMILY, 8, "bold"))
        self.rt_reprobe_lbl.pack(side="right")

        # Top Control Card
        ctrl = RoundedCard(parent, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, pad_x=18, pad_y=14, height=136)
        ctrl.pack(fill="x", pady=(0, 14))
        ctrl.pack_propagate(False)

        row1 = tk.Frame(ctrl.body, bg=P["BG_CARD"])
        row1.pack(fill="x")
        self.rt_game_lbl = tk.Label(row1, text="Active Game: --", bg=P["BG_CARD"], fg=P["TEXT"], font=(FONT_FAMILY, 11, "bold"), anchor="w")
        self.rt_game_lbl.pack(side="left")

        btn_grp = tk.Frame(row1, bg=P["BG_CARD"])
        btn_grp.pack(side="right")
        RoundedButton(btn_grp, "Bind .exe", self.browse_exe_for_selected, width=88, height=30, radius=8, fill=P["BG_CARD_ACTIVE"], hover_fill=P["BG_CARD_HOVER"], outer_bg=P["BG_CARD"]).pack(side="left", padx=4)
        self.rt_reprobe_btn = RoundedButton(btn_grp, "Re-Probe All", self.run_reprobe_all, width=102, height=30, radius=8, fill=P["BG_CARD_ACTIVE"], hover_fill=P["BG_CARD_HOVER"], outer_bg=P["BG_CARD"])
        self.rt_reprobe_btn.pack(side="left", padx=4)
        self.rt_apply_btn = RoundedButton(btn_grp, "Apply Route", self.apply_selected_routes, width=104, height=30, radius=8, fill=P["ACCENT"], hover_fill=P["ACCENT_HOVER"], outer_bg=P["BG_CARD"])
        self.rt_apply_btn.pack(side="left", padx=4)
        RoundedButton(btn_grp, "Stop", self.stop_all_routes, width=64, height=30, radius=8, fill=P["RED_BG"], hover_fill=P["RED"], fg=P["TEXT"], outer_bg=P["BG_CARD"]).pack(side="left", padx=(4, 0))

        self.rt_path_lbl = tk.Label(ctrl.body, text="Executable path: Auto-detecting...", bg=P["BG_CARD"], fg=P["TEXT_MUTED"], font=(FONT_MONO, 8), anchor="w")
        self.rt_path_lbl.pack(fill="x", pady=(6, 10))

        row2 = tk.Frame(ctrl.body, bg=P["BG_CARD"])
        row2.pack(fill="x")

        for var, label, cmd in (
            (self.region_lock_var, "Firewall Region Isolation", self._on_region_lock_toggle),
            (self.multi_node_var, "Multi-Node Backups", None),
            (self.hotswap_var, "Socket Reset Hot-Swap", None),
        ):
            grp = tk.Frame(row2, bg=P["BG_CARD"])
            grp.pack(side="left", padx=(0, 22))
            FlatSwitch(grp, var, command=cmd, outer_bg=P["BG_CARD"]).pack(side="left")
            tk.Label(grp, text=label, bg=P["BG_CARD"], fg=P["TEXT_SUB"], font=(FONT_FAMILY, 9)).pack(side="left", padx=(8, 0))

        # Continent combobox on right of row2
        self.rt_cont_var = tk.StringVar(value="ALL")
        cb = ttk.Combobox(row2, textvariable=self.rt_cont_var, values=["ALL", "NA", "SA", "EU", "AS", "OC", "AF"], state="readonly", width=7, style="Dark.TCombobox")
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda e: self.set_continent_filter(self.rt_cont_var.get()))
        tk.Label(row2, text="Region:", bg=P["BG_CARD"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8)).pack(side="right", padx=(0, 6))

        # Main 35-DC Matrix Card
        tbl_card = RoundedCard(parent, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, pad_x=14, pad_y=12)
        tbl_card.pack(fill="both", expand=True)

        cols = ("sel", "role", "code", "region", "ip", "subnet", "min", "avg", "jitter", "quality")
        self.rt_tree = ttk.Treeview(tbl_card.body, columns=cols, show="headings", style="Dark.Treeview")
        col_defs = [
            ("sel", "Sel", 38, "center", False),
            ("role", "Role", 68, "center", False),
            ("code", "Node", 46, "center", False),
            ("region", "Datacenter", 156, "w", True),
            ("ip", "Gateway IP", 106, "center", False),
            ("subnet", "Subnet / Tag", 132, "w", True),
            ("min", "Min", 58, "center", False),
            ("avg", "Avg", 58, "center", False),
            ("jitter", "Jitter", 48, "center", False),
            ("quality", "Quality", 58, "center", False),
        ]
        for cid, txt, wid, anch, stretch in col_defs:
            self.rt_tree.heading(cid, text=txt, command=lambda c=cid: self._sort_routes(c))
            self.rt_tree.column(cid, width=wid, minwidth=wid - 6, anchor=anch, stretch=stretch)

        sb = ttk.Scrollbar(tbl_card.body, orient="vertical", command=self.rt_tree.yview, style="CardSlim.Vertical.TScrollbar")
        self.rt_tree.configure(yscrollcommand=sb.set)
        self.rt_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.rt_tree.bind("<ButtonRelease-1>", self._on_rt_tree_click)

    def _sort_routes(self, col):
        if self.sort_col == col:
            self.sort_rev = not self.sort_rev
        else:
            self.sort_col = col
            self.sort_rev = False
        self._render_routes_views()

    def _on_rt_tree_click(self, event):
        item = self.rt_tree.identify_row(event.y)
        if not item:
            return
        try:
            dc_id = int(item)
            self._select_datacenter(dc_id)
        except Exception:
            pass

    def _on_region_lock_toggle(self):
        if not self.region_lock_var.get():
            self.net.clear_fortnite_subregion_lock()
            self.net.clear_global_region_lock()
            self.append_log("[Firewall] Region isolation disabled.")
        elif self.routes_active:
            self.apply_selected_routes()

    # ------------------------------------------------------------------
    # PAGE 3: GAMES LIBRARY
    # ------------------------------------------------------------------
    def _build_page_games(self, parent):
        hdr = tk.Frame(parent, bg=P["BG_ROOT"])
        hdr.pack(fill="x", pady=(0, 10))
        tk.Label(hdr, text="GAME LIBRARY", bg=P["BG_ROOT"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(side="left")
        self.lib_count_lbl = tk.Label(hdr, text="0 detected", bg=P["BG_ROOT"], fg=P["GREEN"], font=(FONT_FAMILY, 8, "bold"))
        self.lib_count_lbl.pack(side="right")

        bar = RoundedCard(parent, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=12, pad_x=14, pad_y=10, height=56)
        bar.pack(fill="x", pady=(0, 14))
        bar.pack_propagate(False)

        s_ent = tk.Entry(bar.body, textvariable=self.lib_search_var, bg=P["BG_INPUT"], fg=P["TEXT"], insertbackground=P["ACCENT"], relief="flat", width=26, font=(FONT_FAMILY, 9))
        s_ent.pack(side="left", ipady=5, padx=(0, 12))
        self._attach_placeholder(s_ent, "Search title or .exe...")

        self.lib_btn_inst = RoundedButton(bar.body, "Installed", lambda: self._set_catalog_mode("installed"), width=86, height=30, radius=8, fill=P["ACCENT"], outer_bg=P["BG_CARD"])
        self.lib_btn_inst.pack(side="left", padx=4)
        self.lib_btn_all = RoundedButton(bar.body, "All Catalog", lambda: self._set_catalog_mode("all"), width=92, height=30, radius=8, fill=P["BG_CARD_ACTIVE"], hover_fill=P["BG_CARD_HOVER"], outer_bg=P["BG_CARD"])
        self.lib_btn_all.pack(side="left", padx=4)

        RoundedButton(bar.body, "Launch", self.launch_selected_game, width=82, height=30, radius=8, fill=P["ACCENT"], outer_bg=P["BG_CARD"]).pack(side="right", padx=(4, 0))
        RoundedButton(bar.body, "Bind .exe", self.browse_custom_game, width=88, height=30, radius=8, fill=P["BG_CARD_ACTIVE"], hover_fill=P["BG_CARD_HOVER"], outer_bg=P["BG_CARD"]).pack(side="right", padx=4)
        RoundedButton(bar.body, "Rescan PC", self._rescan_games_async, width=88, height=30, radius=8, fill=P["BG_CARD_ACTIVE"], hover_fill=P["BG_CARD_HOVER"], outer_bg=P["BG_CARD"]).pack(side="right", padx=4)

        card = RoundedCard(parent, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, pad_x=14, pad_y=12)
        card.pack(fill="both", expand=True)

        cols = ("title", "source", "exe", "path", "ports")
        self.lib_tree = ttk.Treeview(card.body, columns=cols, show="headings", style="Dark.Treeview")
        for cid, txt, wid, anch in (
            ("title", "Game", 200, "w"),
            ("source", "Source", 90, "center"),
            ("exe", "Executable", 190, "w"),
            ("path", "Disk Path", 280, "w"),
            ("ports", "Ports", 140, "w"),
        ):
            self.lib_tree.heading(cid, text=txt)
            self.lib_tree.column(cid, width=wid, anchor=anch)

        sb = ttk.Scrollbar(card.body, orient="vertical", command=self.lib_tree.yview, style="CardSlim.Vertical.TScrollbar")
        self.lib_tree.configure(yscrollcommand=sb.set)
        self.lib_tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.lib_tree.bind("<<TreeviewSelect>>", self._on_lib_select)
        self.lib_tree.bind("<Double-1>", self._on_lib_double_click)
        self.lib_search_var.trace_add("write", lambda *_: self._render_library_table())

    def _set_catalog_mode(self, mode):
        self.catalog_mode = mode
        if mode == "installed":
            self.lib_btn_inst.set_colors(P["ACCENT"], P["ACCENT_HOVER"])
            self.lib_btn_all.set_colors(P["BG_CARD_ACTIVE"], P["BG_CARD_HOVER"])
        else:
            self.lib_btn_inst.set_colors(P["BG_CARD_ACTIVE"], P["BG_CARD_HOVER"])
            self.lib_btn_all.set_colors(P["ACCENT"], P["ACCENT_HOVER"])
        self._render_library_table()

    def _render_library_table(self):
        for i in self.lib_tree.get_children():
            self.lib_tree.delete(i)
        q = self.lib_search_var.get().strip().lower()
        if q == "search title or .exe...":
            q = ""
        base = self.installed_games if self.catalog_mode == "installed" else self.all_games
        if q:
            base = [g for g in base if q in g.get("title", "").lower() or q in g.get("exe", "").lower()]
        self.filtered_library = list(base)
        for idx, g in enumerate(self.filtered_library[:500]):
            src = "Running" if g.get("is_running") else g.get("install_source", "Catalog")
            path = g.get("installed_path") or "Not bound"
            self.lib_tree.insert("", "end", iid=str(idx), values=(g.get("title", ""), src, g.get("exe", ""), path, g.get("ports", "")))
        self.lib_count_lbl.configure(text=f"{len(self.installed_games)} installed · {len(self.all_games)} catalog")

    def _on_lib_select(self, _):
        sel = self.lib_tree.selection()
        if not sel:
            return
        try:
            g = self.filtered_library[int(sel[0])]
            self.select_game(g)
        except Exception:
            pass

    def _on_lib_double_click(self, _):
        sel = self.lib_tree.selection()
        if not sel:
            return
        try:
            g = self.filtered_library[int(sel[0])]
            self.select_game(g)
            self.switch_page("overview")
        except Exception:
            pass

    # ------------------------------------------------------------------
    # PAGE 4: SYSTEM & NETWORK TWEAKS + MANUAL NT TIMER
    # ------------------------------------------------------------------
    def _build_page_tweaks(self, parent):
        hdr = tk.Frame(parent, bg=P["BG_ROOT"])
        hdr.pack(fill="x", pady=(0, 10))
        tk.Label(hdr, text="SYSTEM & NETWORK TWEAKS (OPT-IN ONLY)", bg=P["BG_ROOT"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(side="left")

        btn_bar = tk.Frame(hdr, bg=P["BG_ROOT"])
        btn_bar.pack(side="right")
        RoundedButton(btn_bar, "Refresh State", self._refresh_tweaks_state, width=106, height=28, radius=8, fill=P["BG_CARD"], hover_fill=P["BG_CARD_ACTIVE"], outer_bg=P["BG_ROOT"]).pack(side="left", padx=4)
        RoundedButton(btn_bar, "Apply Selected", self._apply_selected_tweaks_ui, width=116, height=28, radius=8, fill=P["ACCENT"], hover_fill=P["ACCENT_HOVER"], outer_bg=P["BG_ROOT"]).pack(side="left", padx=(4, 0))

        # Scrollable 2-column tweaks grid
        tw_scroll = ScrollableFrame(parent, bg=P["BG_ROOT"])
        tw_scroll.pack(fill="both", expand=True, pady=(0, 14))
        grid_f = tw_scroll.inner
        grid_f.columnconfigure(0, weight=1)
        grid_f.columnconfigure(1, weight=1)

        for idx, (key, title, desc, default_on) in enumerate(SYSTEM_TWEAKS):
            var = tk.BooleanVar(value=default_on)
            self.tweak_vars[key] = var
            card = RoundedCard(grid_f, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=12, pad_x=14, pad_y=11, height=78)
            card.grid(row=idx // 2, column=idx % 2, sticky="ew", padx=(0 if idx % 2 == 0 else 6, 6 if idx % 2 == 0 else 0), pady=5)
            card.pack_propagate(False)

            top = tk.Frame(card.body, bg=P["BG_CARD"])
            top.pack(fill="x")
            tk.Label(top, text=title, bg=P["BG_CARD"], fg=P["TEXT"], font=(FONT_FAMILY, 9, "bold"), anchor="w").pack(side="left")
            FlatSwitch(top, var, outer_bg=P["BG_CARD"]).pack(side="right")

            tk.Label(card.body, text=desc, bg=P["BG_CARD"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8), anchor="w", wraplength=350, justify="left").pack(fill="x", pady=(4, 0))

        # Manual NT Timer Resolution Card
        t_card = RoundedCard(parent, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, pad_x=18, pad_y=14, height=112)
        t_card.pack(fill="x")
        t_card.pack_propagate(False)

        t_hdr = tk.Frame(t_card.body, bg=P["BG_CARD"])
        t_hdr.pack(fill="x", pady=(0, 10))
        tk.Label(t_hdr, text="NT Timer Resolution (Manual Control)", bg=P["BG_CARD"], fg=P["TEXT"], font=(FONT_FAMILY, 10, "bold")).pack(side="left")
        self.timer_status_lbl = tk.Label(t_hdr, text="Current: -- ms", bg=P["BG_CARD"], fg=P["GREEN"], font=(FONT_MONO, 9, "bold"))
        self.timer_status_lbl.pack(side="right")

        t_row = tk.Frame(t_card.body, bg=P["BG_CARD"])
        t_row.pack(fill="x")
        for val in (0.50, 0.75, 1.00):
            RoundedButton(
                t_row, f"{val:.2f} ms", lambda v=val: self._set_timer_ui(v),
                width=74, height=30, radius=8, fill=P["BG_CARD_ACTIVE"], hover_fill=P["ACCENT"], outer_bg=P["BG_CARD"],
            ).pack(side="left", padx=(0, 6))

        self.timer_entry = tk.Entry(t_row, width=7, bg=P["BG_INPUT"], fg=P["TEXT"], insertbackground=P["ACCENT"], relief="flat", font=(FONT_MONO, 10), justify="center")
        self.timer_entry.insert(0, "0.50")
        self.timer_entry.pack(side="left", ipady=4, padx=(10, 6))
        RoundedButton(t_row, "Set Custom", self._set_custom_timer_ui, width=92, height=30, radius=8, fill=P["ACCENT"], outer_bg=P["BG_CARD"]).pack(side="left", padx=(0, 8))
        RoundedButton(t_row, "Release Default", self._reset_timer_ui, width=116, height=30, radius=8, fill=P["BG_CARD_ACTIVE"], hover_fill=P["RED_BG"], outer_bg=P["BG_CARD"]).pack(side="right")

    def _refresh_tweaks_state(self):
        exe = self.selected_game_obj.get("exe", "") if self.selected_game_obj else ""
        states = self.tweaks.read_current_states(game_exe=exe)
        for k, val in states.items():
            if k in self.tweak_vars:
                self.tweak_vars[k].set(bool(val))
        finest, coarsest, cur = self.tweaks.query_timer_resolution()
        cust = self.tweaks.custom_timer_ms
        tag = f"Manual {cust:.2f} ms" if cust else "System"
        self.timer_status_lbl.configure(text=f"Current: {cur:.2f} ms ({tag}) · HW {finest:.2f}–{coarsest:.2f} ms")

    def _apply_selected_tweaks_ui(self):
        chosen = [k for k, v in self.tweak_vars.items() if v.get()]
        exe = self.selected_game_obj.get("exe", "") if self.selected_game_obj else ""
        def worker():
            self.tweaks.apply_selected_tweaks(chosen, game_exe=exe)
            self.dispatch_ui(self._refresh_tweaks_state)
        threading.Thread(target=worker, daemon=True).start()

    def _set_timer_ui(self, val_ms):
        ok, _ = self.tweaks.set_timer_resolution(val_ms)
        if ok:
            self.catalog.save_preference("custom_timer_resolution_ms", f"{val_ms:.2f}")
            self.timer_entry.delete(0, "end")
            self.timer_entry.insert(0, f"{val_ms:.2f}")
        self._refresh_tweaks_state()

    def _set_custom_timer_ui(self):
        try:
            val = float(self.timer_entry.get().strip())
            if not (0.5 <= val <= 15.625):
                raise ValueError("Range must be 0.50 to 15.625 ms")
            self._set_timer_ui(val)
        except Exception as e:
            messagebox.showwarning("Invalid Value", f"Enter a valid decimal in milliseconds (0.50 - 15.625).\n{e}", parent=self.root)

    def _reset_timer_ui(self):
        self.tweaks.reset_timer_resolution()
        self.catalog.save_preference("custom_timer_resolution_ms", "0.0")
        self._refresh_tweaks_state()

    # ------------------------------------------------------------------
    # PAGE 5: NETWORK ADAPTERS, DNS BENCHMARK & SOCKET SNIFFER
    # ------------------------------------------------------------------
    def _build_page_network(self, parent):
        hdr = tk.Frame(parent, bg=P["BG_ROOT"])
        hdr.pack(fill="x", pady=(0, 8))
        tk.Label(hdr, text="ACTIVE NETWORK ADAPTERS", bg=P["BG_ROOT"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(side="left")
        RoundedButton(hdr, "Refresh", self._refresh_adapters_view, width=80, height=26, radius=7, fill=P["BG_CARD"], hover_fill=P["BG_CARD_ACTIVE"], outer_bg=P["BG_ROOT"]).pack(side="right")

        nic_card = RoundedCard(parent, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, pad_x=14, pad_y=12, height=170)
        nic_card.pack(fill="x", pady=(0, 16))
        nic_card.pack_propagate(False)

        self.nic_tree = ttk.Treeview(nic_card.body, columns=("name", "ip", "gw", "speed", "metric", "dns"), show="headings", style="Dark.Treeview")
        for cid, txt, wid, anch in (
            ("name", "Adapter", 160, "w"),
            ("ip", "IPv4", 120, "center"),
            ("gw", "Gateway", 120, "center"),
            ("speed", "Link", 86, "center"),
            ("metric", "Metric / IF", 100, "center"),
            ("dns", "DNS", 200, "w"),
        ):
            self.nic_tree.heading(cid, text=txt)
            self.nic_tree.column(cid, width=wid, anchor=anch)
        self.nic_tree.pack(fill="both", expand=True)

        bottom = tk.Frame(parent, bg=P["BG_ROOT"])
        bottom.pack(fill="both", expand=True)
        bottom.columnconfigure(0, weight=1)
        bottom.columnconfigure(1, weight=1)
        bottom.rowconfigure(1, weight=1)

        # Left: DNS Benchmark
        d_hdr = tk.Frame(bottom, bg=P["BG_ROOT"])
        d_hdr.grid(row=0, column=0, sticky="ew", padx=(0, 10), pady=(0, 8))
        tk.Label(d_hdr, text="DNS BENCHMARK", bg=P["BG_ROOT"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(side="left")
        RoundedButton(d_hdr, "Benchmark & Apply", self._run_dns_bench, width=130, height=26, radius=7, fill=P["ACCENT"], outer_bg=P["BG_ROOT"]).pack(side="right")

        dns_card = RoundedCard(bottom, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, pad_x=12, pad_y=10)
        dns_card.grid(row=1, column=0, sticky="nsew", padx=(0, 10))
        self.dns_tree = ttk.Treeview(dns_card.body, columns=("prov", "pri", "sec", "ms"), show="headings", style="Dark.Treeview")
        for cid, txt, wid in (("prov", "Provider", 110), ("pri", "Primary", 110), ("sec", "Secondary", 110), ("ms", "Latency", 76)):
            self.dns_tree.heading(cid, text=txt)
            self.dns_tree.column(cid, width=wid, anchor="center")
        self.dns_tree.pack(fill="both", expand=True)
        for name, pri, sec in DNS_SERVERS:
            self.dns_tree.insert("", "end", values=(name, pri, sec, "--"))

        # Right: Live Socket Sniffer
        s_hdr = tk.Frame(bottom, bg=P["BG_ROOT"])
        s_hdr.grid(row=0, column=1, sticky="ew", padx=(10, 0), pady=(0, 8))
        tk.Label(s_hdr, text="LIVE SOCKET SNIFFER", bg=P["BG_ROOT"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(side="left")
        RoundedButton(s_hdr, "Scan Active Game", self._run_sniffer, width=124, height=26, radius=7, fill=P["BG_CARD"], hover_fill=P["BG_CARD_ACTIVE"], outer_bg=P["BG_ROOT"]).pack(side="right")

        sn_card = RoundedCard(bottom, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, pad_x=12, pad_y=10)
        sn_card.grid(row=1, column=1, sticky="nsew", padx=(10, 0))
        self.sniffer_tree = ttk.Treeview(sn_card.body, columns=("src", "proto", "ip", "port"), show="headings", style="Dark.Treeview")
        for cid, txt, wid in (("src", "PID / Log", 86), ("proto", "Proto", 62), ("ip", "Remote IP", 150), ("port", "Port", 76)):
            self.sniffer_tree.heading(cid, text=txt)
            self.sniffer_tree.column(cid, width=wid, anchor="center")
        self.sniffer_tree.pack(fill="both", expand=True)

    def _refresh_adapters_view(self):
        ifs = self.net.get_active_interfaces()
        for i in self.nic_tree.get_children():
            self.nic_tree.delete(i)
        for iface in ifs:
            spd = f"{iface['speed_mbps']} Mbps" if iface["speed_mbps"] > 0 else "--"
            self.nic_tree.insert("", "end", values=(
                iface["name"],
                iface["ip"],
                iface["gateway"] or "--",
                spd,
                f"M{iface['metric']} (IF #{iface['if_index']})",
                iface["dns"] or "DHCP",
            ))

    def _run_dns_bench(self):
        self.append_log("[DNS] Benchmarking 7 DNS servers...")
        def worker():
            res = self.net.benchmark_dns_servers()
            def update():
                for i in self.dns_tree.get_children():
                    self.dns_tree.delete(i)
                for ms, name, pri, sec in res:
                    self.dns_tree.insert("", "end", values=(name, pri, sec, f"{ms:.1f} ms" if ms < 900 else "Timeout"))
            self.dispatch_ui(update)
            if res and res[0][0] < 900:
                _, best_name, p_dns, s_dns = res[0]
                self.append_log(f"[DNS] Fastest: {best_name} ({p_dns}) at {res[0][0]:.1f} ms.")
                self.net.apply_dns_to_active_interfaces(p_dns, s_dns)
                self.dispatch_ui(self._refresh_adapters_view)
        threading.Thread(target=worker, daemon=True).start()

    def _run_sniffer(self):
        exe = self.selected_game_obj.get("exe", "") if self.selected_game_obj else ""
        if not exe:
            return
        self.append_log(f"[Sniffer] Scanning sockets for {exe}...")
        def worker():
            conns = self.net.sniff_process_connections(exe)
            def update():
                for i in self.sniffer_tree.get_children():
                    self.sniffer_tree.delete(i)
                for row in conns:
                    self.sniffer_tree.insert("", "end", values=row)
                if not conns:
                    self.append_log(f"[Sniffer] No active remote game connections found for {exe}.")
            self.dispatch_ui(update)
        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------
    # PAGE 6: TOOLS, DIAGNOSTICS & EVENT LOG
    # ------------------------------------------------------------------
    def _build_page_tools(self, parent):
        tk.Label(parent, text="MAINTENANCE & DIAGNOSTICS", bg=P["BG_ROOT"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(anchor="w", pady=(0, 8))

        act_card = RoundedCard(parent, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, pad_x=18, pad_y=14, height=84)
        act_card.pack(fill="x", pady=(0, 16))
        act_card.pack_propagate(False)

        row = tk.Frame(act_card.body, bg=P["BG_CARD"])
        row.pack(fill="x", pady=8)
        RoundedButton(row, "Trim RAM Sets", self._run_ram_trim, width=116, height=34, radius=8, fill=P["BG_CARD_ACTIVE"], hover_fill=P["BG_CARD_HOVER"], outer_bg=P["BG_CARD"]).pack(side="left", padx=(0, 8))
        RoundedButton(row, "Inspect Rules", self._inspect_rules_ui, width=112, height=34, radius=8, fill=P["BG_CARD_ACTIVE"], hover_fill=P["BG_CARD_HOVER"], outer_bg=P["BG_CARD"]).pack(side="left", padx=(0, 8))
        RoundedButton(row, "Repair Fortnite EGL", self._repair_fortnite_ui, width=140, height=34, radius=8, fill=P["BG_CARD_ACTIVE"], hover_fill=P["BG_CARD_HOVER"], outer_bg=P["BG_CARD"]).pack(side="left", padx=(0, 8))
        RoundedButton(row, "Flush All Routes", self.stop_all_routes, width=124, height=34, radius=8, fill=P["RED_BG"], hover_fill=P["RED"], outer_bg=P["BG_CARD"]).pack(side="left", padx=(0, 8))
        RoundedButton(row, "Quit App", self.exit_application, width=90, height=34, radius=8, fill=P["RED_BG"], hover_fill=P["RED"], outer_bg=P["BG_CARD"]).pack(side="right")

        log_hdr = tk.Frame(parent, bg=P["BG_ROOT"])
        log_hdr.pack(fill="x", pady=(0, 8))
        tk.Label(log_hdr, text="SESSION LOG", bg=P["BG_ROOT"], fg=P["TEXT_MUTED"], font=(FONT_FAMILY, 8, "bold")).pack(side="left")
        RoundedButton(log_hdr, "Clear", self._clear_log, width=64, height=24, radius=6, fill=P["BG_CARD"], hover_fill=P["BG_CARD_ACTIVE"], outer_bg=P["BG_ROOT"]).pack(side="right")

        log_card = RoundedCard(parent, fill=P["BG_CARD"], outer_bg=P["BG_ROOT"], radius=14, pad_x=14, pad_y=12)
        log_card.pack(fill="both", expand=True)

        self.log_text = tk.Text(
            log_card.body, bg=P["BG_INPUT"], fg=P["TEXT_SUB"],
            font=(FONT_MONO, 9), relief="flat", bd=0, padx=10, pady=8, state="disabled",
        )
        sb = ttk.Scrollbar(log_card.body, orient="vertical", command=self.log_text.yview, style="CardSlim.Vertical.TScrollbar")
        self.log_text.configure(yscrollcommand=sb.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

    def _run_ram_trim(self):
        threading.Thread(target=self.tweaks.clean_ram_working_sets, daemon=True).start()

    def _inspect_rules_ui(self):
        def worker():
            summary = self.net.inspect_active_rules_summary()
            for line in summary.splitlines():
                self.append_log(line)
        threading.Thread(target=worker, daemon=True).start()

    def _repair_fortnite_ui(self):
        threading.Thread(target=self.catalog.repair_fortnite_egl_backend, daemon=True).start()

    def _clear_log(self):
        self.log_buffer.clear()
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    # ------------------------------------------------------------------
    # CORE INTERACTIONS (GAME SELECTION, ROUTING, PROBING)
    # ------------------------------------------------------------------
    def _initial_bootstrap_worker(self):
        self.append_log(f"[{APP_NAME}] Starting v{APP_VERSION}...")
        all_g = self.catalog.load_catalog()
        inst_g = self.catalog.scan_installed_games()
        ifs = self.net.get_active_interfaces()

        def on_loaded():
            self.all_games = all_g
            self.installed_games = inst_g
            default_g = inst_g[0] if inst_g else (all_g[0] if all_g else None)
            if default_g:
                self.selected_game_obj = default_g
                self.active_game_dcs = get_datacenters_for_game(default_g)
                self.primary_dc = dict(self.active_game_dcs[0])
                self.selected_dc_ids = {self.primary_dc["dcId"]}
            self._update_matrix_title()
            self._render_drawer_cards()
            self._render_library_table()
            self._refresh_adapters_view()
            self._update_selected_game_labels()
            if ifs:
                a = ifs[0]
                self.append_log(f"[Network] Primary adapter: {a['name']} ({a['ip']} via {a['gateway'] or 'no GW'}).")
            self.run_reprobe_all(auto_apply=False, select_best=True)

        self.dispatch_ui(on_loaded)

    def _rescan_games_async(self):
        self.append_log("[Catalog] Rescanning drives for installed games...")
        def worker():
            inst = self.catalog.scan_installed_games()
            def done():
                self.installed_games = inst
                self._render_drawer_cards()
                self._render_library_table()
                self.append_log(f"[Catalog] Scan complete: {len(inst)} installed games found.")
            self.dispatch_ui(done)
        threading.Thread(target=worker, daemon=True).start()

    def select_game(self, game_obj, force_benchmark=False):
        if not game_obj:
            return
        old_slug = self._active_game_slug() if self.selected_game_obj else ""
        new_slug = (game_obj.get("slug") or "").lower()
        changed = (new_slug != old_slug)

        self.selected_game_obj = game_obj
        if not changed and not force_benchmark:
            self._update_selected_game_labels()
            self._render_drawer_cards()
            return

        # Load the exact server matrix corresponding to this game
        self.active_game_dcs = get_datacenters_for_game(game_obj)
        self.primary_dc = dict(self.active_game_dcs[0])
        self.selected_dc_ids = {self.primary_dc["dcId"]}
        self.backup_dcs = []
        self.ranked_routes = []
        self.ping_history.clear()
        self.loss_history.clear()
        self._last_loss = 0

        self._update_matrix_title()
        self._update_selected_game_labels()
        self._render_drawer_cards()
        self._refresh_hero_telemetry_display()
        self._render_routes_views()

        title = game_obj.get("title", "Game")
        self.append_log(f"[Game] Switched to {title} ({len(self.active_game_dcs)} servers) — running route benchmark...")
        self.run_reprobe_all(auto_apply=self.routes_active, select_best=True, force_restart=True)

    def _update_selected_game_labels(self):
        g = self.selected_game_obj
        if not g:
            return
        title = g.get("title", "Game")
        exe = g.get("exe", "")
        paths = self.catalog.resolve_game_executable_paths(g)
        self.rt_game_lbl.configure(text=f"{title}  ({exe})")
        if paths:
            self.rt_path_lbl.configure(text=f"Bound binary: {paths[0]}", fg=P["GREEN"])
        else:
            self.rt_path_lbl.configure(text=f"Binary not bound on disk ({exe}) — click Bind .exe for strict Firewall scoping", fg=P["AMBER"])
        self._update_banner_state()

    def set_continent_filter(self, cont_code):
        self.current_continent = cont_code
        self.rt_cont_var.set(cont_code)
        self._refresh_continent_pills()
        self._refresh_ranked_routes_only()

    def _refresh_ranked_routes_only(self):
        self.ranked_routes = self.net.rank_datacenters(self.selected_game_obj, continent_filter=self.current_continent)
        self._render_routes_views()

    def _render_routes_views(self):
        # Apply active sort for Route Tuner table
        sorted_rows = list(self.ranked_routes)
        pri_id = self.primary_dc.get("dcId") if self.primary_dc else None

        def key_fn(r):
            dc = r["dc"]
            col = self.sort_col
            if col == "min":
                v = r["min"]
                return v if v < 900 else (0.0 if self.sort_rev else 99999.0)
            if col == "avg":
                v = r["avg"]
                return v if v < 900 else (0.0 if self.sort_rev else 99999.0)
            if col == "jitter":
                return r["jitter"]
            if col == "quality":
                return r["quality"]
            if col == "region":
                return dc["region"].lower()
            if col == "code":
                return dc["code"]
            if col == "ip":
                return dc["ip"]
            if col == "subnet":
                return r["subnet_tag"]
            if col == "sel":
                return 0 if dc["dcId"] in self.selected_dc_ids else 1
            if col == "role":
                return 0 if dc["dcId"] == pri_id else (1 if dc["dcId"] in self.selected_dc_ids else 2)
            return r["min"]

        sorted_rows.sort(key=key_fn, reverse=self.sort_rev)

        for item in self.rt_tree.get_children():
            self.rt_tree.delete(item)

        backup_ids = {b["dcId"] for b in self.backup_dcs}
        for r in sorted_rows:
            dc = r["dc"]
            dc_id = dc["dcId"]
            sel = "●" if dc_id in self.selected_dc_ids else "○"
            role = "Primary" if dc_id == pri_id else ("Backup" if dc_id in backup_ids else "Standby")
            min_s = f"{r['min']:.1f} ms" if r["min"] < 900 else "--"
            avg_s = f"{r['avg']:.1f} ms" if r["avg"] < 900 else "--"
            jit_s = f"{r['jitter']:.1f}" if r["min"] < 900 else "--"
            qual_s = f"{r['quality']}%" if r["min"] < 900 else "--"
            self.rt_tree.insert("", "end", iid=str(dc_id), values=(sel, role, dc["code"], dc["region"], dc["ip"], r["subnet_tag"], min_s, avg_s, jit_s, qual_s))

        self._render_top_dc_table()
        self._draw_node_matrix()

    def _select_datacenter(self, dc_id):
        dcs = self.active_game_dcs or GLOBAL_DATACENTERS
        dc = next((d for d in dcs if d["dcId"] == dc_id), None)
        if not dc:
            return
        old_primary = dict(self.primary_dc) if self.primary_dc else None

        if self.multi_node_var.get():
            if dc_id in self.selected_dc_ids and len(self.selected_dc_ids) > 1:
                self.selected_dc_ids.discard(dc_id)
            else:
                self.selected_dc_ids.add(dc_id)
        else:
            self.selected_dc_ids = {dc_id}

        chosen = [d for d in dcs if d["dcId"] in self.selected_dc_ids]
        # Keep clicked node as primary when newly selected
        chosen.sort(key=lambda d: 0 if d["dcId"] == dc_id else 1)
        self.primary_dc = dict(chosen[0])
        self.backup_dcs = [dict(d) for d in chosen[1:3]]

        # Reset ping history immediately and seed cleanly from measured cache if available
        self.ping_history.clear()
        self.loss_history.clear()
        self._last_loss = 0
        cached = self.net.get_cached_ping(self.primary_dc["dcId"], game_slug=self._active_game_slug())
        if cached and cached.get("min", 999) < 900:
            self.ping_history.append(float(cached["min"]))
            self._last_loss = int(cached.get("loss", 0))
            self.loss_history.append(self._last_loss)
        self._refresh_hero_telemetry_display()
        self._render_routes_views()
        self._update_banner_state()
        self.append_log(f"[Route] Selected primary node: {self.primary_dc['region']} ({self.primary_dc['ip']}).")

        # Apply immediately if routes are active (or activate on click)
        use_hotswap = bool(
            self.routes_active
            and self.hotswap_var.get()
            and old_primary
            and old_primary.get("dcId") != self.primary_dc.get("dcId")
        )
        self.apply_selected_routes(hotswap_from=old_primary if use_hotswap else None)

    def apply_selected_routes(self, hotswap_from=None):
        g = self.selected_game_obj
        pri = dict(self.primary_dc)
        backups = list(self.backup_dcs)
        lock_reg = bool(self.region_lock_var.get())
        resolved_paths = self.catalog.resolve_game_executable_paths(g) if g else []

        self.routes_active = True
        self._update_rail_icons()
        self._update_banner_state()
        self._render_drawer_cards()

        def worker():
            if hotswap_from:
                self.net.execute_route_hotswap(hotswap_from, pri, g, backup_dcs=backups, resolved_exe_paths=resolved_paths, lock_region=lock_reg)
            else:
                self.net.apply_route(pri, backups, g, resolved_exe_paths=resolved_paths, lock_region=lock_reg)
            self.dispatch_ui(self._update_banner_state)

        threading.Thread(target=worker, daemon=True).start()

    def stop_all_routes(self):
        self.routes_active = False
        self._update_rail_icons()
        self._update_banner_state()
        self._render_drawer_cards()
        threading.Thread(target=self.net.clear_applied_routes, daemon=True).start()

    def run_reprobe_all(self, auto_apply=False, select_best=False, force_restart=False):
        if self._reprobing and not force_restart:
            return

        # Cancel any prior in-flight benchmark cleanly so rapid game switches never race
        self._reprobe_cancel.set()
        cancel_ev = threading.Event()
        self._reprobe_cancel = cancel_ev
        self._reprobe_gen += 1
        run_gen = self._reprobe_gen

        target_game = dict(self.selected_game_obj) if self.selected_game_obj else None
        g_title = target_game.get("title", "Game") if target_game else "Global"
        dcs = get_datacenters_for_game(target_game)
        total_dcs = len(dcs)

        self._reprobing = True
        self._reprobe_progress_text = f"Benchmarking {g_title} (0/{total_dcs})..."
        self.rt_reprobe_btn.set_enabled(False)
        self.rt_reprobe_lbl.configure(text=f"Probing 0/{total_dcs}...")
        self._render_top_dc_table()
        self._update_banner_state()

        def on_progress(done, total, dc, _res):
            if cancel_ev.is_set():
                return

            def ui_prog():
                if run_gen != self._reprobe_gen:
                    return
                self._reprobe_progress_text = f"Benchmarking {g_title} ({done}/{total}) · {dc['city']}"
                self.rt_reprobe_lbl.configure(text=f"Probing {done}/{total} · {dc['city']}")
                self.banner_sub_text = self._reprobe_progress_text
                self._redraw_banner()

            self.dispatch_ui(ui_prog)

        def worker():
            try:
                self.net.probe_all_datacenters(
                    game_obj=target_game,
                    count=3,
                    timeout=0.70,
                    progress_cb=on_progress,
                    cancel_event=cancel_ev,
                )
                if cancel_ev.is_set():
                    return
                ranked = self.net.rank_datacenters(target_game, continent_filter=self.current_continent)

                def finish():
                    if run_gen != self._reprobe_gen or cancel_ev.is_set():
                        return
                    self._reprobing = False
                    self._reprobe_progress_text = ""
                    self.rt_reprobe_btn.set_enabled(True)
                    self.rt_reprobe_lbl.configure(text=f"Benchmark complete ({total_dcs} servers)")
                    self.ranked_routes = ranked
                    # Pick fastest reachable server on game switch or when routes aren't active
                    if ranked and (select_best or not self.routes_active) and ranked[0]["min"] < 900:
                        best = ranked[0]["dc"]
                        self.primary_dc = dict(best)
                        self.selected_dc_ids = {best["dcId"]}
                        self.backup_dcs = [dict(x["dc"]) for x in ranked[1:3] if x["min"] < 900]
                        self.ping_history.clear()
                        self.loss_history.clear()
                        self.ping_history.append(float(ranked[0]["min"]))
                        self._last_loss = int(ranked[0].get("loss", 0))
                        self.loss_history.append(self._last_loss)
                    self._refresh_hero_telemetry_display()
                    self._render_routes_views()
                    self._update_banner_state()
                    best_ms = f"{ranked[0]['min']:.0f} ms" if (ranked and ranked[0]["min"] < 900) else "--"
                    self.append_log(f"[Benchmark] {g_title}: measured {total_dcs} servers. Best: {self.primary_dc['region']} ({best_ms}).")
                    if auto_apply:
                        self.apply_selected_routes()

                self.dispatch_ui(finish)
            except Exception as e:
                self.append_log(f"[Benchmark] Error: {e}")

                def on_err():
                    if run_gen == self._reprobe_gen:
                        self._reprobing = False
                        self._reprobe_progress_text = ""
                        self.rt_reprobe_btn.set_enabled(True)
                        self._update_banner_state()

                self.dispatch_ui(on_err)

        threading.Thread(target=worker, daemon=True, name=f"Reprobe-{run_gen}").start()

    def browse_exe_for_selected(self):
        if not self.selected_game_obj:
            self.browse_custom_game()
            return
        g = self.selected_game_obj
        chosen = filedialog.askopenfilename(
            parent=self.root,
            title=f"Select executable for {g.get('title', 'Game')}",
            filetypes=[("Executables (*.exe)", "*.exe"), ("All files", "*.*")],
        )
        if not chosen or not os.path.isfile(chosen):
            return
        chosen = os.path.normpath(chosen)
        exe = os.path.basename(chosen)
        g["installed_path"] = chosen
        g["exe"] = exe
        self.catalog.save_custom_game_path(g["slug"], g["title"], exe, chosen)
        if not any(x["slug"] == g["slug"] for x in self.installed_games):
            self.installed_games.insert(0, g)
        self._update_selected_game_labels()
        self._render_drawer_cards()
        self._render_library_table()
        if self.routes_active:
            self.apply_selected_routes()

    def browse_custom_game(self):
        chosen = filedialog.askopenfilename(
            parent=self.root,
            title="Bind Game Executable (.exe)",
            filetypes=[("Executables (*.exe)", "*.exe"), ("All files", "*.*")],
        )
        if not chosen or not os.path.isfile(chosen):
            return
        chosen = os.path.normpath(chosen)
        exe = os.path.basename(chosen)
        base = os.path.splitext(exe)[0]
        slug = re.sub(r"[^a-z0-9_]", "", base.lower().replace(" ", "_")) or "custom_game"
        matched = next((x for x in self.all_games if x.get("exe", "").lower() == exe.lower()), None)
        if matched:
            g = dict(matched)
        else:
            g = {
                "app_id": 0,
                "slug": slug,
                "title": base,
                "exe": exe,
                "extra_exes": [],
                "ports": "UDP/TCP Auto",
                "subnets": [],
                "preferred_dcs": [2129, 2131, 2133],
                "is_competitive": True,
            }
            self.all_games.append(g)
        g["installed_path"] = chosen
        g["install_source"] = "Custom"
        g["is_installed"] = True
        self.catalog.save_custom_game_path(g["slug"], g["title"], exe, chosen)
        self.installed_games = [g] + [x for x in self.installed_games if x["slug"] != g["slug"]]
        self.select_game(g)
        self._render_library_table()

    def launch_selected_game(self):
        if not self.selected_game_obj:
            return
        threading.Thread(target=self.catalog.launch_game, args=(self.selected_game_obj,), daemon=True).start()

    def _update_banner_state(self):
        g_title = self.selected_game_obj.get("title", "No game") if self.selected_game_obj else "No game"
        g_slug = self.selected_game_obj.get("slug", "") if self.selected_game_obj else ""
        dc_reg = self.primary_dc.get("region", "Datacenter")
        live_srv = self.net.last_game_match_server.get(g_slug)

        if self._reprobing:
            self.banner_title_text = f"Benchmarking {g_title} routes..."
            self.banner_sub_text = self._reprobe_progress_text or f"Probing {len(self.active_game_dcs)} game servers..."
            self._banner_action_label = "Launch Game" if self.routes_active else "Apply Route"
        elif self.routes_active:
            if live_srv:
                self.banner_title_text = f"{g_title} match live · {live_srv[0]}:{live_srv[1]}"
            else:
                self.banner_title_text = f"{g_title} routed via {dc_reg}"
            lock_txt = "Region lock ON" if self.region_lock_var.get() else "Region lock OFF"
            self.banner_sub_text = f"{lock_txt} · DSCP 46 active · {len(self.net.applied_routes)} kernel routes"
            self._banner_action_label = "Launch Game"
        else:
            self.banner_title_text = f"{g_title} ready · Target {dc_reg}"
            self.banner_sub_text = f"{len(self.active_game_dcs)} game servers mapped · click Apply Route to activate"
            self._banner_action_label = "Apply Route"

        state_lbl = "Active" if self.routes_active else "Standby"
        self.ov_metric_sub.configure(text=f"Active Route Latency · {g_title} → {dc_reg} ({state_lbl})")
        self._redraw_banner()

    # ------------------------------------------------------------------
    # LIVE TELEMETRY PROBER & MATCH WATCHER (LOW CPU, ZERO FAKE DATA)
    # ------------------------------------------------------------------
    def toggle_live_graph(self):
        self.live_graph_active = not self.live_graph_active
        if self.live_graph_active:
            self.ov_live_toggle.set_text("Live: On")
            self.ov_live_toggle.set_colors(P["BG_CARD"], P["BG_CARD_ACTIVE"], P["GREEN"])
            self._schedule_telemetry_tick(200)
        else:
            self.ov_live_toggle.set_text("Live: Off")
            self.ov_live_toggle.set_colors(P["BG_CARD"], P["BG_CARD_ACTIVE"], P["TEXT_MUTED"])
            if self._telemetry_after_id:
                try:
                    self.root.after_cancel(self._telemetry_after_id)
                except Exception:
                    pass
                self._telemetry_after_id = None
            self._draw_sparkline()

    def _schedule_telemetry_tick(self, delay_ms=1000):
        if self._closing or not self.live_graph_active:
            return
        if self._telemetry_after_id:
            try:
                self.root.after_cancel(self._telemetry_after_id)
            except Exception:
                pass
        self._telemetry_after_id = self.root.after(delay_ms, self._telemetry_tick)

    def _live_prober_worker(self):
        while not self._stop_event.is_set():
            if not self.live_graph_active or self._in_tray or self._reprobing:
                self._stop_event.wait(0.6)
                continue
            dc = dict(self.primary_dc) if self.primary_dc else None
            if dc:
                res = self.net.probe_datacenter_latency(dc, count=1, timeout=0.45)
                try:
                    self._telemetry_queue.put_nowait((dc["dcId"], res))
                except queue.Full:
                    try:
                        self._telemetry_queue.get_nowait()
                        self._telemetry_queue.put_nowait((dc["dcId"], res))
                    except Exception:
                        pass
            self._stop_event.wait(0.95)

    def _telemetry_tick(self):
        self._telemetry_after_id = None
        if self._closing or not self.live_graph_active:
            return

        pri_id = self.primary_dc.get("dcId") if self.primary_dc else None
        latest = None
        try:
            while True:
                dc_id, res = self._telemetry_queue.get_nowait()
                if dc_id == pri_id:
                    latest = res
        except queue.Empty:
            pass

        if latest is not None:
            self.loss_history.append(int(latest.get("loss", 0)))
            self._last_loss = int(round(sum(self.loss_history) / len(self.loss_history)))
            if latest.get("min", 999) < 900:
                self.ping_history.append(float(latest["min"]))

        self._refresh_hero_telemetry_display()
        self._schedule_telemetry_tick(1000)

    def _refresh_hero_telemetry_display(self):
        pts = list(self.ping_history)
        if pts:
            cur = pts[-1]
            avg = sum(pts) / len(pts)
            mn = min(pts)
            jit = (sum(abs(pts[i] - pts[i - 1]) for i in range(1, len(pts))) / max(1, len(pts) - 1)) if len(pts) > 1 else 0.0
            qual = compute_route_quality(avg, jit, self._last_loss)

            self.ov_hero_ping.configure(text=f"{cur:.1f} ms")
            self.ov_sub_stats.configure(text=f"Avg {avg:.1f} ms  ·  Min {mn:.1f} ms  ·  Jitter {jit:.1f} ms  ·  Loss {self._last_loss}%")
            bar_col = P["ACCENT"] if qual >= 55 else (P["AMBER"] if qual >= 30 else P["RED"])
            self.hero_bar.set_value(qual, f"{qual}%", "", fill_color=bar_col)
        else:
            self.ov_hero_ping.configure(text="-- ms")
            self.ov_sub_stats.configure(text="Probing primary gateway...")
            self.hero_bar.set_value(0, "--%", "")

        self._draw_sparkline()

    def _match_watcher_tick(self):
        self._match_after_id = None
        if self._closing:
            return
        g = self.selected_game_obj
        if g and self.routes_active and not self._in_tray:
            def bg():
                res = self.net.detect_live_match_server(g)
                if res.get("match_ip") and res.get("match_port"):
                    slug = g.get("slug", "")
                    srv = (res["match_ip"], res["match_port"])
                    if self.net.last_game_match_server.get(slug) != srv:
                        self.net.last_game_match_server[slug] = srv
                        self.append_log(f"[Match] Live server detected for {g['title']}: {srv[0]}:{srv[1]} ({res.get('source')}).")
                        if self.net.last_applied_gateway_ip:
                            self.net._inject_route(srv[0], "255.255.255.255", self.net.last_applied_gateway_ip, 1, self.net.last_applied_if_index)
                        self.dispatch_ui(self._update_banner_state)
            threading.Thread(target=bg, daemon=True).start()
        self._match_after_id = self.root.after(4500, self._match_watcher_tick)

    # ------------------------------------------------------------------
    # SYSTEM TRAY, TOOLTIPS & CLEAN SHUTDOWN
    # ------------------------------------------------------------------
    def _attach_tooltip(self, widget, text):
        tip_win = [None]

        def show(_):
            if tip_win[0]:
                return
            x = widget.winfo_rootx() + widget.winfo_width() + 8
            y = widget.winfo_rooty() + 8
            tw = tk.Toplevel(self.root)
            tw.overrideredirect(True)
            tw.attributes("-topmost", True)
            tw.configure(bg=P["BG_CARD_ACTIVE"])
            tk.Label(tw, text=text, bg=P["BG_CARD_ACTIVE"], fg=P["TEXT"], font=(FONT_FAMILY, 8, "bold"), padx=8, pady=4).pack()
            tw.geometry(f"+{x}+{y}")
            tip_win[0] = tw

        def hide(_):
            if tip_win[0]:
                try:
                    tip_win[0].destroy()
                except Exception:
                    pass
                tip_win[0] = None

        widget.bind("<Enter>", show)
        widget.bind("<Leave>", hide)

    def _init_tray(self):
        if not PYSTRAY_AVAILABLE:
            return
        try:
            img = generate_tray_icon()
            if not img:
                return
            menu = pystray.Menu(
                pystray.MenuItem("Open PulseGPN", lambda i, it: self.dispatch_ui(self.restore_from_tray), default=True),
                pystray.MenuItem("Stop Routes", lambda i, it: self.dispatch_ui(self.stop_all_routes)),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit", lambda i, it: self.dispatch_ui(self.exit_application)),
            )
            self.tray_icon = pystray.Icon("PulseGPN", img, f"{APP_NAME} {APP_VERSION}", menu)
            self.tray_icon.run_detached()
        except Exception:
            self.tray_icon = None

    def minimize_to_tray(self):
        if not self.tray_icon:
            return
        self._in_tray = True
        self.root.withdraw()
        self.append_log("[System] Minimized to system tray (live probing paused).")

    def restore_from_tray(self):
        self._in_tray = False
        self.root.deiconify()
        self.root.state("normal")
        self.root.lift()
        self.root.focus_force()

    def _on_close_request(self):
        # Only hide to tray if tray icon actually exists and routes are active; otherwise exit cleanly
        if self.tray_icon and self.routes_active:
            self.minimize_to_tray()
        else:
            self.exit_application()

    def exit_application(self):
        if self._closing:
            return
        self._closing = True
        self._stop_event.set()
        self._reprobe_cancel.set()

        for aid in (self._poll_after_id, self._telemetry_after_id, self._match_after_id):
            if aid:
                try:
                    self.root.after_cancel(aid)
                except Exception:
                    pass

        try:
            if self.routes_active:
                self.net.clear_applied_routes()
        except Exception:
            pass
        try:
            self.tweaks.reset_timer_resolution()
        except Exception:
            pass
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass
