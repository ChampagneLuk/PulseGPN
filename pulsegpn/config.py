# -*- coding: utf-8 -*-
"""Static configuration, datacenter topology, game profiles, and path resolvers."""

import os
import sys


def get_app_base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resolve_catalog_db_path():
    candidates = [
        os.path.join(get_app_base_dir(), "storage.db"),
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, "storage.db"))
    candidates.append(os.path.expandvars(r"%LOCALAPPDATA%\ExitLag\storage.db"))
    for p in candidates:
        if p and os.path.isfile(p):
            return p
    return ""


def get_user_db_path():
    db_dir = os.path.expandvars(r"%LOCALAPPDATA%\PulseGPN")
    os.makedirs(db_dir, exist_ok=True)
    return os.path.join(db_dir, "pulse_storage.db")


def resolve_asset_path(rel_path):
    candidates = [
        os.path.join(get_app_base_dir(), rel_path),
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, rel_path))
    candidates.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), rel_path))
    for p in candidates:
        if p and os.path.isfile(p):
            return p
    return ""


RUNTIME_PATHS = {
    "FORTNITE_LOG": os.path.expandvars(r"%LOCALAPPDATA%\FortniteGame\Saved\Logs\FortniteGame.log"),
    "FORTNITE_USER_SETTINGS_INI": os.path.expandvars(r"%LOCALAPPDATA%\FortniteGame\Saved\Config\WindowsClient\GameUserSettings.ini"),
    "VALORANT_LOG": os.path.expandvars(r"%LOCALAPPDATA%\VALORANT\Saved\Logs\ShooterGame.log"),
    "EGLV2_INSTALLATIONS_JSONL": os.path.expandvars(r"%LOCALAPPDATA%\com.epicgames.eglv2\installations.jsonl"),
    "EGLV2_INSTALLATIONS_PREV": os.path.expandvars(r"%LOCALAPPDATA%\com.epicgames.eglv2\installations.jsonl.prev"),
    "EGLV2_LEGACY_ADDON_ITEM": os.path.expandvars(r"%LOCALAPPDATA%\com.epicgames.eglv2\import-scan\v1-items\6EBBB56BFC423E68F6D9A39D8EC941EC.item"),
    "EGLV2_LAUNCHER_EXE": os.path.expandvars(r"%LOCALAPPDATA%\Epic Games\Launcher\EpicGamesLauncher.exe"),
    "FORTNITE_EGSTORE_ADDON_MANIFEST": r"C:\Program Files\Epic Games\Fortnite\.egstore\6EBBB56BFC423E68F6D9A39D8EC941EC.manifest",
    "FORTNITE_DESKTOP_LNK": os.path.expandvars(r"%USERPROFILE%\Desktop\Fortnite.lnk"),
    "FORTNITE_EPIC_LAUNCH_URI": "com.epicgames.launcher://apps/fn%3A4fe75bbc5a674f4f9b356b5c90567da5%3AFortnite?action=launch&silent=true",
    "FORTNITE_SHIPPING_EXE": r"C:\Program Files\Epic Games\Fortnite\FortniteGame\Binaries\Win64\FortniteClient-Win64-Shipping.exe",
    "FORTNITE_BROKEN_ADDON_ARTIFACT_ID": "94bc5ec13f8f438c97fdbef3e9019e27",
    "FORTNITE_BROKEN_ADDON_INSTALL_ID": "6EBBB56BFC423E68F6D9A39D8EC941EC",
    "FIREWALL_RULE_FN_QOS": "PulseGPN_FN_SubregionLock",
    "FIREWALL_RULE_GLOBAL_LOCK": "PulseGPN_Global_RegionLock",
    "FIREWALL_RULE_HOTSWAP": "PulseGPN_HotSwap_Drop",
    "DSCP_EF_TOS_BYTE": 0xB8,
}

DNS_SERVERS = [
    ("Cloudflare", "1.1.1.1", "1.0.0.1"),
    ("Google", "8.8.8.8", "8.8.4.4"),
    ("Quad9", "9.9.9.9", "149.112.112.112"),
    ("OpenDNS", "208.67.222.222", "208.67.220.220"),
    ("AdGuard", "94.140.14.14", "94.140.15.15"),
    ("Control D", "76.76.2.0", "76.76.10.0"),
    ("NextDNS", "45.90.28.0", "45.90.30.0"),
]

FORTNITE_QOS_DATACENTERS = {
    "VA":   {"region_id": "NA",   "name": "Virginia (NA-East)",       "ips": ["44.192.142.31", "44.192.143.151", "44.192.143.240", "44.198.247.11"], "port": 22222},
    "OH":   {"region_id": "NA",   "name": "Ohio (NA-East/Central)",   "ips": ["3.129.132.110", "3.129.132.114", "3.129.132.16", "3.129.132.172"],   "port": 22222},
    "TX":   {"region_id": "NA",   "name": "Dallas (NA-Central)",      "ips": ["18.88.1.126", "18.88.1.169", "18.88.1.174", "18.88.1.178"],           "port": 22222},
    "MX":   {"region_id": "NA",   "name": "Mexico City / Queretaro",  "ips": ["78.12.119.48", "78.12.199.26", "78.12.236.48", "78.13.5.188"],        "port": 22222},
    "IA":   {"region_id": "NA",   "name": "Iowa (NA-Central)",        "ips": ["34.133.188.100", "34.135.129.44", "34.67.222.217", "34.71.204.240"],  "port": 22222},
    "NCAL": {"region_id": "NA",   "name": "N. California (NA-West)",  "ips": ["3.101.95.110", "3.101.95.137", "3.101.95.156", "3.101.95.175"],       "port": 22222},
    "OR":   {"region_id": "NA",   "name": "Oregon (NA-West)",         "ips": ["35.86.57.246", "44.230.113.121", "44.237.247.68", "52.41.253.108"],   "port": 22222},
    "SAO":  {"region_id": "BR",   "name": "Sao Paulo (Brazil)",       "ips": ["15.228.25.118", "15.228.25.138", "15.228.25.140", "15.228.25.156"],   "port": 22222},
    "CL":   {"region_id": "BR",   "name": "Santiago (Chile)",         "ips": ["34.176.230.139", "34.176.216.235"],                                   "port": 22222},
    "DE":   {"region_id": "EU",   "name": "Frankfurt (Europe)",       "ips": ["3.66.90.156", "3.66.90.162", "3.66.90.173", "3.66.90.29"],            "port": 22222},
    "GB":   {"region_id": "EU",   "name": "London (Europe)",          "ips": ["18.133.101.207", "18.133.162.149", "18.133.162.190", "18.133.162.202"], "port": 22222},
    "FR":   {"region_id": "EU",   "name": "Paris (Europe)",           "ips": ["13.37.148.3", "13.37.152.32", "15.236.8.96", "15.237.20.100"],        "port": 22222},
    "SE":   {"region_id": "EU",   "name": "Stockholm (Europe)",       "ips": ["16.170.128.119", "16.170.31.31", "16.170.93.0", "13.53.183.75"],      "port": 22222},
    "IT":   {"region_id": "EU",   "name": "Milan (Europe)",           "ips": ["35.42.103.243", "35.42.71.67"],                                       "port": 22222},
    "BE":   {"region_id": "EU",   "name": "Belgium (Europe)",         "ips": ["34.140.240.177", "35.240.12.191", "34.79.196.122", "34.79.207.54"],   "port": 22222},
    "TOK":  {"region_id": "ASIA", "name": "Tokyo (Asia)",             "ips": ["35.72.18.102", "35.72.18.106", "35.72.18.108", "35.72.18.156"],       "port": 22222},
    "SG":   {"region_id": "ASIA", "name": "Singapore (Asia)",         "ips": ["13.228.152.186", "13.213.163.87", "54.251.3.166", "18.142.4.73"],     "port": 22222},
    "TW":   {"region_id": "ASIA", "name": "Taiwan (Asia)",            "ips": ["43.213.153.131", "43.213.136.142"],                                   "port": 22222},
    "BAH":  {"region_id": "ME",   "name": "Bahrain (Middle East)",    "ips": ["34.18.160.3", "34.18.144.86", "34.18.61.96", "34.18.44.54"],          "port": 22222},
    "MUM":  {"region_id": "ME",   "name": "Mumbai (India)",           "ips": ["3.109.26.178", "3.109.193.190", "3.110.24.16", "13.234.252.166"],     "port": 22222},
    "IL":   {"region_id": "ME",   "name": "Tel Aviv (Middle East)",   "ips": ["51.84.95.24", "51.84.121.221", "51.84.84.158", "51.84.98.223"],       "port": 22222},
    "SYD":  {"region_id": "OCE",  "name": "Sydney (Oceania)",         "ips": ["3.25.159.13", "3.25.159.42", "3.25.159.51", "3.25.159.65"],           "port": 22222},
    "ZA":   {"region_id": "UND",  "name": "Cape Town (Africa)",       "ips": ["13.245.72.164", "13.244.131.229", "13.245.42.55", "13.245.225.73"],   "port": 22222},
}

GLOBAL_DATACENTERS = [
    # North America
    {"dcId": 2129, "code": "VA", "continent": "NA", "country": "US", "city": "Ashburn",     "region": "Ashburn, US East",       "ip": "44.192.142.31",  "probe_host": "44.192.142.31",  "port": 443, "fn_sub": "VA",   "subnets": ["44.192.142.0/24", "44.192.143.0/24", "44.198.247.0/24", "3.237.229.0/24", "192.207.0.0/24", "162.249.72.0/24"]},
    {"dcId": 2133, "code": "MI", "continent": "NA", "country": "US", "city": "Miami",       "region": "Miami, US South",        "ip": "104.160.131.3",  "probe_host": "172.67.180.1",   "port": 443, "fn_sub": "VA",   "subnets": ["104.160.131.0/24", "192.207.0.0/24", "162.249.72.0/24"]},
    {"dcId": 3565, "code": "AT", "continent": "NA", "country": "US", "city": "Atlanta",     "region": "Atlanta, US Southeast",  "ip": "104.160.131.1",  "probe_host": "44.192.143.151", "port": 443, "fn_sub": "VA",   "subnets": ["104.160.128.0/24", "44.192.143.0/24"]},
    {"dcId": 2131, "code": "TX", "continent": "NA", "country": "US", "city": "Dallas",      "region": "Dallas, US Central",     "ip": "18.88.1.126",    "probe_host": "18.88.1.126",    "port": 443, "fn_sub": "TX",   "subnets": ["18.88.1.0/24", "104.160.136.0/24", "162.249.73.0/24", "162.254.194.0/24"]},
    {"dcId": 2138, "code": "OH", "continent": "NA", "country": "US", "city": "Columbus",    "region": "Columbus, Ohio",         "ip": "3.129.132.110",  "probe_host": "3.129.132.110",  "port": 443, "fn_sub": "OH",   "subnets": ["3.129.132.0/24", "35.71.102.0/24", "3.146.11.0/24"]},
    {"dcId": 2130, "code": "CH", "continent": "NA", "country": "US", "city": "Chicago",     "region": "Chicago, US Central",    "ip": "192.207.0.2",    "probe_host": "3.129.132.114",  "port": 443, "fn_sub": "OH",   "subnets": ["3.129.132.0/24", "162.254.193.0/24", "24.105.62.0/24"]},
    {"dcId": 3415, "code": "MX", "continent": "NA", "country": "MX", "city": "Mexico City", "region": "Mexico City / QRO",      "ip": "78.12.119.48",   "probe_host": "78.12.119.48",   "port": 443, "fn_sub": "MX",   "subnets": ["78.12.119.0/24", "78.12.199.0/24", "78.12.236.0/24", "78.13.5.0/24"]},
    {"dcId": 2139, "code": "IA", "continent": "NA", "country": "US", "city": "Iowa",        "region": "Iowa, US North-Central", "ip": "34.133.188.100", "probe_host": "34.133.188.100", "port": 443, "fn_sub": "IA",   "subnets": ["34.133.188.0/24", "34.135.129.0/24", "34.67.222.0/24"]},
    {"dcId": 2605, "code": "SJ", "continent": "NA", "country": "US", "city": "San Jose",    "region": "San Jose, N. California","ip": "3.101.95.110",   "probe_host": "3.101.95.110",   "port": 443, "fn_sub": "NCAL", "subnets": ["3.101.95.0/24", "104.160.156.0/24", "162.249.74.0/24"]},
    {"dcId": 3559, "code": "OR", "continent": "NA", "country": "US", "city": "Hillsboro",   "region": "Hillsboro, Oregon",      "ip": "35.86.57.246",   "probe_host": "35.86.57.246",   "port": 443, "fn_sub": "OR",   "subnets": ["35.86.57.0/24", "44.230.113.0/24", "52.94.24.0/24"]},
    {"dcId": 2134, "code": "LA", "continent": "NA", "country": "US", "city": "Los Angeles", "region": "Los Angeles, US West",   "ip": "162.254.195.1",  "probe_host": "3.101.95.137",   "port": 443, "fn_sub": "NCAL", "subnets": ["3.101.95.0/24", "162.254.195.0/24", "24.105.30.0/24"]},
    {"dcId": 2135, "code": "NY", "continent": "NA", "country": "US", "city": "New York",    "region": "New York, US Northeast", "ip": "162.254.192.2",  "probe_host": "44.192.143.240", "port": 443, "fn_sub": "VA",   "subnets": ["162.254.192.0/24", "44.192.142.0/24"]},
    {"dcId": 2136, "code": "WA", "continent": "NA", "country": "US", "city": "Seattle",     "region": "Seattle, US Northwest",  "ip": "162.254.196.1",  "probe_host": "44.230.113.121", "port": 443, "fn_sub": "OR",   "subnets": ["162.254.196.0/24", "35.86.57.0/24"]},
    {"dcId": 2137, "code": "CA", "continent": "NA", "country": "CA", "city": "Montreal",    "region": "Montreal, Canada East",  "ip": "52.94.16.1",     "probe_host": "44.198.247.11",  "port": 443, "fn_sub": "VA",   "subnets": ["52.94.16.0/24", "44.198.247.0/24"]},
    # South America
    {"dcId": 2606, "code": "CO", "continent": "SA", "country": "CO", "city": "Bogota",       "region": "Bogota, Colombia",       "ip": "190.217.33.1",   "probe_host": "190.217.33.1",   "port": 443, "fn_sub": "VA",   "subnets": ["190.217.33.0/24", "162.249.79.0/24"]},
    {"dcId": 2120, "code": "BR", "continent": "SA", "country": "BR", "city": "Sao Paulo",    "region": "Sao Paulo, Brazil",      "ip": "15.228.25.118",  "probe_host": "15.228.25.118",  "port": 443, "fn_sub": "SAO",  "subnets": ["104.160.152.0/24", "162.249.77.0/24", "15.228.25.0/24", "52.95.164.0/24"]},
    {"dcId": 3570, "code": "CL", "continent": "SA", "country": "CL", "city": "Santiago",     "region": "Santiago, Chile",        "ip": "34.176.230.139", "probe_host": "34.176.230.139", "port": 443, "fn_sub": "CL",   "subnets": ["104.160.153.0/24", "162.249.78.0/24", "34.176.230.0/24", "34.176.216.0/24", "155.133.249.0/24"]},
    {"dcId": 2607, "code": "PE", "continent": "SA", "country": "PE", "city": "Lima",         "region": "Lima, Peru",             "ip": "190.217.33.1",   "probe_host": "34.176.230.139", "port": 443, "fn_sub": "CL",   "subnets": ["190.217.33.0/24", "34.176.230.0/24"]},
    {"dcId": 2608, "code": "AR", "continent": "SA", "country": "AR", "city": "Buenos Aires", "region": "Buenos Aires, Argentina","ip": "155.133.255.1",  "probe_host": "15.228.25.118",  "port": 443, "fn_sub": "SAO",  "subnets": ["155.133.255.0/24", "15.228.25.0/24"]},
    # Europe
    {"dcId": 3529, "code": "GB", "continent": "EU", "country": "GB", "city": "London",    "region": "London, UK",           "ip": "18.133.101.207", "probe_host": "18.133.101.207", "port": 443, "fn_sub": "GB", "subnets": ["18.133.101.0/24", "18.133.162.0/24", "162.249.80.0/24"]},
    {"dcId": 2121, "code": "DE", "continent": "EU", "country": "DE", "city": "Frankfurt", "region": "Frankfurt, Germany",   "ip": "3.66.90.156",    "probe_host": "3.66.90.156",    "port": 443, "fn_sub": "DE", "subnets": ["3.66.90.0/24", "162.249.82.0/24", "155.133.226.0/24"]},
    {"dcId": 2122, "code": "FR", "continent": "EU", "country": "FR", "city": "Paris",     "region": "Paris, France",        "ip": "13.37.148.3",    "probe_host": "13.37.148.3",    "port": 443, "fn_sub": "FR", "subnets": ["13.37.148.0/24", "15.236.8.0/24", "162.249.83.0/24"]},
    {"dcId": 3561, "code": "ES", "continent": "EU", "country": "ES", "city": "Madrid",    "region": "Madrid, Spain",        "ip": "155.133.246.1",  "probe_host": "13.37.148.3",    "port": 443, "fn_sub": "FR", "subnets": ["155.133.246.0/24", "104.160.144.0/24"]},
    {"dcId": 3566, "code": "PL", "continent": "EU", "country": "PL", "city": "Warsaw",    "region": "Warsaw, Poland",       "ip": "155.133.230.1",  "probe_host": "3.66.90.162",    "port": 443, "fn_sub": "DE", "subnets": ["155.133.230.0/24", "104.160.145.0/24"]},
    {"dcId": 2571, "code": "SE", "continent": "EU", "country": "SE", "city": "Stockholm", "region": "Stockholm, Sweden",    "ip": "16.170.128.119", "probe_host": "16.170.128.119", "port": 443, "fn_sub": "SE", "subnets": ["16.170.128.0/24", "155.133.252.0/24"]},
    {"dcId": 2572, "code": "IT", "continent": "EU", "country": "IT", "city": "Milan",     "region": "Milan, Italy",         "ip": "35.42.103.243",  "probe_host": "35.42.103.243",  "port": 443, "fn_sub": "IT", "subnets": ["35.42.103.0/24", "52.94.208.0/24"]},
    # Asia & Middle East
    {"dcId": 2124, "code": "JP", "continent": "AS", "country": "JP", "city": "Tokyo",     "region": "Tokyo, Japan",         "ip": "35.72.18.102",   "probe_host": "35.72.18.102",   "port": 443, "fn_sub": "TOK", "subnets": ["35.72.18.0/24", "104.160.150.0/24"]},
    {"dcId": 2125, "code": "KR", "continent": "AS", "country": "KR", "city": "Seoul",     "region": "Seoul, South Korea",   "ip": "104.160.141.1",  "probe_host": "35.72.18.106",   "port": 443, "fn_sub": "TOK", "subnets": ["104.160.141.0/24", "35.72.18.0/24"]},
    {"dcId": 2128, "code": "SG", "continent": "AS", "country": "SG", "city": "Singapore", "region": "Singapore",            "ip": "13.228.152.186", "probe_host": "13.228.152.186", "port": 443, "fn_sub": "SG",  "subnets": ["13.228.152.0/24", "104.160.142.0/24"]},
    {"dcId": 2631, "code": "TW", "continent": "AS", "country": "HK", "city": "Hong Kong", "region": "Hong Kong / Taiwan",   "ip": "43.213.153.131", "probe_host": "43.213.153.131", "port": 443, "fn_sub": "TW",  "subnets": ["43.213.153.0/24", "155.133.244.0/24"]},
    {"dcId": 3571, "code": "PH", "continent": "AS", "country": "PH", "city": "Manila",    "region": "Manila, Philippines",  "ip": "104.160.142.2",  "probe_host": "13.228.152.186", "port": 443, "fn_sub": "SG",  "subnets": ["104.160.142.0/24", "13.228.152.0/24"]},
    {"dcId": 3548, "code": "IN", "continent": "AS", "country": "IN", "city": "Mumbai",    "region": "Mumbai, India",        "ip": "3.109.26.178",   "probe_host": "3.109.26.178",   "port": 443, "fn_sub": "MUM", "subnets": ["3.109.26.0/24", "155.133.232.0/24"]},
    {"dcId": 3569, "code": "BH", "continent": "AS", "country": "SA", "city": "Bahrain",   "region": "Bahrain / Riyadh",     "ip": "34.18.160.3",    "probe_host": "34.18.160.3",    "port": 443, "fn_sub": "BAH", "subnets": ["34.18.160.0/24", "155.133.234.0/24"]},
    # Oceania & Africa
    {"dcId": 2119, "code": "AU", "continent": "OC", "country": "AU", "city": "Sydney",    "region": "Sydney, Australia",    "ip": "3.25.159.13",    "probe_host": "3.25.159.13",    "port": 443, "fn_sub": "SYD", "subnets": ["3.25.159.0/24", "104.160.151.0/24"]},
    {"dcId": 1468, "code": "ZA", "continent": "AF", "country": "ZA", "city": "Cape Town", "region": "Cape Town, S. Africa", "ip": "13.245.72.164",  "probe_host": "13.245.72.164",  "port": 443, "fn_sub": "ZA",  "subnets": ["13.245.72.0/24", "52.94.212.0/24"]},
]

# Note: launchers (steam.exe, EpicGamesLauncher.exe, RiotClientServices.exe) are intentionally
# excluded from extra_exes so IFEO/Firewall rules target actual game binaries cleanly.
KNOWN_GAME_PROFILES = {
    "fortnite": {
        "title": "Fortnite",
        "exe": "FortniteClient-Win64-Shipping.exe",
        "extra_exes": [
            "FortniteClient-Win64-Shipping_EAC_EOS.exe",
            "FortniteClient-Win64-Shipping_EAC.exe",
            "FortniteClient-Win64-Shipping_BE.exe",
        ],
        "ports": "UDP 9000-15999, 22222",
        "preferred_dcs": [2129, 2131, 2138, 3415, 2133, 2605, 2120],
        "subnets": ["3.237.229.0/24", "44.192.142.0/24", "18.88.1.0/24", "3.129.132.0/24", "78.12.119.0/24"],
    },
    "bloodstrike": {"title": "Blood Strike", "exe": "BloodStrike.exe", "extra_exes": [], "ports": "UDP 10000-20000 / TCP 443", "preferred_dcs": [2133, 3565, 2129, 2131, 2120], "subnets": ["104.160.131.0/24", "13.107.42.0/24"]},
    "valorant": {"title": "Valorant", "exe": "VALORANT-Win64-Shipping.exe", "extra_exes": ["VALORANT.exe"], "ports": "UDP 7000-8000 / TCP 443", "preferred_dcs": [2133, 3415, 3565, 2131, 2130, 2606], "subnets": ["104.160.131.0/24", "192.207.0.0/24"]},
    "lol": {"title": "League of Legends", "exe": "League of Legends.exe", "extra_exes": [], "ports": "UDP 5000-5500 / TCP 2099", "preferred_dcs": [2133, 2130, 3415, 2120, 3570], "subnets": ["104.160.131.0/24", "104.160.136.0/24"]},
    "teamfight_tactics": {"title": "Teamfight Tactics", "exe": "League of Legends.exe", "extra_exes": [], "ports": "UDP 5000-5500", "preferred_dcs": [2133, 2130, 3415], "subnets": ["104.160.131.0/24", "104.160.136.0/24"]},
    "cs2": {"title": "Counter-Strike 2", "exe": "cs2.exe", "extra_exes": ["csgo.exe"], "ports": "UDP 27015-27060", "preferred_dcs": [3565, 2129, 2130, 2131, 2607, 3570], "subnets": ["162.254.192.0/24", "162.254.193.0/24", "162.254.195.0/24", "155.133.249.0/24"]},
    "dota2": {"title": "Dota 2", "exe": "dota2.exe", "extra_exes": [], "ports": "UDP 27015-28999", "preferred_dcs": [2129, 2607, 2120, 3570], "subnets": ["162.254.192.0/24", "190.217.33.0/24", "155.133.249.0/24"]},
    "deadlock": {"title": "Deadlock", "exe": "project8.exe", "extra_exes": [], "ports": "UDP 27015-27060", "preferred_dcs": [2129, 2130, 2131], "subnets": ["162.254.192.0/24", "162.254.193.0/24"]},
    "overwatch": {"title": "Overwatch 2", "exe": "Overwatch.exe", "extra_exes": [], "ports": "UDP 26503-36503", "preferred_dcs": [2130, 2134, 2129, 2120], "subnets": ["24.105.30.0/24", "24.105.62.0/24", "37.244.28.0/24"]},
    "cod": {"title": "Call of Duty", "exe": "cod.exe", "extra_exes": ["cod22-cod.exe", "sp23-cod.exe"], "ports": "UDP 3074, 30000-45000", "preferred_dcs": [2133, 3565, 2129, 2131, 2130], "subnets": ["24.105.30.0/24", "24.105.62.0/24", "185.34.107.0/24"]},
    "apex": {"title": "Apex Legends", "exe": "r5apex.exe", "extra_exes": ["r5apex_dx12.exe"], "ports": "UDP 37005-38015", "preferred_dcs": [2129, 2131, 2130, 2120], "subnets": ["159.153.64.0/24", "159.153.92.0/24"]},
    "gta5": {"title": "GTA V / FiveM", "exe": "GTA5.exe", "extra_exes": ["FiveM.exe"], "ports": "UDP 6672, 30120", "preferred_dcs": [2133, 2129, 2131, 2130], "subnets": ["185.56.65.0/24", "192.81.241.0/24"]},
    "rocketleague": {"title": "Rocket League", "exe": "RocketLeague.exe", "extra_exes": [], "ports": "UDP 7000-9000", "preferred_dcs": [2129, 3565, 2131], "subnets": ["162.254.192.0/24"]},
    "roblox": {"title": "Roblox", "exe": "RobloxPlayerBeta.exe", "extra_exes": [], "ports": "UDP 49152-65535", "preferred_dcs": [2133, 3565, 2129, 2131, 2130], "subnets": ["128.116.0.0/24", "128.116.1.0/24", "128.116.5.0/24", "128.116.115.0/24"]},
    "minecraft": {"title": "Minecraft", "exe": "javaw.exe", "extra_exes": ["Minecraft.Windows.exe"], "ports": "TCP 25565 / UDP 19132", "preferred_dcs": [2130, 2129, 2133, 2135], "subnets": ["172.65.192.0/24", "172.65.208.0/24", "172.65.224.0/24"]},
    "pubg": {"title": "PUBG: Battlegrounds", "exe": "TslGame.exe", "extra_exes": ["TslGame_BE.exe"], "ports": "UDP 7000-7999", "preferred_dcs": [2129, 2131, 3559, 2120], "subnets": ["52.94.24.0/24", "52.95.164.0/24"]},
    "rust": {"title": "Rust", "exe": "RustClient.exe", "extra_exes": ["Rust.exe"], "ports": "UDP 28015-28083", "preferred_dcs": [2133, 2129, 2131, 2130], "subnets": ["162.254.192.0/24", "104.160.131.0/24"]},
    "escape_from_tarkov": {"title": "Escape from Tarkov", "exe": "EscapeFromTarkov.exe", "extra_exes": [], "ports": "UDP 17000-17100", "preferred_dcs": [2133, 2129, 2131, 2130], "subnets": ["92.223.0.0/24"]},
    "marvel_rivals": {"title": "Marvel Rivals", "exe": "Marvel-Win64-Shipping.exe", "extra_exes": ["Marvel.exe"], "ports": "UDP 10000-20000", "preferred_dcs": [2129, 2131, 3559], "subnets": ["13.107.42.0/24"]},
    "rainbow_six_siege": {"title": "Rainbow Six Siege", "exe": "RainbowSix.exe", "extra_exes": ["RainbowSix_Vulkan.exe"], "ports": "UDP 3074, 6015", "preferred_dcs": [2129, 2131, 2130], "subnets": ["13.107.42.0/24"]},
    "wow": {"title": "World of Warcraft", "exe": "Wow.exe", "extra_exes": ["WowClassic.exe"], "ports": "TCP/UDP 3724, 1119", "preferred_dcs": [2130, 2134, 2129], "subnets": ["24.105.30.0/24", "24.105.62.0/24", "137.221.105.0/24"]},
    "albion": {"title": "Albion Online", "exe": "Albion-Online.exe", "extra_exes": [], "ports": "UDP 5055-5058", "preferred_dcs": [2129, 2135, 2121, 2128], "subnets": ["5.188.125.0/24", "5.45.187.0/24"]},
    "path_of_exile": {"title": "Path of Exile", "exe": "PathOfExileSteam.exe", "extra_exes": ["PathOfExile.exe"], "ports": "TCP 20481, 6112", "preferred_dcs": [2129, 2131, 2605, 2120], "subnets": ["169.60.156.0/24", "159.122.190.0/24"]},
    "tibia": {"title": "Tibia", "exe": "client.exe", "extra_exes": [], "ports": "TCP 7171-7172", "preferred_dcs": [2133, 3565, 2129, 2120, 3529], "subnets": ["172.65.208.0/24", "172.65.224.0/24"]},
    "battlefield_v": {"title": "Battlefield 2042 / V", "exe": "bf2042.exe", "extra_exes": [], "ports": "UDP 3659, 14000-14016", "preferred_dcs": [2129, 2131, 2130], "subnets": ["159.153.64.0/24"]},
    "final_fantasy_xiv": {"title": "Final Fantasy XIV", "exe": "ffxiv_dx11.exe", "extra_exes": [], "ports": "TCP 54992-55551", "preferred_dcs": [2605, 2134, 2121, 2124], "subnets": ["204.2.29.0/24", "153.254.80.0/24"]},
    "brawlhalla": {"title": "Brawlhalla", "exe": "Brawlhalla.exe", "extra_exes": [], "ports": "UDP 23000-24000", "preferred_dcs": [3565, 2133, 2129], "subnets": ["104.160.131.0/24"]},
}

BACKGROUND_THROTTLE_TARGETS = [
    ("chrome.exe", "Google Chrome"),
    ("msedge.exe", "Microsoft Edge"),
    ("firefox.exe", "Mozilla Firefox"),
    ("opera.exe", "Opera Browser"),
    ("brave.exe", "Brave Browser"),
    ("steamwebhelper.exe", "Steam WebHelper"),
    ("epicwebhelper.exe", "Epic WebHelper"),
    ("onedrive.exe", "OneDrive Sync"),
    ("spotify.exe", "Spotify Client"),
    ("discord.exe", "Discord Client"),
    ("riotclientuxrender.exe", "Riot Client Renderer"),
]

# Each tweak is explicitly read from the live system and applied ONLY if checked by the user.
SYSTEM_TWEAKS = [
    ("game_ifeo_prio",       "Game Binary High Priority (IFEO)",         "Sets CpuPriorityClass=3, IoPriority=3, PagePriority=5 for active game binary only", True),
    ("game_dscp_qos",        "WFP QoS DSCP 46 Policy",                   "Tags active game outbound packets with Expedited Forwarding (DSCP 46)", True),
    ("network_throttling",   "Disable NDIS Network Throttling",          "NetworkThrottlingIndex = 0xFFFFFFFF under Multimedia\\SystemProfile", True),
    ("sys_responsiveness",   "SystemResponsiveness = 10%",               "Sets lowest non-clamped MMCSS background reservation (10 decimal)", True),
    ("win32_prio",           "Win32PrioritySeparation = 0x26",           "Short variable quantum with foreground priority boost", True),
    ("gamedvr_off",          "Disable GameDVR Capture",                  "Sets AppCaptureEnabled=0 and GameDVR_Enabled=0", True),
    ("game_mode_on",         "Enable Windows Game Mode",                 "Sets AllowAutoGameMode=1 and AutoGameModeEnabled=1", True),
    ("power_throttling_off", "Disable Background Power Throttling",      "PowerThrottlingOff = 1 for consistent clock response", True),
    ("tcp_nodelay",          "TCP NoDelay & Immediate ACK",              "TcpAckFrequency=1, TCPNoDelay=1, TcpDelAckTicks=0 on active NICs", True),
    ("tcp_low_latency",      "TCP Global Stack Tuning",                  "RSS on, FastOpen on, heuristics/ECN/timestamps off via netsh", True),
    ("ipv6_tunnels_off",     "Disable IPv6 Transition Tunnels",          "Disables 6to4, ISATAP, Teredo, and IP-HTTPS via netsh", True),
    ("eee_off",              "Disable Energy Efficient Ethernet (EEE)",  "Disables IEEE 802.3az / Green Ethernet PHY micro-sleep on NICs", True),
    ("bg_throttle",          "Throttle Background Web Helpers (IFEO)",   "Sets Idle CPU / Low IO priority for browsers, Spotify, Discord, webhelpers", False),
    ("nic_offloads_off",     "Disable NIC RSC/LSO/FlowControl (Latency)","Lowers packet batching latency; trades higher CPU usage under heavy traffic", False),
]


# ------------------------------------------------------------------
# PER-GAME DATACENTER TOPOLOGY RESOLVER
# ------------------------------------------------------------------
_DC_BY_ID = {dc["dcId"]: dc for dc in GLOBAL_DATACENTERS}

_FN_QOS_META = {
    "VA":   (2129, "VA", "NA", "US", "Ashburn",       "Virginia (NA-East)"),
    "OH":   (2138, "OH", "NA", "US", "Columbus",      "Ohio (NA-East)"),
    "TX":   (2131, "TX", "NA", "US", "Dallas",        "Dallas (NA-Central)"),
    "MX":   (3415, "MX", "NA", "MX", "Mexico City",   "Mexico City / QRO"),
    "IA":   (2139, "IA", "NA", "US", "Iowa",          "Iowa (NA-Central)"),
    "NCAL": (2605, "SJ", "NA", "US", "San Jose",      "N. California (NA-West)"),
    "OR":   (3559, "OR", "NA", "US", "Hillsboro",     "Oregon (NA-West)"),
    "SAO":  (2120, "BR", "SA", "BR", "Sao Paulo",     "Sao Paulo (Brazil)"),
    "CL":   (3570, "CL", "SA", "CL", "Santiago",      "Santiago (Chile)"),
    "DE":   (2121, "DE", "EU", "DE", "Frankfurt",     "Frankfurt (Europe)"),
    "GB":   (3529, "GB", "EU", "GB", "London",        "London (Europe)"),
    "FR":   (2122, "FR", "EU", "FR", "Paris",         "Paris (Europe)"),
    "SE":   (2571, "SE", "EU", "SE", "Stockholm",     "Stockholm (Europe)"),
    "IT":   (2572, "IT", "EU", "IT", "Milan",         "Milan (Europe)"),
    "BE":   (3901, "BE", "EU", "BE", "Brussels",      "Belgium (Europe)"),
    "TOK":  (2124, "JP", "AS", "JP", "Tokyo",         "Tokyo (Asia)"),
    "SG":   (2128, "SG", "AS", "SG", "Singapore",     "Singapore (Asia)"),
    "TW":   (2631, "TW", "AS", "TW", "Taiwan",        "Taiwan (Asia)"),
    "BAH":  (3569, "BH", "AS", "BH", "Bahrain",       "Bahrain (Middle East)"),
    "MUM":  (3548, "IN", "AS", "IN", "Mumbai",        "Mumbai (India)"),
    "IL":   (3902, "IL", "AS", "IL", "Tel Aviv",      "Tel Aviv (Middle East)"),
    "SYD":  (2119, "AU", "OC", "AU", "Sydney",        "Sydney (Oceania)"),
    "ZA":   (1468, "ZA", "AF", "ZA", "Cape Town",     "Cape Town (Africa)"),
}

# Verified Valve SDR relay overrides (NA SDR relays respond directly to ICMP/TCP)
_VALVE_SDR_OVERRIDES = {
    2135: ("162.254.192.2", "162.254.192.2", ["162.254.192.0/24"]),
    2129: ("162.254.192.2", "162.254.192.2", ["162.254.192.0/24", "44.192.142.0/24"]),
    2130: ("162.254.193.2", "162.254.193.2", ["162.254.193.0/24"]),
    2131: ("162.254.194.2", "162.254.194.2", ["162.254.194.0/24"]),
    2134: ("162.254.195.2", "162.254.195.2", ["162.254.195.0/24"]),
    2136: ("162.254.196.2", "162.254.196.2", ["162.254.196.0/24"]),
}

# Curated server datacenter ID sets per known game profile
GAME_DATACENTER_SETS = {
    "cs2":                ("SDR",   [2129, 3565, 2130, 2131, 2134, 2136, 2607, 2120, 3570, 2608, 3529, 2121, 3561, 3566, 2571, 2124, 2128, 2631, 3548, 3569, 2119, 1468]),
    "dota2":              ("SDR",   [2129, 2130, 2131, 2134, 2136, 2607, 2120, 3570, 2608, 2121, 3566, 2571, 2124, 2128, 2631, 3548, 3569, 2119, 1468]),
    "deadlock":           ("SDR",   [2129, 2130, 2131, 2134, 2136, 2120, 3570, 2121, 2571, 2124, 2128, 2119]),
    "valorant":           ("Riot",  [2133, 3565, 2129, 2131, 2130, 3415, 2605, 2134, 2606, 2120, 3570, 3529, 2121, 2122, 3561, 3566, 2571, 2124, 2125, 2128, 2631, 3571, 3548, 3569, 2119, 1468]),
    "lol":                ("Riot",  [2133, 2130, 3415, 2131, 2605, 2120, 3570, 2121, 3566, 2124, 2125, 2128, 2631, 3571, 3569, 2119]),
    "teamfight_tactics":  ("Riot",  [2133, 2130, 3415, 2131, 2120, 3570, 2121, 2124, 2125, 2128, 2119]),
    "bloodstrike":        ("NetEase",[2133, 3565, 2129, 2131, 3415, 2120, 3570, 2121, 3529, 2124, 2128, 3571, 2119]),
    "overwatch":          ("BNet",  [2130, 2134, 2129, 2131, 2120, 2121, 2122, 3529, 2124, 2125, 2128, 3569, 2119]),
    "wow":                ("BNet",  [2130, 2134, 2129, 2120, 2121, 2122, 2124, 2125, 2631, 2119]),
    "cod":                ("CoD",   [2133, 3565, 2129, 2131, 2130, 3415, 2134, 2136, 2120, 3570, 3529, 2121, 2122, 3561, 3566, 2124, 2128, 3569, 2119, 1468]),
    "apex":               ("EA",    [2129, 2131, 2130, 2139, 3559, 2135, 2120, 3529, 2121, 2124, 2128, 2631, 3569, 2119]),
    "battlefield_v":      ("EA",    [2129, 2131, 2130, 2605, 2120, 2121, 3529, 2124, 2128, 2119]),
    "roblox":             ("Roblox",[2133, 3565, 2129, 2131, 2130, 2135, 2605, 2134, 2136, 2120, 3529, 2121, 2122, 2124, 2128, 3548, 2119]),
    "minecraft":          ("MC",    [2130, 2129, 2133, 2135, 2131, 2134, 2137, 2120, 3529, 2121, 2122, 2124, 2128, 2119]),
    "gta5":               ("Cfx",   [2133, 2129, 2131, 2130, 2135, 2134, 2137, 2120, 3570, 3529, 2121, 2122, 3561, 2128, 2119]),
    "rocketleague":       ("RL",    [2129, 3565, 2131, 2130, 2605, 2134, 2120, 3529, 2121, 2122, 2124, 2128, 3569, 2119, 1468]),
    "pubg":               ("PUBG",  [2129, 2138, 2131, 3559, 2120, 2121, 2124, 2125, 2128, 2119]),
    "rust":               ("Rust",  [2133, 2129, 2131, 2130, 2135, 2134, 2136, 2120, 3529, 2121, 2122, 2128, 2119]),
    "escape_from_tarkov": ("EFT",   [2133, 2129, 2131, 2130, 2134, 2136, 2606, 2120, 3529, 2121, 3566, 2124, 2125, 2128, 3569, 2119]),
    "marvel_rivals":      ("MR",    [2129, 2131, 3559, 2120, 2121, 3566, 2124, 2128, 3569, 2119]),
    "rainbow_six_siege":  ("R6",    [2129, 2131, 2130, 2605, 2120, 3529, 2121, 2124, 2128, 3569, 2119, 1468]),
    "albion":             ("Albion",[2129, 2135, 2121, 2128]),
    "path_of_exile":      ("PoE",   [2129, 2131, 2605, 2137, 2120, 3529, 2121, 2122, 2572, 2124, 2128, 2119, 1468]),
    "tibia":              ("Tibia", [2133, 3565, 2129, 2120, 3529, 2121]),
    "final_fantasy_xiv":  ("FFXIV", [2605, 2134, 2121, 2124, 2119]),
    "brawlhalla":         ("Brawl", [3565, 2133, 2129, 2131, 2605, 2120, 2121, 2124, 2128, 3569, 2119]),
}


def get_datacenters_for_game(game_obj):
    """Returns the exact datacenter server list tailored to the selected game."""
    if not game_obj:
        return [dict(dc) for dc in GLOBAL_DATACENTERS]

    slug = (game_obj.get("slug") or "").lower()
    exe = (game_obj.get("exe") or "").lower()

    # Official 23 AWS QoS subregions for Fortnite
    if slug == "fortnite" or "fortnite" in exe:
        dcs = []
        for sub_key, info in FORTNITE_QOS_DATACENTERS.items():
            meta = _FN_QOS_META.get(sub_key)
            if not meta:
                continue
            dc_id, code, cont, country, city, region = meta
            ips = info["ips"]
            subnets = []
            for ip in ips:
                parts = ip.split(".")
                if len(parts) == 4:
                    sn = f"{parts[0]}.{parts[1]}.{parts[2]}.0/24"
                    if sn not in subnets:
                        subnets.append(sn)
            dcs.append({
                "dcId": dc_id,
                "code": code,
                "continent": cont,
                "country": country,
                "city": city,
                "region": region,
                "ip": ips[0],
                "probe_host": ips[0],
                "port": int(info.get("port", 22222)),
                "fn_sub": sub_key,
                "subnets": subnets,
                "provider_tag": f"QoS:{sub_key}",
            })
        return dcs

    # Profiled game with curated datacenter set
    if slug in GAME_DATACENTER_SETS:
        tag, dc_ids = GAME_DATACENTER_SETS[slug]
        game_subnets = list(game_obj.get("subnets", []))
        out = []
        for did in dc_ids:
            base = _DC_BY_ID.get(did)
            if not base:
                continue
            dc = dict(base)
            dc["subnets"] = list(base.get("subnets", []))
            dc["provider_tag"] = tag
            if tag == "SDR" and did in _VALVE_SDR_OVERRIDES:
                ip, ph, sdr_sn = _VALVE_SDR_OVERRIDES[did]
                dc["ip"] = ip
                dc["probe_host"] = ph
                dc["subnets"] = list(sdr_sn) + [s for s in dc["subnets"] if s not in sdr_sn]
            elif game_subnets and did in set(game_obj.get("preferred_dcs", [])):
                for gs in game_subnets:
                    if gs not in dc["subnets"]:
                        dc["subnets"].append(gs)
            out.append(dc)
        if out:
            return out

    # Fallback: full global 35-node matrix
    return [dict(dc) for dc in GLOBAL_DATACENTERS]
