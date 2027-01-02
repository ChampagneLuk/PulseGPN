# -*- coding: utf-8 -*-
"""Network probing, active adapter resolution, routing table, firewall lock, and DNS benchmarking."""

import ctypes
from ctypes import wintypes
import ipaddress
import os
import re
import socket
import struct
import subprocess
import threading
import time
import winreg
from concurrent.futures import ThreadPoolExecutor

import psutil

from .config import (
    DNS_SERVERS,
    FORTNITE_QOS_DATACENTERS,
    GLOBAL_DATACENTERS,
    RUNTIME_PATHS,
    get_datacenters_for_game,
)

IPPROTO_IP = 0
IP_TOS = 3
DSCP_EF_TOS = RUNTIME_PATHS["DSCP_EF_TOS_BYTE"]
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class IP_OPTION_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("Ttl", ctypes.c_ubyte),
        ("Tos", ctypes.c_ubyte),
        ("Flags", ctypes.c_ubyte),
        ("OptionsSize", ctypes.c_ubyte),
        ("OptionsData", ctypes.c_void_p),
    ]


class ICMP_ECHO_REPLY(ctypes.Structure):
    _fields_ = [
        ("Address", wintypes.DWORD),
        ("Status", wintypes.ULONG),
        ("RoundTripTime", wintypes.ULONG),
        ("DataSize", wintypes.USHORT),
        ("Reserved", wintypes.USHORT),
        ("Data", ctypes.c_void_p),
        ("Options", IP_OPTION_INFORMATION),
    ]


class MIB_TCPROW(ctypes.Structure):
    _fields_ = [
        ("dwState", ctypes.c_ulong),
        ("dwLocalAddr", ctypes.c_ulong),
        ("dwLocalPort", ctypes.c_ulong),
        ("dwRemoteAddr", ctypes.c_ulong),
        ("dwRemotePort", ctypes.c_ulong),
    ]


class NativeIcmpProber:
    """Win32 IPHLPAPI ICMP Echo prober with DSCP 46 TOS marking."""

    def __init__(self):
        try:
            self.iphlpapi = ctypes.WinDLL("iphlpapi")
            self.iphlpapi.IcmpCreateFile.restype = wintypes.HANDLE
            self.iphlpapi.IcmpCloseHandle.argtypes = [wintypes.HANDLE]
            self.iphlpapi.IcmpSendEcho.argtypes = [
                wintypes.HANDLE,
                wintypes.DWORD,
                ctypes.c_void_p,
                wintypes.WORD,
                ctypes.POINTER(IP_OPTION_INFORMATION),
                ctypes.c_void_p,
                wintypes.DWORD,
                wintypes.DWORD,
            ]
            self.iphlpapi.IcmpSendEcho.restype = wintypes.DWORD
            self.available = True
        except Exception:
            self.available = False

    def ping_ip(self, ip_str, count=2, timeout_ms=450):
        if not self.available or not ip_str:
            return []
        try:
            dest_addr = struct.unpack("<I", socket.inet_aton(ip_str))[0]
        except Exception:
            return []

        handle = self.iphlpapi.IcmpCreateFile()
        if not handle or handle == wintypes.HANDLE(-1).value:
            return []

        rtts = []
        payload = b"PULSEGPN_ICMP_PROBE"
        reply_size = ctypes.sizeof(ICMP_ECHO_REPLY) + len(payload) + 32
        reply_buf = ctypes.create_string_buffer(reply_size)
        opts = IP_OPTION_INFORMATION(64, DSCP_EF_TOS, 0, 0, None)

        try:
            for i in range(count):
                if i > 0:
                    time.sleep(0.025)
                res = self.iphlpapi.IcmpSendEcho(
                    handle,
                    dest_addr,
                    payload,
                    len(payload),
                    ctypes.byref(opts),
                    reply_buf,
                    reply_size,
                    int(timeout_ms),
                )
                if res > 0:
                    rep = ICMP_ECHO_REPLY.from_buffer(reply_buf)
                    if rep.Status == 0 and rep.RoundTripTime < 900:
                        rtts.append(float(rep.RoundTripTime))
        finally:
            try:
                self.iphlpapi.IcmpCloseHandle(handle)
            except Exception:
                pass
        return rtts


def compute_route_quality(avg_ms, jitter_ms, loss_pct):
    """Returns a genuine 0..100 route quality score derived from measured ping, jitter, and loss."""
    if avg_ms is None or avg_ms >= 900 or loss_pct >= 100:
        return 0
    latency_penalty = max(0.0, (avg_ms - 12.0) * 0.45)
    jitter_penalty = max(0.0, jitter_ms * 1.5)
    loss_penalty = max(0.0, loss_pct * 0.9)
    score = 100.0 - latency_penalty - jitter_penalty - loss_penalty
    return max(5, min(100, int(round(score))))


class NetworkEngine:
    """Handles active NIC discovery, datacenter probing, kernel routing, firewall isolation, and DNS."""

    def __init__(self, log_cb):
        self.log = log_cb
        self.icmp_prober = NativeIcmpProber()
        self.applied_routes = set()
        self.cached_dc_pings = {}
        self._ping_lock = threading.Lock()
        self._route_lock = threading.Lock()
        self.last_applied_gateway_ip = None
        self.last_applied_if_index = None
        self.last_game_match_server = {}

    def get_active_interfaces(self):
        """
        Discovers truly UP physical/active IPv4 interfaces by joining:
          - psutil.net_if_stats() / psutil.net_if_addrs() (live link state & speed)
          - route print -4 (real default gateway & route metric)
          - netsh interface ipv4 show interfaces (real interface index)
          - Tcpip\\Parameters\\Interfaces registry (matching GUID & configured DNS)
        """
        default_routes = {}
        try:
            out_r = subprocess.check_output(
                ["route", "print", "-4"],
                text=True,
                errors="ignore",
                creationflags=NO_WINDOW,
            )
            for line in out_r.splitlines():
                m = re.match(r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+([0-9.]+)\s+([0-9.]+)\s+(\d+)", line)
                if m:
                    gw_ip, loc_ip, metric = m.group(1), m.group(2), int(m.group(3))
                    if loc_ip not in default_routes or metric < default_routes[loc_ip]["route_metric"]:
                        default_routes[loc_ip] = {"gw": gw_ip, "route_metric": metric}
        except Exception:
            pass

        if_index_by_name = {}
        try:
            out_if = subprocess.check_output(
                ["netsh", "interface", "ipv4", "show", "interfaces"],
                text=True,
                errors="ignore",
                creationflags=NO_WINDOW,
            )
            for line in out_if.splitlines():
                m = re.match(r"^\s*(\d+)\s+(\d+)\s+(\d+)\s+(connected|disconnected)\s+(.+)$", line.strip(), re.I)
                if m:
                    if_index_by_name[m.group(5).strip().lower()] = {
                        "if_index": int(m.group(1)),
                        "if_metric": int(m.group(2)),
                        "mtu": int(m.group(3)),
                    }
        except Exception:
            pass

        reg_by_ip = {}
        try:
            base = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as k:
                idx = 0
                while True:
                    try:
                        guid = winreg.EnumKey(k, idx)
                        idx += 1
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(k, guid) as ks:
                            vals = {}
                            j = 0
                            while True:
                                try:
                                    n, v, _ = winreg.EnumValue(ks, j)
                                    vals[n] = v
                                    j += 1
                                except OSError:
                                    break
                            for ip_key in ("DhcpIPAddress", "IPAddress"):
                                raw = vals.get(ip_key)
                                ips = raw if isinstance(raw, list) else ([raw] if raw else [])
                                for ip in ips:
                                    if ip and ip not in ("0.0.0.0", "127.0.0.1"):
                                        reg_by_ip[str(ip)] = {
                                            "guid": guid,
                                            "dns": str(vals.get("NameServer") or vals.get("DhcpNameServer") or ""),
                                            "metered": int(vals.get("DhcpIsMeteredDetected", 0) or 0),
                                        }
                    except Exception:
                        pass
        except Exception:
            pass

        stats = psutil.net_if_stats()
        addrs = psutil.net_if_addrs()
        interfaces = []

        for if_name, st in stats.items():
            if not st.isup:
                continue
            low = if_name.lower()
            if "loopback" in low or "vethernet" in low or "vmware" in low:
                continue
            ipv4_addr = None
            for addr in addrs.get(if_name, []):
                if addr.family == socket.AF_INET and addr.address and not addr.address.startswith("127.") and not addr.address.startswith("169.254."):
                    ipv4_addr = addr.address
                    break
            if not ipv4_addr:
                continue

            dr = default_routes.get(ipv4_addr, {})
            netsh_info = if_index_by_name.get(low, {})
            reg_info = reg_by_ip.get(ipv4_addr, {})

            interfaces.append({
                "name": if_name,
                "guid": reg_info.get("guid", ""),
                "ip": ipv4_addr,
                "gateway": dr.get("gw", ""),
                "dns": reg_info.get("dns", ""),
                "speed_mbps": int(st.speed or 0),
                "mtu": int(netsh_info.get("mtu", st.mtu or 1500)),
                "metric": int(dr.get("route_metric", netsh_info.get("if_metric", 0))),
                "if_index": int(netsh_info.get("if_index", 0)),
                "has_default_gw": bool(dr.get("gw")),
            })

        # Sort: adapters with an active default gateway first, then lowest metric
        interfaces.sort(key=lambda x: (0 if x["has_default_gw"] else 1, x["metric"] if x["metric"] > 0 else 9999))
        return interfaces

    def probe_datacenter_latency(self, dc, local_ip=None, count=2, timeout=0.45):
        probe_host = dc.get("probe_host") or dc["ip"]
        try:
            target_ip = socket.gethostbyname(probe_host)
        except Exception:
            target_ip = dc["ip"]

        rtts = self.icmp_prober.ping_ip(target_ip, count=count, timeout_ms=int(timeout * 1000))

        if not rtts:
            port = int(dc.get("port", 443))
            tcp_port = 443 if port == 22222 else port
            for _ in range(count):
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(timeout)
                try:
                    s.setsockopt(IPPROTO_IP, IP_TOS, DSCP_EF_TOS)
                    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                except Exception:
                    pass
                if local_ip and local_ip != "0.0.0.0":
                    try:
                        s.bind((local_ip, 0))
                    except Exception:
                        pass
                t0 = time.perf_counter()
                try:
                    s.connect((target_ip, tcp_port))
                    rtts.append((time.perf_counter() - t0) * 1000.0)
                except OSError as se:
                    code = getattr(se, "winerror", None) or getattr(se, "errno", None)
                    if code in (10061, 111):
                        rtts.append((time.perf_counter() - t0) * 1000.0)
                finally:
                    try:
                        s.close()
                    except Exception:
                        pass

        if not rtts:
            return {"ip": target_ip, "min": 999.0, "avg": 999.0, "max": 999.0, "jitter": 0.0, "loss": 100, "quality": 0}

        min_p = min(rtts)
        avg_p = sum(rtts) / len(rtts)
        max_p = max(rtts)
        jitter = sum(abs(rtts[i] - rtts[i - 1]) for i in range(1, len(rtts))) / max(1, len(rtts) - 1) if len(rtts) > 1 else 0.0
        loss = int(round(((count - len(rtts)) / count) * 100))
        return {
            "ip": target_ip,
            "min": round(min_p, 1),
            "avg": round(avg_p, 1),
            "max": round(max_p, 1),
            "jitter": round(jitter, 1),
            "loss": loss,
            "quality": compute_route_quality(avg_p, jitter, loss),
        }

    def probe_all_datacenters(self, game_obj=None, count=3, timeout=0.70, progress_cb=None, cancel_event=None):
        dcs = get_datacenters_for_game(game_obj)
        game_slug = (game_obj.get("slug") or "global").lower() if game_obj else "global"
        total = len(dcs)
        done = [0]
        lock = threading.Lock()

        # Clear stale ping cache entries for this game so every benchmark reflects fresh measurements
        with self._ping_lock:
            for k in [k for k in self.cached_dc_pings if isinstance(k, tuple) and k[0] == game_slug]:
                del self.cached_dc_pings[k]

        def _worker(dc):
            if cancel_event and cancel_event.is_set():
                return
            res = self.probe_datacenter_latency(dc, count=count, timeout=timeout)
            if cancel_event and cancel_event.is_set():
                return
            with self._ping_lock:
                self.cached_dc_pings[(game_slug, dc["dcId"])] = res
            if progress_cb:
                with lock:
                    done[0] += 1
                    try:
                        progress_cb(done[0], total, dc, res)
                    except Exception:
                        pass

        # Cap concurrency at 10 to avoid Wi-Fi/router ICMP rate-limit packet drops
        with ThreadPoolExecutor(max_workers=10) as ex:
            list(ex.map(_worker, dcs))

    def get_cached_ping(self, dc_id, game_slug=None):
        slug = (game_slug or "global").lower()
        with self._ping_lock:
            val = self.cached_dc_pings.get((slug, dc_id))
            if val is None:
                val = self.cached_dc_pings.get(dc_id)
            return dict(val) if isinstance(val, dict) else None

    def rank_datacenters(self, game_obj, continent_filter="ALL"):
        dcs = get_datacenters_for_game(game_obj)
        game_slug = (game_obj.get("slug") or "global").lower() if game_obj else "global"
        preferred_dcs = set(game_obj.get("preferred_dcs", [])) if game_obj else set()
        game_subnets = set(game_obj.get("subnets", [])) if game_obj else set()
        is_fortnite = bool(game_obj and ("fortnite" in game_obj.get("exe", "").lower() or game_slug == "fortnite"))

        fn_qos_pings = {}
        if is_fortnite:
            fn_qos_pings = self.parse_fortnite_live_log().get("qos_pings", {})

        ranked = []
        for dc in dcs:
            if continent_filter != "ALL" and dc["continent"] != continent_filter:
                continue
            dc_copy = dict(dc)
            probe = self.get_cached_ping(dc["dcId"], game_slug=game_slug)
            fn_sub = dc.get("fn_sub", "")

            if probe and probe.get("min", 999) < 900:
                min_ms = float(probe["min"])
                avg_ms = float(probe["avg"])
                jitter = float(probe.get("jitter", 0.0))
                loss = int(probe.get("loss", 0))
            elif is_fortnite and fn_sub in fn_qos_pings:
                min_ms = float(fn_qos_pings[fn_sub])
                avg_ms = min_ms
                jitter = 0.0
                loss = 0
            else:
                min_ms, avg_ms, jitter, loss = 999.0, 999.0, 0.0, 100

            is_preferred = (dc["dcId"] in preferred_dcs) or any(s in game_subnets for s in dc.get("subnets", []))
            quality = compute_route_quality(avg_ms, jitter, loss)
            affinity_bonus = 6.0 if is_preferred else 0.0
            score = round(avg_ms + (jitter * 2.5) + (loss * 15.0) - affinity_bonus, 1) if avg_ms < 900 else 999.0
            first_subnet = dc["subnets"][0] if dc.get("subnets") else f"{dc['ip']}/32"
            ptag = dc.get("provider_tag", "")
            subnet_tag = f"{ptag} · {first_subnet}" if ptag else first_subnet

            ranked.append({
                "dc": dc_copy,
                "min": round(min_ms, 1),
                "avg": round(avg_ms, 1),
                "jitter": round(jitter, 1),
                "loss": loss,
                "quality": quality,
                "score": score,
                "is_preferred": is_preferred,
                "subnet_tag": subnet_tag,
            })

        ranked.sort(key=lambda r: (r["min"] if r["min"] < 900 else 99999.0, r["avg"], r["score"]))
        return ranked

    def _inject_route(self, dest, mask, gateway_ip, metric, if_index):
        subprocess.run(["route", "delete", dest], capture_output=True, creationflags=NO_WINDOW)
        cmd = ["route", "add", dest, "mask", mask, gateway_ip, "metric", str(metric)]
        if if_index and if_index > 0:
            cmd.extend(["if", str(if_index)])
        res = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW)
        if res.returncode == 0:
            self.applied_routes.add(dest)
            return True
        return False

    def clear_fortnite_subregion_lock(self):
        subprocess.run(
            ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={RUNTIME_PATHS['FIREWALL_RULE_FN_QOS']}"],
            capture_output=True,
            creationflags=NO_WINDOW,
        )

    def clear_global_region_lock(self):
        subprocess.run(
            ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={RUNTIME_PATHS['FIREWALL_RULE_GLOBAL_LOCK']}"],
            capture_output=True,
            creationflags=NO_WINDOW,
        )

    def clear_applied_routes(self):
        with self._route_lock:
            for dest in list(self.applied_routes):
                subprocess.run(["route", "delete", dest], capture_output=True, creationflags=NO_WINDOW)
            self.applied_routes.clear()
            self.clear_fortnite_subregion_lock()
            self.clear_global_region_lock()
            subprocess.run(
                ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={RUNTIME_PATHS['FIREWALL_RULE_HOTSWAP']}"],
                capture_output=True,
                creationflags=NO_WINDOW,
            )
        self.log("[Router] Cleared dynamic routes and firewall isolation rules.")

    def _apply_fortnite_subregion_lock(self, primary_dc, resolved_exe_paths):
        fn_sub = primary_dc.get("fn_sub", "VA")
        sub_info = FORTNITE_QOS_DATACENTERS.get(fn_sub, FORTNITE_QOS_DATACENTERS["VA"])
        fn_region_id = sub_info["region_id"]
        allowed_ips = set(sub_info["ips"])

        # Sync GameUserSettings.ini regionId if present
        ini_path = RUNTIME_PATHS["FORTNITE_USER_SETTINGS_INI"]
        if os.path.isfile(ini_path):
            try:
                with open(ini_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                updated = re.sub(
                    r'(\\"/Fortnite\.com/Matchmaking:Region\\":\\")[A-Z_]+(\\")',
                    rf"\g<1>{fn_region_id}\g<2>",
                    content,
                )
                updated = re.sub(
                    r'(\\"regionId\\":\\")[A-Z_]+(\\")',
                    rf"\g<1>{fn_region_id}\g<2>",
                    updated,
                )
                if updated != content:
                    with open(ini_path, "w", encoding="utf-8") as f:
                        f.write(updated)
            except Exception:
                pass

        # Strictly block competing Fortnite QoS beacons on UDP port 22222 (never TCP 443 auth/API)
        blocked_ips = sorted({
            ip
            for code, data in FORTNITE_QOS_DATACENTERS.items()
            if code != fn_sub
            for ip in data["ips"]
            if ip not in allowed_ips
        })
        if not blocked_ips:
            return allowed_ips

        rule_name = RUNTIME_PATHS["FIREWALL_RULE_FN_QOS"]
        ip_csv = ",".join(blocked_ips)
        valid_paths = [p for p in (resolved_exe_paths or []) if os.path.isabs(p) and os.path.isfile(p)]

        if valid_paths:
            for p in valid_paths:
                subprocess.run(
                    [
                        "netsh", "advfirewall", "firewall", "add", "rule",
                        f"name={rule_name}", "dir=out", "action=block",
                        "protocol=UDP", "remoteport=22222",
                        f"remoteip={ip_csv}", f"program={p}", "enable=yes",
                    ],
                    capture_output=True,
                    creationflags=NO_WINDOW,
                )
            self.log(f"[Firewall] Fortnite subregion locked to {fn_sub} (UDP 22222 blocked on {len(blocked_ips)} competing beacons, scoped to {len(valid_paths)} exe).")
        else:
            subprocess.run(
                [
                    "netsh", "advfirewall", "firewall", "add", "rule",
                    f"name={rule_name}", "dir=out", "action=block",
                    "protocol=UDP", "remoteport=22222",
                    f"remoteip={ip_csv}", "enable=yes",
                ],
                capture_output=True,
                creationflags=NO_WINDOW,
            )
            self.log(f"[Firewall] Fortnite subregion locked to {fn_sub} (UDP 22222 blocked on {len(blocked_ips)} competing beacons).")
        return allowed_ips

    def _apply_global_region_lock(self, primary_dc, backup_dcs, resolved_exe_paths, game_obj=None):
        valid_paths = [p for p in (resolved_exe_paths or []) if os.path.isabs(p) and os.path.isfile(p)]
        if not valid_paths:
            self.log("[Firewall] Region lock skipped: bind a valid local .exe path first so Windows Firewall rules are scoped strictly to the game.")
            return

        allowed_dcs = [primary_dc] + list(backup_dcs or [])
        allowed_ids = {d["dcId"] for d in allowed_dcs if d.get("dcId")}
        allowed_nets = []
        for d in allowed_dcs:
            for s in d.get("subnets", []):
                try:
                    allowed_nets.append(ipaddress.ip_network(s, strict=False))
                except Exception:
                    pass
            if d.get("ip"):
                try:
                    allowed_nets.append(ipaddress.ip_network(f"{d['ip']}/32", strict=False))
                except Exception:
                    pass

        def overlaps_allowed(cidr_or_ip):
            try:
                net = ipaddress.ip_network(cidr_or_ip, strict=False)
                return any(net.overlaps(a) for a in allowed_nets)
            except Exception:
                return True

        competing = set()
        peer_dcs = get_datacenters_for_game(game_obj) if game_obj else GLOBAL_DATACENTERS
        for dc in peer_dcs:
            if dc["dcId"] in allowed_ids:
                continue
            if dc.get("ip") and not overlaps_allowed(dc["ip"]):
                competing.add(dc["ip"])
            for s in dc.get("subnets", []):
                if not overlaps_allowed(s):
                    competing.add(s)

        if not competing:
            return

        rule_name = RUNTIME_PATHS["FIREWALL_RULE_GLOBAL_LOCK"]
        ip_csv = ",".join(sorted(competing))
        # Block UDP traffic to competing datacenter subnets (keeps TCP 443 login/auth intact)
        for p in valid_paths:
            subprocess.run(
                [
                    "netsh", "advfirewall", "firewall", "add", "rule",
                    f"name={rule_name}", "dir=out", "action=block",
                    "protocol=UDP", f"remoteip={ip_csv}", f"program={p}", "enable=yes",
                ],
                capture_output=True,
                creationflags=NO_WINDOW,
            )
        self.log(f"[Firewall] Region isolation active: blocked UDP to {len(competing)} competing targets for {os.path.basename(valid_paths[0])}.")

    def apply_route(self, primary_dc, backup_dcs, game_obj, resolved_exe_paths=None, lock_region=True, apply_qos=True):
        """
        Cleanly applies kernel routes, optional scoped firewall isolation, and optional WFP DSCP 46 policy.
        Does NOT mutate unrelated system/NIC/Perflib registry settings.
        """
        ifs = self.get_active_interfaces()
        active_if = next((i for i in ifs if i["has_default_gw"]), None)
        if not active_if:
            self.log("[Router] No active IPv4 adapter with a default gateway detected.")
            return False

        gw = active_if["gateway"]
        if_idx = active_if["if_index"]
        game_exe = (game_obj.get("exe") or "game.exe") if game_obj else "game.exe"
        is_fortnite = "fortnite" in game_exe.lower() or (game_obj and game_obj.get("slug") == "fortnite")

        with self._route_lock:
            self.last_applied_gateway_ip = gw
            self.last_applied_if_index = if_idx

            for old_r in list(self.applied_routes):
                subprocess.run(["route", "delete", old_r], capture_output=True, creationflags=NO_WINDOW)
            self.applied_routes.clear()
            self.clear_fortnite_subregion_lock()
            self.clear_global_region_lock()

            injected = 0
            primary_ip = primary_dc.get("ip", "")
            if primary_ip and primary_ip != "999.0":
                if self._inject_route(primary_ip, "255.255.255.255", gw, 1, if_idx):
                    injected += 1
                parts = primary_ip.split(".")
                if len(parts) == 4:
                    if self._inject_route(f"{parts[0]}.{parts[1]}.{parts[2]}.0", "255.255.255.0", gw, 1, if_idx):
                        injected += 1

            for cidr in primary_dc.get("subnets", []):
                net = cidr.split("/")[0]
                if self._inject_route(net, "255.255.255.0", gw, 1, if_idx):
                    injected += 1

            if is_fortnite:
                if lock_region:
                    allowed_qos_ips = self._apply_fortnite_subregion_lock(primary_dc, resolved_exe_paths)
                else:
                    fn_sub = primary_dc.get("fn_sub", "VA")
                    allowed_qos_ips = set(FORTNITE_QOS_DATACENTERS.get(fn_sub, {}).get("ips", []))
                for qip in allowed_qos_ips:
                    if self._inject_route(qip, "255.255.255.255", gw, 1, if_idx):
                        injected += 1
                fn_live = self.parse_fortnite_live_log()
                if fn_live.get("match_ip"):
                    mip = fn_live["match_ip"]
                    self._inject_route(mip, "255.255.255.255", gw, 1, if_idx)
                    self.last_game_match_server["fortnite"] = (mip, fn_live.get("match_port") or 9014)
            elif lock_region:
                self._apply_global_region_lock(primary_dc, backup_dcs, resolved_exe_paths, game_obj=game_obj)

            for idx, b_dc in enumerate(backup_dcs or []):
                bip = b_dc.get("ip", "")
                parts = bip.split(".")
                if len(parts) == 4:
                    if self._inject_route(f"{parts[0]}.{parts[1]}.{parts[2]}.0", "255.255.255.0", gw, 2 + idx, if_idx):
                        injected += 1

        if apply_qos and game_exe:
            self.apply_dscp_policy(game_exe)

        self.log(
            f"[Router] Applied {injected} route(s) via {active_if['name']} (IF #{if_idx}, GW {gw}) -> "
            f"{primary_dc['region']} ({primary_ip}) for {game_exe}."
        )
        return True

    def apply_dscp_policy(self, game_exe):
        if not game_exe:
            return False
        try:
            qos_root = rf"SOFTWARE\Policies\Microsoft\Windows\QoS\PulseGPN_{game_exe}"
            with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, qos_root, 0, winreg.KEY_SET_VALUE) as k:
                for name, val in [
                    ("Version", "1.0"),
                    ("Application Name", game_exe),
                    ("Protocol", "*"),
                    ("Local Port", "*"),
                    ("Local IP", "*"),
                    ("Local IP Prefix Length", "*"),
                    ("Remote Port", "*"),
                    ("Remote IP", "*"),
                    ("Remote IP Prefix Length", "*"),
                    ("DSCP Value", "46"),
                    ("Throttle Rate", "-1"),
                ]:
                    winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
            return True
        except Exception:
            return False

    def terminate_process_tcp_connections(self, target_pids):
        closed = 0
        try:
            for c in psutil.net_connections(kind="tcp"):
                if c.pid in target_pids and c.raddr and c.status == "ESTABLISHED":
                    rip = getattr(c.raddr, "ip", None) or c.raddr[0]
                    rport = getattr(c.raddr, "port", None) or c.raddr[1]
                    lip = getattr(c.laddr, "ip", None) or c.laddr[0]
                    lport = getattr(c.laddr, "port", None) or c.laddr[1]
                    if rip.startswith("127.") or rip == "0.0.0.0":
                        continue
                    try:
                        row = MIB_TCPROW()
                        row.dwState = 12  # MIB_TCP_STATE_DELETE_TCB
                        row.dwLocalAddr = struct.unpack("<I", socket.inet_aton(lip))[0]
                        row.dwLocalPort = socket.htons(int(lport))
                        row.dwRemoteAddr = struct.unpack("<I", socket.inet_aton(rip))[0]
                        row.dwRemotePort = socket.htons(int(rport))
                        if ctypes.windll.iphlpapi.SetTcpEntry(ctypes.byref(row)) == 0:
                            closed += 1
                    except Exception:
                        pass
        except Exception:
            pass
        return closed

    def execute_route_hotswap(self, old_dc, new_dc, game_obj, backup_dcs=None, resolved_exe_paths=None, lock_region=True):
        """Resets active sockets and switches routes safely with guaranteed firewall pulse cleanup."""
        game_exe = (game_obj.get("exe") or "game.exe") if game_obj else "game.exe"
        old_ip = old_dc.get("ip") if old_dc else None
        rule_name = RUNTIME_PATHS["FIREWALL_RULE_HOTSWAP"]

        target_names = {game_exe.lower()} | {e.lower() for e in (game_obj.get("extra_exes", []) if game_obj else [])}
        game_pids = set()
        for p in psutil.process_iter(["pid", "name"]):
            try:
                if (p.info["name"] or "").lower() in target_names:
                    game_pids.add(p.info["pid"])
            except Exception:
                pass

        if game_pids:
            resets = self.terminate_process_tcp_connections(game_pids)
            if resets:
                self.log(f"[HotSwap] Closed {resets} TCP session(s) for {game_exe}.")

        pulse_added = False
        try:
            if game_pids and old_ip and old_ip != "999.0":
                subprocess.run(
                    ["netsh", "advfirewall", "firewall", "add", "rule", f"name={rule_name}", "dir=out", "action=block", f"remoteip={old_ip}"],
                    capture_output=True,
                    creationflags=NO_WINDOW,
                )
                pulse_added = True
            subprocess.run(["ipconfig", "/flushdns"], capture_output=True, creationflags=NO_WINDOW)
            self.apply_route(new_dc, backup_dcs, game_obj, resolved_exe_paths=resolved_exe_paths, lock_region=lock_region)
            if pulse_added:
                time.sleep(0.35)
        finally:
            if pulse_added:
                subprocess.run(
                    ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={rule_name}"],
                    capture_output=True,
                    creationflags=NO_WINDOW,
                )

    def parse_fortnite_live_log(self):
        log_path = RUNTIME_PATHS["FORTNITE_LOG"]
        info = {"match_ip": None, "match_port": None, "client_ping": None, "qos_pings": {}}
        if not os.path.isfile(log_path):
            return info
        try:
            fsize = os.path.getsize(log_path)
            with open(log_path, "rb") as f:
                if fsize <= 8 * 1024 * 1024:
                    text = f.read().decode("utf-8", "ignore")
                    tail = text[-524288:]
                else:
                    head = f.read(1024 * 1024).decode("utf-8", "ignore")
                    f.seek(max(0, fsize - 4 * 1024 * 1024))
                    tail = f.read().decode("utf-8", "ignore")
                    text = head + "\n" + tail
            for m in re.finditer(r"([A-Z0-9]{2,4})\s+\([A-Z]+\):\s+\d+/\d+\s+queries succeeded,\s+average ping:\s+(\d+)ms", text):
                info["qos_pings"][m.group(1)] = float(m.group(2))
            matches = re.findall(r"AddressResolution:\s+Begin\s+\[Host=([0-9.]+)\]\s+\[Port=([0-9]+)\]", tail)
            if matches:
                chosen_ip, chosen_port = matches[-1][0], int(matches[-1][1])
                for mip, mport in reversed(matches[-6:]):
                    p_int = int(mport)
                    if 8000 <= p_int <= 12000:
                        chosen_ip, chosen_port = mip, p_int
                        break
                info["match_ip"] = chosen_ip
                info["match_port"] = chosen_port
            pm = re.findall(r"Client ping is ([0-9.]+)ms", tail)
            if pm:
                info["client_ping"] = float(pm[-1])
        except Exception:
            pass
        return info

    def parse_valorant_live_log(self):
        log_path = RUNTIME_PATHS["VALORANT_LOG"]
        info = {"match_ip": None, "match_port": None}
        if not os.path.isfile(log_path):
            return info
        try:
            fsize = os.path.getsize(log_path)
            with open(log_path, "rb") as f:
                f.seek(max(0, fsize - 1024 * 1024))
                tail = f.read().decode("utf-8", "ignore")
            matches = re.findall(r"Beginning travel to ([0-9.]+):([0-9]+)", tail) or re.findall(r"URL:\s+([0-9.]+):([0-9]+)", tail)
            if matches:
                info["match_ip"] = matches[-1][0]
                info["match_port"] = int(matches[-1][1])
        except Exception:
            pass
        return info

    def detect_live_match_server(self, game_obj):
        if not game_obj:
            return {"is_running": False, "match_ip": None, "match_port": None, "source": None}
        exe = (game_obj.get("exe") or "").lower()
        slug = (game_obj.get("slug") or "").lower()
        targets = {exe} | {e.lower() for e in game_obj.get("extra_exes", [])}

        pids = set()
        for p in psutil.process_iter(["pid", "name"]):
            try:
                if (p.info["name"] or "").lower() in targets:
                    pids.add(p.info["pid"])
            except Exception:
                pass
        if not pids:
            return {"is_running": False, "match_ip": None, "match_port": None, "source": None}

        if "fortnite" in exe or slug == "fortnite":
            fn = self.parse_fortnite_live_log()
            if fn["match_ip"] and fn["match_port"]:
                return {"is_running": True, "match_ip": fn["match_ip"], "match_port": fn["match_port"], "source": "FortniteGame.log"}
        if "valorant" in exe or slug == "valorant":
            val = self.parse_valorant_live_log()
            if val["match_ip"] and val["match_port"]:
                return {"is_running": True, "match_ip": val["match_ip"], "match_port": val["match_port"], "source": "ShooterGame.log"}

        udp_cand = None
        tcp_cand = None
        try:
            for c in psutil.net_connections(kind="inet"):
                if c.pid not in pids or not c.raddr:
                    continue
                rip = getattr(c.raddr, "ip", None) or c.raddr[0]
                rport = int(getattr(c.raddr, "port", None) or c.raddr[1])
                if not rip or rport in (53, 80, 443, 5222, 8080):
                    continue
                try:
                    ip_obj = ipaddress.ip_address(rip)
                    if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_multicast or ip_obj.is_link_local:
                        continue
                except Exception:
                    continue
                if c.type == socket.SOCK_DGRAM:
                    udp_cand = (rip, rport)
                    break
                elif not tcp_cand:
                    tcp_cand = (rip, rport)
        except Exception:
            pass

        if udp_cand:
            return {"is_running": True, "match_ip": udp_cand[0], "match_port": udp_cand[1], "source": "UDP socket"}
        if tcp_cand:
            return {"is_running": True, "match_ip": tcp_cand[0], "match_port": tcp_cand[1], "source": "TCP socket"}
        return {"is_running": True, "match_ip": None, "match_port": None, "source": "Lobby"}

    def sniff_process_connections(self, exe_name):
        results = []
        low = (exe_name or "").lower().strip()
        if not low:
            return results
        if "fortnite" in low:
            fn = self.parse_fortnite_live_log()
            if fn["match_ip"] and fn["match_port"]:
                results.append(("FN-LOG", "UDP", fn["match_ip"], str(fn["match_port"])))

        pids = set()
        base = low.replace(".exe", "")
        for p in psutil.process_iter(["pid", "name"]):
            try:
                nm = (p.info["name"] or "").lower()
                if nm == low or base in nm:
                    pids.add(p.info["pid"])
            except Exception:
                pass
        if not pids:
            return results

        seen = set()
        try:
            for c in psutil.net_connections(kind="inet"):
                if c.pid not in pids or not c.raddr:
                    continue
                rip = getattr(c.raddr, "ip", None) or c.raddr[0]
                rport = str(getattr(c.raddr, "port", None) or c.raddr[1])
                try:
                    ip_obj = ipaddress.ip_address(rip)
                    if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local:
                        continue
                except Exception:
                    continue
                proto = "UDP" if c.type == socket.SOCK_DGRAM else "TCP"
                key = (c.pid, proto, rip, rport)
                if key not in seen:
                    seen.add(key)
                    results.append((str(c.pid), proto, rip, rport))
        except Exception:
            pass
        return results

    def benchmark_dns_servers(self):
        # Standard DNS A query for cloudflare.com
        query = b"\xaa\xbb\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x0acloudflare\x03com\x00\x00\x01\x00\x01"
        results = []
        for name, primary, secondary in DNS_SERVERS:
            samples = []
            for _ in range(3):
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.settimeout(0.75)
                t0 = time.perf_counter()
                try:
                    s.sendto(query, (primary, 53))
                    s.recvfrom(512)
                    samples.append((time.perf_counter() - t0) * 1000.0)
                except Exception:
                    pass
                finally:
                    s.close()
            avg_ms = round(sum(samples) / len(samples), 1) if samples else 999.0
            results.append((avg_ms, name, primary, secondary))
        results.sort(key=lambda x: x[0])
        return results

    def apply_dns_to_active_interfaces(self, primary_dns, secondary_dns):
        ifs = [i for i in self.get_active_interfaces() if i["has_default_gw"]]
        if not ifs:
            self.log("[DNS] No active adapter with default gateway found.")
            return False
        for iface in ifs:
            name = iface["name"]
            subprocess.run(
                ["netsh", "interface", "ipv4", "set", "dnsservers", f"name={name}", "source=static", f"address={primary_dns}", "validate=no"],
                capture_output=True,
                creationflags=NO_WINDOW,
            )
            if secondary_dns:
                subprocess.run(
                    ["netsh", "interface", "ipv4", "add", "dnsservers", f"name={name}", f"address={secondary_dns}", "index=2", "validate=no"],
                    capture_output=True,
                    creationflags=NO_WINDOW,
                )
            self.log(f"[DNS] Applied {primary_dns}, {secondary_dns} on {name} ({iface['ip']}).")
        subprocess.run(["ipconfig", "/flushdns"], capture_output=True, creationflags=NO_WINDOW)
        return True

    def inspect_active_rules_summary(self):
        lines = []
        lines.append(f"Tracked dynamic routes: {len(self.applied_routes)}")
        for r in sorted(self.applied_routes)[:20]:
            lines.append(f"  route -> {r}")
        for rule in (RUNTIME_PATHS["FIREWALL_RULE_FN_QOS"], RUNTIME_PATHS["FIREWALL_RULE_GLOBAL_LOCK"]):
            res = subprocess.run(
                ["netsh", "advfirewall", "firewall", "show", "rule", f"name={rule}"],
                capture_output=True,
                text=True,
                errors="ignore",
                creationflags=NO_WINDOW,
            )
            status = "ACTIVE" if res.returncode == 0 and rule in (res.stdout or "") else "INACTIVE"
            lines.append(f"Firewall [{rule}]: {status}")
        return "\n".join(lines)
