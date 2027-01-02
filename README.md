# PulseGPN

Windows desktop utility for multi-region latency probing, route tuning, application-scoped firewall region locks, DNS presets, and opt-in Windows network/scheduler tweaks.

## Project Structure

- `PulseGPN.py` — Entry point, DPI awareness and Windows AppUserModelID setup, `--cli-test` verification mode, and GUI launcher.
- `pulsegpn/config.py` — Dynamic `storage.db` and asset path resolution, 35-node global datacenter table, 23 QoS subregions, per-game server matrix resolver (`get_datacenters_for_game`), 27 built-in app profiles, 7 DNS presets, and 14 opt-in tweak definitions.
- `pulsegpn/network.py` — Native Win32 ICMP prober (`iphlpapi.IcmpSendEcho` with DSCP 46 TOS `0xB8`) with TCP fallback, per-game ping cache isolation, active adapter detection (`psutil` + `route print -4` + `netsh` + registry GUID join), route management, thread-locked hot-swap, scoped Windows Firewall rules, `netsh` DNS application, and live socket/log sniffer.
- `pulsegpn/games.py` — Multi-drive installed-app scanner (Steam VDF/ACF, Epic manifests, Riot metadata, Windows Uninstall registry), non-game process filtering, catalog deduplication, launcher, and on-demand backend repair.
- `pulsegpn/tweaks.py` — Live registry/OS state reader, strictly opt-in tweak applier, manual NT Timer Resolution control (`NtQueryTimerResolution` / `NtSetTimerResolution`), and on-demand working-set trim.
- `pulsegpn/ui_theme.py` — Flat dark-indigo Tkinter + Pillow theme, Windows 11 dark titlebar (`DwmSetWindowAttribute`), supersampled app/tray icon renderer, vector rail icons, and per-surface scrollbars.
- `pulsegpn/app.py` — 6-view desktop interface (`Overview`, `Route Tuner`, `Game Library`, `System Tweaks`, `Network & DNS`, `Tools & Log`) with thread-safe UI queue, automatic per-game route benchmarking on game switch, and system tray support.
- `assets/pulsegpn.ico` — Multi-resolution Windows icon (`16px`–`256px`) embedded into the executable, window titlebar, taskbar, and tray.
- `PulseGPN.spec` — Portable PyInstaller one-file Windows build specification (`SPECPATH`, `uac_admin=True`, embeds `assets/pulsegpn.ico` and local `storage.db` if present).

## Features

### Latency Probing & Live Telemetry
- Measures RTT via Win32 `IcmpSendEcho` (TOS `0xB8` / DSCP 46) with TCP/443 fallback when ICMP is filtered.
- Resolves each selected app's corresponding datacenter set and automatically cancels any stale scan to run a fresh concurrent benchmark (bounded to 10 workers, `count=3`, `timeout=0.70s`) whenever you switch titles.
- Isolates ping cache entries per title so switching apps never displays stale latencies from a different server network.
- Rolling 10-sample packet-loss window and real-time latency sparkline; history clears on datacenter or game switch.
- Background live probing pauses automatically while minimized to the system tray.

### Route Tuning & Scoped Firewall Locks
- Detects active IPv4 adapters and default gateways dynamically from the running host rather than static interface indices.
- **QoS Subregion Lock:** Blocks non-selected QoS endpoints strictly on `UDP/22222` so TCP/443 login, store, and web traffic remain unaffected.
- **Global Region Lock:** Binds outbound UDP firewall rules only to verified existing absolute `.exe` paths.
- **Hot-Swap:** Thread-locked route/connection reset with guaranteed `try...finally` rule teardown.
- Active PulseGPN routes and temporary rules are cleared on clean application exit.

### Catalog & Installed-App Detection
- Loads built-in profiles and merges optional `storage.db` records (resolved from the app directory, PyInstaller `_MEIPASS`, or `%LOCALAPPDATA%\ExitLag\storage.db`).
- Stores local user state in `%LOCALAPPDATA%\PulseGPN\pulse_storage.db`.
- Filters out browsers, launchers, editors, and utility apps from detected entries and deduplicates by slug, title, and executable name.

### Opt-In System Tweaks, Timer & DNS
- Reads live registry and `netsh` state for all 14 tweaks before displaying status; applies only the checkboxes explicitly enabled by the user.
- Applying a route does not modify unrelated OS settings or terminate background launchers.
- Manual NT Timer Resolution control with clean release on exit.
- One-click DNS preset application (`Cloudflare`, `Google`, `Quad9`, `OpenDNS`, `AdGuard`, `Control D`, `NextDNS`) or DHCP reset across active interfaces via `netsh`.

## Datacenter Coverage (35 Nodes)

| Region | Nodes |
|---|---|
| North America (14) | Ashburn (`VA`), Miami (`MI`), Atlanta (`AT`), Dallas (`TX`), Columbus (`OH`), Chicago (`CH`), Mexico City (`MX`), Iowa (`IA`), San Jose (`SJ`), Hillsboro (`OR`), Los Angeles (`LA`), New York (`NY`), Seattle (`WA`), Montreal (`CA`) |
| South America (5) | Bogota (`CO`), Sao Paulo (`BR`), Santiago (`CL`), Lima (`PE`), Buenos Aires (`AR`) |
| Europe (7) | London (`GB`), Frankfurt (`DE`), Paris (`FR`), Madrid (`ES`), Warsaw (`PL`), Stockholm (`SE`), Milan (`IT`) |
| Asia & Middle East (7) | Tokyo (`JP`), Seoul (`KR`), Singapore (`SG`), Hong Kong (`TW`), Manila (`PH`), Mumbai (`IN`), Bahrain (`BH`) |
| Oceania & Africa (2) | Sydney (`AU`), Cape Town (`ZA`) |

## Requirements

- Windows 10 / 11 (x64)
- Administrator privileges for `route`, `netsh`, and HKLM registry operations
- Python 3.10+ (for running from source or building)

Install dependencies:

```powershell
pip install psutil pillow pystray pyinstaller
```

## Usage

Run from source (elevated PowerShell):

```powershell
python PulseGPN.py
```

Run non-destructive CLI diagnostics (active interfaces, catalog count, live ICMP probe, live tweak states, timer resolution):

```powershell
python PulseGPN.py --cli-test
```

## Build Standalone Executable

```powershell
pyinstaller --clean -y PulseGPN.spec
```

Output binary: `dist\PulseGPN.exe` (manifest requests Administrator elevation via `uac_admin=True`).

## Scope & Safety Notes

- Operates through standard Windows networking utilities and APIs (`iphlpapi`, `route`, `netsh`, Windows Firewall, and registry keys). It does not inject into or modify external process memory.
- Does not disable Windows Performance Counters (`Perflib`) or enable `LargeSystemCache`.

## License

MIT
