# -*- coding: utf-8 -*-
"""Explicit, opt-in Windows network/system tweaks, timer resolution control, and RAM trimmer."""

import ctypes
from ctypes import wintypes
import subprocess
import winreg

from .config import BACKGROUND_THROTTLE_TARGETS

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _read_reg_dword(root, path, name, default=None):
    try:
        with winreg.OpenKey(root, path) as k:
            val, _ = winreg.QueryValueEx(k, name)
            return int(val)
    except Exception:
        return default


def _write_reg_dword(root, path, name, value):
    with winreg.CreateKeyEx(root, path, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, int(value))


class SystemTweaksManager:
    """Reads live Windows state and applies ONLY user-selected tweaks. Never touches Perflib."""

    def __init__(self, network_engine, log_cb):
        self.net = network_engine
        self.log = log_cb
        self.custom_timer_ms = None

    def read_current_states(self, game_exe=""):
        """Queries live system state so UI checkboxes reflect real OS values."""
        states = {}
        if game_exe:
            cpu_p = _read_reg_dword(
                winreg.HKEY_LOCAL_MACHINE,
                rf"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\{game_exe}\PerfOptions",
                "CpuPriorityClass",
            )
            states["game_ifeo_prio"] = (cpu_p == 3)
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Policies\Microsoft\Windows\QoS\PulseGPN_{game_exe}") as k:
                    dscp, _ = winreg.QueryValueEx(k, "DSCP Value")
                    states["game_dscp_qos"] = (str(dscp) == "46")
            except Exception:
                states["game_dscp_qos"] = False
        else:
            states["game_ifeo_prio"] = False
            states["game_dscp_qos"] = False

        states["network_throttling"] = (
            _read_reg_dword(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile", "NetworkThrottlingIndex") == 0xFFFFFFFF
        )
        states["sys_responsiveness"] = (
            _read_reg_dword(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile", "SystemResponsiveness") == 10
        )
        states["win32_prio"] = (
            _read_reg_dword(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\PriorityControl", "Win32PrioritySeparation") == 0x26
        )
        states["gamedvr_off"] = (
            _read_reg_dword(winreg.HKEY_CURRENT_USER, r"System\GameConfigStore", "GameDVR_Enabled") == 0
        )
        states["game_mode_on"] = (
            _read_reg_dword(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar", "AutoGameModeEnabled") == 1
        )
        states["power_throttling_off"] = (
            _read_reg_dword(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Power\PowerThrottling", "PowerThrottlingOff") == 1
        )

        # Check active NIC TCPNoDelay
        ifs = self.net.get_active_interfaces()
        nodelay_ok = False
        for iface in ifs:
            guid = iface.get("guid")
            if guid:
                val = _read_reg_dword(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces\{guid}", "TCPNoDelay")
                if val == 1:
                    nodelay_ok = True
                    break
        states["tcp_nodelay"] = nodelay_ok

        # Background throttle check (sample chrome.exe)
        bg_p = _read_reg_dword(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\chrome.exe\PerfOptions",
            "CpuPriorityClass",
        )
        states["bg_throttle"] = (bg_p == 1)

        # Defaults for netsh / NIC advanced settings (checked on demand)
        states["tcp_low_latency"] = True
        states["ipv6_tunnels_off"] = True
        states["eee_off"] = True
        states["nic_offloads_off"] = False
        return states

    def apply_selected_tweaks(self, selected_keys, game_exe=""):
        applied = []
        keys = set(selected_keys)

        if "game_ifeo_prio" in keys and game_exe:
            try:
                path = rf"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\{game_exe}\PerfOptions"
                _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, path, "CpuPriorityClass", 3)
                _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, path, "IoPriority", 3)
                _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, path, "PagePriority", 5)
                applied.append(f"IFEO High ({game_exe})")
            except Exception as e:
                self.log(f"[Tweaks] IFEO error: {e}")

        if "game_dscp_qos" in keys and game_exe:
            if self.net.apply_dscp_policy(game_exe):
                applied.append(f"DSCP 46 ({game_exe})")

        if "bg_throttle" in keys:
            cnt = 0
            for bg_exe, _ in BACKGROUND_THROTTLE_TARGETS:
                try:
                    path = rf"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\{bg_exe}\PerfOptions"
                    _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, path, "CpuPriorityClass", 1)
                    _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, path, "IoPriority", 0)
                    _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, path, "PagePriority", 1)
                    cnt += 1
                except Exception:
                    pass
            if cnt:
                applied.append(f"BG Throttle ({cnt} apps)")

        if "network_throttling" in keys:
            try:
                _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile", "NetworkThrottlingIndex", 0xFFFFFFFF)
                applied.append("NetworkThrottlingIndex=0xFFFFFFFF")
            except Exception:
                pass

        if "sys_responsiveness" in keys:
            try:
                _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile", "SystemResponsiveness", 10)
                applied.append("SystemResponsiveness=10")
            except Exception:
                pass

        if "win32_prio" in keys:
            try:
                _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\PriorityControl", "Win32PrioritySeparation", 0x26)
                applied.append("Win32PrioritySeparation=0x26")
            except Exception:
                pass

        if "gamedvr_off" in keys:
            try:
                _write_reg_dword(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", 0)
                _write_reg_dword(winreg.HKEY_CURRENT_USER, r"System\GameConfigStore", "GameDVR_Enabled", 0)
                applied.append("GameDVR Off")
            except Exception:
                pass

        if "game_mode_on" in keys:
            try:
                _write_reg_dword(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar", "AllowAutoGameMode", 1)
                _write_reg_dword(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1)
                applied.append("Game Mode On")
            except Exception:
                pass

        if "power_throttling_off" in keys:
            try:
                _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Power\PowerThrottling", "PowerThrottlingOff", 1)
                applied.append("PowerThrottling Off")
            except Exception:
                pass

        if "tcp_nodelay" in keys:
            for iface in self.net.get_active_interfaces():
                guid = iface.get("guid")
                if not guid:
                    continue
                try:
                    p = rf"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces\{guid}"
                    _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, p, "TcpAckFrequency", 1)
                    _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, p, "TCPNoDelay", 1)
                    _write_reg_dword(winreg.HKEY_LOCAL_MACHINE, p, "TcpDelAckTicks", 0)
                except Exception:
                    pass
            applied.append("TCPNoDelay")

        if "tcp_low_latency" in keys:
            for cmd in (
                ["netsh", "int", "tcp", "set", "heuristics", "disabled"],
                ["netsh", "int", "tcp", "set", "global", "ecncapability=disabled"],
                ["netsh", "int", "tcp", "set", "global", "timestamps=disabled"],
                ["netsh", "int", "tcp", "set", "global", "rss=enabled"],
                ["netsh", "int", "tcp", "set", "global", "fastopen=enabled"],
            ):
                subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW)
            applied.append("TCP Stack")

        if "ipv6_tunnels_off" in keys:
            for cmd in (
                ["netsh", "interface", "6to4", "set", "state", "disabled"],
                ["netsh", "interface", "isatap", "set", "state", "disabled"],
                ["netsh", "interface", "teredo", "set", "state", "disabled"],
                ["netsh", "interface", "httpstunnel", "set", "state", "disabled"],
            ):
                subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW)
            applied.append("IPv6 Tunnels Off")

        if "eee_off" in keys:
            ps = (
                "Get-NetAdapterAdvancedProperty -ErrorAction SilentlyContinue | "
                "Where-Object { $_.DisplayName -match 'Energy Efficient|Green|EEE|Gigabit Lite' } | "
                "Set-NetAdapterAdvancedProperty -DisplayValue 'Disabled' -ErrorAction SilentlyContinue"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, creationflags=NO_WINDOW)
            applied.append("EEE Off")

        if "nic_offloads_off" in keys:
            ps = (
                "Disable-NetAdapterRsc -Name * -Confirm:$false -ErrorAction SilentlyContinue; "
                "Disable-NetAdapterLso -Name * -Confirm:$false -ErrorAction SilentlyContinue; "
                "Disable-NetAdapterFlowControl -Name * -Confirm:$false -ErrorAction SilentlyContinue"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, creationflags=NO_WINDOW)
            applied.append("RSC/LSO/FlowControl Off")

        self.log(f"[Tweaks] Applied {len(applied)} selected tweak(s): {', '.join(applied) if applied else 'none'}.")
        return applied

    def query_timer_resolution(self):
        try:
            ntdll = ctypes.WinDLL("ntdll.dll")
            min_r, max_r, cur_r = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_ulong()
            ntdll.NtQueryTimerResolution(ctypes.byref(min_r), ctypes.byref(max_r), ctypes.byref(cur_r))
            return max_r.value / 10000.0, min_r.value / 10000.0, cur_r.value / 10000.0
        except Exception:
            return 0.50, 15.625, 1.0

    def set_timer_resolution(self, val_ms):
        try:
            val_f = max(0.5, min(15.625, float(val_ms)))
            val_100ns = int(round(val_f * 10000.0))
            ntdll = ctypes.WinDLL("ntdll.dll")
            actual = ctypes.c_ulong()
            ntdll.NtSetTimerResolution(val_100ns, 1, ctypes.byref(actual))
            self.custom_timer_ms = val_f
            actual_ms = actual.value / 10000.0
            self.log(f"[Timer] Set NT timer resolution to {val_f:.2f} ms (kernel actual: {actual_ms:.2f} ms).")
            return True, actual_ms
        except Exception as e:
            self.log(f"[Timer] Failed setting timer resolution: {e}")
            return False, 0.0

    def reset_timer_resolution(self):
        try:
            if self.custom_timer_ms is not None:
                ntdll = ctypes.WinDLL("ntdll.dll")
                actual = ctypes.c_ulong()
                ntdll.NtSetTimerResolution(int(round(self.custom_timer_ms * 10000.0)), 0, ctypes.byref(actual))
                self.custom_timer_ms = None
            _, _, cur = self.query_timer_resolution()
            self.log(f"[Timer] Released custom timer resolution (current: {cur:.2f} ms).")
            return True, cur
        except Exception as e:
            self.log(f"[Timer] Reset error: {e}")
            return False, 0.0

    def clean_ram_working_sets(self):
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", wintypes.DWORD),
                ("dwMemoryLoad", wintypes.DWORD),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        mem_before = MEMORYSTATUSEX()
        mem_before.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        kernel32.GlobalMemoryStatusEx(ctypes.byref(mem_before))

        arr = (wintypes.DWORD * 2048)()
        cb_needed = wintypes.DWORD()
        psapi.EnumProcesses(ctypes.byref(arr), ctypes.sizeof(arr), ctypes.byref(cb_needed))
        count = cb_needed.value // ctypes.sizeof(wintypes.DWORD)

        cleaned = 0
        for i in range(count):
            pid = arr[i]
            if pid <= 4:
                continue
            h_proc = kernel32.OpenProcess(0x0400 | 0x0100, False, pid)
            if h_proc:
                try:
                    if psapi.EmptyWorkingSet(h_proc):
                        cleaned += 1
                finally:
                    kernel32.CloseHandle(h_proc)

        mem_after = MEMORYSTATUSEX()
        mem_after.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        kernel32.GlobalMemoryStatusEx(ctypes.byref(mem_after))
        saved_mb = max(0.0, (mem_after.ullAvailPhys - mem_before.ullAvailPhys) / (1024 * 1024))
        self.log(f"[Memory] Trimmed working sets on {cleaned} processes ({saved_mb:.1f} MB reclaimed).")
        return cleaned, round(saved_mb, 1)
