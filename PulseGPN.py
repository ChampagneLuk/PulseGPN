#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PulseGPN entry point."""

import ctypes
import sys
import tkinter as tk

from pulsegpn import APP_NAME, APP_VERSION
from pulsegpn.app import PulseGpnApp
from pulsegpn.games import GameCatalogManager
from pulsegpn.network import NetworkEngine
from pulsegpn.tweaks import SystemTweaksManager


def _enable_dpi_awareness():
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PulseGPN.Desktop.2")
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _run_cli_test():
    from pulsegpn.config import get_datacenters_for_game

    net = NetworkEngine(print)
    cat = GameCatalogManager(print)
    tw = SystemTweaksManager(net, print)

    ifs = net.get_active_interfaces()
    print(f"[*] Active interfaces ({len(ifs)}): {[(i['name'], i['ip'], i['gateway'], i['speed_mbps'], i['if_index']) for i in ifs]}")

    games = cat.load_catalog()
    installed = cat.scan_installed_games()
    print(f"[*] Catalog loaded: {len(games)} total, {len(installed)} installed")

    for test_slug in ("fortnite", "cs2", "valorant"):
        g = next((x for x in games if x["slug"] == test_slug), None)
        if not g:
            continue
        dcs = get_datacenters_for_game(g)
        net.probe_all_datacenters(game_obj=g, count=1, timeout=0.50)
        ranked = net.rank_datacenters(g, continent_filter="NA")
        top3 = [(r["dc"]["code"], r["dc"]["city"], r["dc"]["ip"], r["min"], r["quality"]) for r in ranked[:3]]
        print(f"[*] {g['title']} ({len(dcs)} servers) Top 3 NA: {top3}")

    fn_game = next((g for g in games if g["slug"] == "fortnite"), games[0])
    states = tw.read_current_states(game_exe=fn_game["exe"])
    print(f"[*] Live tweaks state keys ({len(states)}): {states}")
    finest, coarsest, cur = tw.query_timer_resolution()
    print(f"[*] Timer resolution: current={cur:.3f}ms (range {finest:.3f}..{coarsest:.3f}ms)")
    print("[*] CLI verification passed.")


def main():
    if "--cli-test" in sys.argv:
        _run_cli_test()
        return

    _enable_dpi_awareness()
    root = tk.Tk()
    app = PulseGpnApp(root)

    # Optional visual verification hook: capture rendered UI to PNG and exit cleanly
    if "--capture" in sys.argv:
        idx = sys.argv.index("--capture")
        out_path = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else "capture.png"
        target_page = None
        if "--page" in sys.argv:
            pidx = sys.argv.index("--page")
            if pidx + 1 < len(sys.argv):
                target_page = sys.argv[pidx + 1]

        def do_capture():
            try:
                from PIL import ImageGrab
                if target_page:
                    app.switch_page(target_page)
                    root.update()
                root.update()
                x = root.winfo_rootx()
                y = root.winfo_rooty()
                w = root.winfo_width()
                h = root.winfo_height()
                img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
                img.save(out_path)
            finally:
                app.exit_application()

        root.after(2600, do_capture)

    root.mainloop()


if __name__ == "__main__":
    main()
