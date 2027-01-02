# -*- coding: utf-8 -*-
"""Game database, multi-drive scanner, executable resolver, launcher, and explicit repair tools."""

import ctypes
import json
import os
import re
import shutil
import sqlite3
import string
import subprocess
import time
import winreg

import psutil

from .config import KNOWN_GAME_PROFILES, RUNTIME_PATHS, get_user_db_path, resolve_catalog_db_path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

NON_GAME_PROCESS_EXCLUSIONS = {
    "antigravity.exe",
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "opera.exe",
    "brave.exe",
    "steam.exe",
    "steamwebhelper.exe",
    "epicgameslauncher.exe",
    "epicwebhelper.exe",
    "riotclientservices.exe",
    "riotclientux.exe",
    "riotclientuxrender.exe",
    "spotify.exe",
    "discord.exe",
    "onedrive.exe",
    "code.exe",
    "obs64.exe",
    "explorer.exe",
    "powershell.exe",
    "python.exe",
    "pythonw.exe",
    "notepad.exe",
    "whatsapp.exe",
    "telegram.exe",
    "itunes.exe",
    "vmware.exe",
    "vmware-tray.exe",
}


def _mounted_fixed_drives():
    try:
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        drives = []
        for i in range(26):
            if bitmask & (1 << i):
                root = f"{string.ascii_uppercase[i]}:\\"
                dtype = ctypes.windll.kernel32.GetDriveTypeW(root)
                if dtype == 3:  # DRIVE_FIXED
                    drives.append(root)
        return drives or ["C:\\"]
    except Exception:
        return ["C:\\"]


class GameCatalogManager:
    """Manages verified game profiles, optional storage.db catalog, custom paths, and PC scanning."""

    def __init__(self, log_cb):
        self.log = log_cb
        self.all_games = []
        self.installed_games = []
        self.exe_to_game_map = {}
        self.custom_game_paths = {}
        self.load_custom_game_paths()

    def _connect_user_db(self):
        return sqlite3.connect(get_user_db_path())

    def _ensure_tables(self):
        with self._connect_user_db() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS custom_game_paths (
                    slug TEXT PRIMARY KEY,
                    title TEXT,
                    exe TEXT,
                    full_path TEXT,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_preferences (
                    pref_key TEXT PRIMARY KEY,
                    pref_value TEXT,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def save_preference(self, key, value):
        try:
            self._ensure_tables()
            with self._connect_user_db() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO user_preferences (pref_key, pref_value, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)",
                    (str(key), str(value)),
                )
        except Exception:
            pass

    def load_preference(self, key, default=None):
        try:
            self._ensure_tables()
            with self._connect_user_db() as conn:
                row = conn.execute("SELECT pref_value FROM user_preferences WHERE pref_key=?", (str(key),)).fetchone()
                if row and row[0] is not None:
                    return row[0]
        except Exception:
            pass
        return default

    def save_custom_game_path(self, slug, title, exe, full_path):
        try:
            self._ensure_tables()
            with self._connect_user_db() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO custom_game_paths (slug, title, exe, full_path, updated_at) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
                    (slug, title, exe, full_path),
                )
            self.custom_game_paths[slug] = {"title": title, "exe": exe, "full_path": full_path}
            self.log(f"[Catalog] Saved custom binary for '{title}': {full_path}")
        except Exception as e:
            self.log(f"[Catalog] Failed saving custom path: {e}")

    def load_custom_game_paths(self):
        loaded = {}
        try:
            self._ensure_tables()
            with self._connect_user_db() as conn:
                for slug, title, exe, fp in conn.execute("SELECT slug, title, exe, full_path FROM custom_game_paths"):
                    if fp and os.path.isfile(fp):
                        loaded[slug] = {"title": title, "exe": exe, "full_path": fp}
        except Exception:
            pass
        self.custom_game_paths = loaded
        return loaded

    def load_catalog(self):
        games = []
        seen_slugs = set()
        self.exe_to_game_map.clear()

        for slug, prof in KNOWN_GAME_PROFILES.items():
            g = {
                "app_id": 0,
                "slug": slug,
                "title": prof["title"],
                "exe": prof["exe"],
                "extra_exes": list(prof.get("extra_exes", [])),
                "ports": prof["ports"],
                "subnets": list(prof.get("subnets", [])),
                "preferred_dcs": list(prof.get("preferred_dcs", [])),
                "is_competitive": True,
            }
            games.append(g)
            seen_slugs.add(slug)
            self.exe_to_game_map[prof["exe"].lower()] = g
            for ex in g["extra_exes"]:
                self.exe_to_game_map[ex.lower()] = g

        # Optional catalog enrichment from local storage.db (no hardcoded fake speedtest values)
        db_path = resolve_catalog_db_path()
        if db_path:
            try:
                conn = sqlite3.connect(db_path)
                for app_id, rpath in conn.execute("SELECT app_id, remote_path FROM icons ORDER BY app_id"):
                    fname = (rpath or "").split("/")[-1].replace(".png", "")
                    clean = re.sub(r"(_\d+(_\d+)?|_64x)$", "", fname).strip()
                    if not clean or re.match(r"^[0-9a-f]{32}$", clean) or clean in seen_slugs:
                        continue
                    seen_slugs.add(clean)
                    title = clean.replace("_", " ").title()
                    exe_guess = f"{clean.replace('_', '')}.exe"
                    g = {
                        "app_id": app_id,
                        "slug": clean,
                        "title": title,
                        "exe": exe_guess,
                        "extra_exes": [],
                        "ports": "UDP/TCP Auto",
                        "subnets": [],
                        "preferred_dcs": [],
                        "is_competitive": False,
                    }
                    games.append(g)
                    self.exe_to_game_map.setdefault(exe_guess.lower(), g)
                conn.close()
            except Exception as e:
                self.log(f"[Catalog] Optional storage.db read note: {e}")

        self.all_games = games
        return games

    def find_primary_executable_in_dir(self, install_dir, slug=None, default_exe=None):
        if not install_dir or not os.path.exists(install_dir):
            return None
        if os.path.isfile(install_dir) and install_dir.lower().endswith(".exe"):
            return os.path.normpath(install_dir)

        candidates = []
        if slug and slug in KNOWN_GAME_PROFILES:
            candidates.append(KNOWN_GAME_PROFILES[slug]["exe"].lower())
        if default_exe:
            candidates.append(default_exe.lower())

        found_matches = []
        all_exes = []
        skip_words = ("unins", "crash", "reporter", "helper", "update", "setup", "redist", "vcredist", "dxsetup")
        try:
            for root, dirs, files in os.walk(install_dir):
                rel = os.path.relpath(root, install_dir)
                if rel != "." and rel.count(os.sep) >= 4:
                    dirs.clear()
                    continue
                for f in files:
                    if not f.lower().endswith(".exe"):
                        continue
                    full_p = os.path.normpath(os.path.join(root, f))
                    all_exes.append(full_p)
                    if f.lower() in candidates:
                        found_matches.append(full_p)
        except Exception:
            pass

        if found_matches:
            pref = [m for m in found_matches if any(k in m.lower() for k in ("win64", "x64", "shipping"))]
            return pref[0] if pref else found_matches[0]

        filtered = [e for e in all_exes if not any(w in os.path.basename(e).lower() for w in skip_words)]
        if filtered:
            pref = [m for m in filtered if any(k in m.lower() for k in ("win64", "x64", "shipping"))]
            return pref[0] if pref else filtered[0]
        return all_exes[0] if all_exes else None

    def resolve_game_executable_paths(self, game_obj):
        """Returns ONLY verified existing absolute executable paths on disk."""
        if not game_obj:
            return []
        resolved = []
        slug = game_obj.get("slug", "")
        primary_exe = game_obj.get("exe", "")
        target_names = {e.lower() for e in ([primary_exe] + list(game_obj.get("extra_exes", []))) if e}

        def add_path(p):
            if p and os.path.isfile(p):
                norm = os.path.normpath(p)
                if norm not in resolved:
                    resolved.append(norm)

        if slug in self.custom_game_paths:
            add_path(self.custom_game_paths[slug].get("full_path"))

        inst_p = game_obj.get("installed_path")
        if inst_p:
            if os.path.isfile(inst_p):
                add_path(inst_p)
            elif os.path.isdir(inst_p):
                add_path(self.find_primary_executable_in_dir(inst_p, slug=slug, default_exe=primary_exe))

        for p in psutil.process_iter(["name", "exe"]):
            try:
                if (p.info.get("name") or "").lower() in target_names:
                    add_path(p.info.get("exe"))
            except Exception:
                pass

        for drv in _mounted_fixed_drives():
            for rel in (
                r"Program Files\Epic Games\Fortnite\FortniteGame\Binaries\Win64\FortniteClient-Win64-Shipping.exe",
                r"Epic Games\Fortnite\FortniteGame\Binaries\Win64\FortniteClient-Win64-Shipping.exe",
                r"Riot Games\VALORANT\live\ShooterGame\Binaries\Win64\VALORANT-Win64-Shipping.exe",
                r"Riot Games\League of Legends\League of Legends.exe",
                r"Program Files\Epic Games\RocketLeague\Binaries\Win64\RocketLeague.exe",
            ):
                cand = os.path.join(drv, rel)
                if os.path.basename(cand).lower() in target_names:
                    add_path(cand)

        for name in target_names:
            add_path(shutil.which(name))

        return resolved

    def scan_installed_games(self):
        detected = []
        seen_keys = set()

        def add_g(g, path, source, running=False):
            slug = (g.get("slug") or "").lower()
            exe_k = (g.get("exe") or "").lower()
            title_k = re.sub(r"[^a-z0-9]", "", (g.get("title") or "").lower())
            dedup_keys = {k for k in (f"s:{slug}", f"t:{title_k}") if len(k) > 2}
            if exe_k and exe_k not in ("game.exe", "launcher.exe", "client.exe"):
                dedup_keys.add(f"e:{exe_k}")

            if dedup_keys & seen_keys:
                if running:
                    for item in detected:
                        it_t = re.sub(r"[^a-z0-9]", "", (item.get("title") or "").lower())
                        if item.get("slug") == slug or it_t == title_k or (exe_k and item.get("exe", "").lower() == exe_k):
                            item["is_running"] = True
                            if path and os.path.isfile(path):
                                item["installed_path"] = path
                return
            seen_keys.update(dedup_keys)
            copy = dict(g)
            copy["installed_path"] = path
            copy["install_source"] = source
            copy["is_running"] = running
            copy["is_installed"] = True
            detected.append(copy)

        # 0. Custom persisted paths first
        for slug, cinfo in self.custom_game_paths.items():
            matched = next((x for x in self.all_games if x["slug"] == slug), None)
            if not matched:
                matched = {
                    "app_id": 0,
                    "slug": slug,
                    "title": cinfo["title"],
                    "exe": cinfo["exe"],
                    "extra_exes": [],
                    "ports": "UDP/TCP Auto",
                    "subnets": [],
                    "preferred_dcs": [2129, 2131, 2133],
                    "is_competitive": True,
                }
            add_g(matched, cinfo["full_path"], "Custom")

        # 1. Running processes (skip browsers, launchers, editors, chat/media apps)
        for p in psutil.process_iter(["name", "exe"]):
            try:
                nm = (p.info.get("name") or "").lower()
                if nm in NON_GAME_PROCESS_EXCLUSIONS:
                    continue
                if nm in self.exe_to_game_map:
                    cand = self.exe_to_game_map[nm]
                    if cand.get("is_competitive") or cand.get("slug") in self.custom_game_paths:
                        add_g(cand, p.info.get("exe") or "", "Running", running=True)
            except Exception:
                pass

        # 2. Steam libraries across fixed drives
        steam_libs = []
        for drv in _mounted_fixed_drives():
            for vdf in (
                os.path.join(drv, r"Program Files\steam\steamapps\libraryfolders.vdf"),
                os.path.join(drv, r"Program Files (x86)\Steam\steamapps\libraryfolders.vdf"),
                os.path.join(drv, r"SteamLibrary\steamapps\libraryfolders.vdf"),
            ):
                if os.path.isfile(vdf):
                    try:
                        txt = open(vdf, "r", encoding="utf-8", errors="ignore").read()
                        for raw_p in re.findall(r'"path"\s+"([^"]+)"', txt):
                            p_norm = raw_p.replace("\\\\", "\\")
                            if os.path.isdir(p_norm) and p_norm not in steam_libs:
                                steam_libs.append(p_norm)
                    except Exception:
                        pass

        clean_map = {}
        for g in self.all_games:
            clean_map[re.sub(r"[^a-z0-9]", "", g["title"].lower())] = g
            clean_map[re.sub(r"[^a-z0-9]", "", g["slug"].lower())] = g

        for lib in steam_libs:
            apps_dir = os.path.join(lib, "steamapps")
            if not os.path.isdir(apps_dir):
                continue
            for item in os.listdir(apps_dir):
                if not (item.startswith("appmanifest_") and item.endswith(".acf")):
                    continue
                try:
                    txt = open(os.path.join(apps_dir, item), "r", encoding="utf-8", errors="ignore").read()
                    m_name = re.search(r'"name"\s+"([^"]+)"', txt)
                    m_dir = re.search(r'"installdir"\s+"([^"]+)"', txt)
                    m_aid = re.search(r'"appid"\s+"(\d+)"', txt)
                    if not (m_name and m_dir):
                        continue
                    clean_n = re.sub(r"[^a-z0-9]", "", m_name.group(1).lower())
                    matched = clean_map.get(clean_n)
                    if not matched:
                        for k, v in clean_map.items():
                            if len(k) >= 4 and (k in clean_n or clean_n in k):
                                matched = v
                                break
                    if matched:
                        full_dir = os.path.join(apps_dir, "common", m_dir.group(1))
                        real_exe = self.find_primary_executable_in_dir(full_dir, slug=matched["slug"], default_exe=matched["exe"])
                        g_copy = dict(matched)
                        if m_aid:
                            g_copy["steam_appid"] = int(m_aid.group(1))
                        if real_exe:
                            g_copy["exe"] = os.path.basename(real_exe)
                        add_g(g_copy, real_exe or full_dir, "Steam")
                except Exception:
                    pass

        # 3. Epic & Riot standard directories across fixed drives
        for drv in _mounted_fixed_drives():
            for rel, slug, src in (
                (r"Program Files\Epic Games\Fortnite\FortniteGame\Binaries\Win64\FortniteClient-Win64-Shipping.exe", "fortnite", "Epic Games"),
                (r"Epic Games\Fortnite\FortniteGame\Binaries\Win64\FortniteClient-Win64-Shipping.exe", "fortnite", "Epic Games"),
                (r"Program Files\Epic Games\RocketLeague\Binaries\Win64\RocketLeague.exe", "rocketleague", "Epic Games"),
                (r"Riot Games\VALORANT\live\ShooterGame\Binaries\Win64\VALORANT-Win64-Shipping.exe", "valorant", "Riot"),
                (r"Riot Games\League of Legends\League of Legends.exe", "lol", "Riot"),
            ):
                cand = os.path.join(drv, rel)
                if os.path.isfile(cand):
                    g = next((x for x in self.all_games if x["slug"] == slug), None)
                    if g:
                        add_g(g, cand, src)

        # 4. Windows Registry Uninstall keys
        for root_h, sub_p in (
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        ):
            try:
                with winreg.OpenKey(root_h, sub_p) as k:
                    for i in range(winreg.QueryInfoKey(k)[0]):
                        try:
                            with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sk:
                                dn = ""
                                loc = ""
                                try:
                                    dn = str(winreg.QueryValueEx(sk, "DisplayName")[0])
                                except Exception:
                                    pass
                                try:
                                    loc = str(winreg.QueryValueEx(sk, "InstallLocation")[0])
                                except Exception:
                                    pass
                                if dn:
                                    dn_clean = re.sub(r"[^a-z0-9]", "", dn.lower())
                                    if len(dn_clean) >= 4 and dn_clean in clean_map:
                                        matched = clean_map[dn_clean]
                                        if (matched.get("exe") or "").lower() not in NON_GAME_PROCESS_EXCLUSIONS and matched.get("is_competitive"):
                                            add_g(matched, loc, "Registry")
                        except Exception:
                            pass
            except Exception:
                pass

        detected.sort(key=lambda x: (0 if x.get("is_running") else 1, 0 if x.get("is_competitive") else 1, x.get("title", "").lower()))
        self.installed_games = detected
        return detected

    def launch_game(self, game_obj):
        if not game_obj:
            return False
        slug = (game_obj.get("slug") or "").lower()
        if slug == "fortnite":
            try:
                os.startfile(RUNTIME_PATHS["FORTNITE_EPIC_LAUNCH_URI"])
                self.log("[Launcher] Launched Fortnite via Epic Games URI.")
                return True
            except Exception as e:
                self.log(f"[Launcher] Epic URI error: {e}")

        steam_aid = game_obj.get("steam_appid")
        if game_obj.get("install_source") == "Steam" and steam_aid:
            try:
                os.startfile(f"steam://rungameid/{steam_aid}")
                self.log(f"[Launcher] Launched {game_obj.get('title')} via Steam ({steam_aid}).")
                return True
            except Exception:
                pass

        paths = self.resolve_game_executable_paths(game_obj)
        if paths:
            exe = paths[0]
            try:
                subprocess.Popen([exe], cwd=os.path.dirname(exe))
                self.log(f"[Launcher] Launched {exe}")
                return True
            except Exception as e:
                self.log(f"[Launcher] Direct spawn error: {e}")
        else:
            self.log(f"[Launcher] Executable not found for '{game_obj.get('title')}'. Bind the .exe first.")
        return False

    def repair_fortnite_egl_backend(self):
        """Explicit on-demand repair for EGLv2 colliding LEGO addon entry in installations.jsonl."""
        broken_art = RUNTIME_PATHS["FORTNITE_BROKEN_ADDON_ARTIFACT_ID"]
        broken_inst = RUNTIME_PATHS["FORTNITE_BROKEN_ADDON_INSTALL_ID"]
        jsonl_paths = [RUNTIME_PATHS["EGLV2_INSTALLATIONS_JSONL"], RUNTIME_PATHS["EGLV2_INSTALLATIONS_PREV"]]
        actions = []

        for jp in jsonl_paths:
            if not os.path.isfile(jp):
                continue
            try:
                with open(jp, "r", encoding="utf-8", errors="ignore") as f:
                    lines = [ln.strip() for ln in f.read().splitlines() if ln.strip()]
                changed = False
                header_obj = None
                kept = []
                for ln in lines:
                    try:
                        obj = json.loads(ln)
                    except Exception:
                        continue
                    if "version" in obj and "installationId" not in obj:
                        header_obj = obj
                        continue
                    if obj.get("artifactId") == broken_art or obj.get("installationId") == broken_inst:
                        changed = True
                        continue
                    kept.append(obj)
                if changed:
                    if header_obj is None:
                        header_obj = {"version": 1, "entries": len(kept)}
                    else:
                        header_obj["entries"] = len(kept)
                    out = [json.dumps(header_obj, separators=(",", ":"))] + [json.dumps(r, separators=(",", ":")) for r in kept]
                    with open(jp, "w", encoding="utf-8") as f:
                        f.write("\n".join(out) + "\n")
                    actions.append(os.path.basename(jp))
            except Exception as e:
                self.log(f"[FortniteRepair] Warning in {jp}: {e}")

        addon_manifest = RUNTIME_PATHS["FORTNITE_EGSTORE_ADDON_MANIFEST"]
        if os.path.isfile(addon_manifest):
            try:
                bak = addon_manifest + ".addon_bak"
                if os.path.exists(bak):
                    os.remove(bak)
                os.replace(addon_manifest, bak)
                actions.append("archived colliding .egstore manifest")
            except Exception:
                pass

        if actions:
            self.log(f"[FortniteRepair] Repaired: {', '.join(actions)}. Restart Epic Games Launcher if open.")
        else:
            self.log("[FortniteRepair] No colliding EGLv2 addon entries detected.")
        return actions
