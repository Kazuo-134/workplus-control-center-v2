from collections import deque
import ctypes
from ctypes import wintypes
from datetime import datetime
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from typing import Callable

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

PARENT_DIR = os.path.dirname(BASE_DIR)


def _find_ryzenadj() -> str:
    candidates = [
        os.path.join(BASE_DIR, "ryzenadj.exe"),
        os.path.join(PARENT_DIR, "ryzenadj.exe"),
        r"C:\RyzenAdj\ryzenadj.exe",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return candidates[0]


RYZENADJ_PATH = _find_ryzenadj()
APP_DIR = os.path.dirname(RYZENADJ_PATH) if os.path.exists(RYZENADJ_PATH) else BASE_DIR
CONFIG_PATH = os.path.join(
    os.environ.get("APPDATA", BASE_DIR),
    "WorkplusControlCenter",
    "booster_config.json",
)
POWERCFG_PATH = os.path.join(
    os.environ.get("SystemRoot", r"C:\Windows"), "System32", "powercfg.exe"
)
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
DRIFT_COOLDOWN_SEC = 3.0
DRIFT_BACKOFF_SEC = 30.0
APP_SCAN_INTERVAL_SEC = 2.5

MIN_WATT, MAX_WATT = 5, 65
MIN_TEMP, MAX_TEMP = 60, 100
ECO_MIN_WATT, ECO_MAX_WATT = 5, 15
ECO_MIN_TEMP, ECO_MAX_TEMP = 60, 75

POLL_OPTIONS = {
    "0.5s": 0.5,
    "1s": 1.0,
    "2s": 2.0,
    "3s": 3.0,
    "5s": 5.0,
}

BOOST_OPTIONS = {
    "Jangan ubah": -1,
    "Disabled (0)": 0,
    "Aggressive (2)": 2,
    "Efficient (3)": 3,
}
BOOST_VAL_TO_LABEL = {v: k for k, v in BOOST_OPTIONS.items()}

ECO_PRESETS = {
    "Ultra Eco": {
        "stapm": 6000,
        "fast": 8000,
        "slow": 6000,
        "apu": 6000,
        "temp": 62,
        "boost": 0,
        "short": "8/6W",
        "desc": "Word & baca dokumen",
    },
    "Eco Harian": {
        "stapm": 8000,
        "fast": 12000,
        "slow": 8000,
        "apu": 8000,
        "temp": 65,
        "boost": 0,
        "short": "12/8W",
        "desc": "Word + YouTube 1080p",
    },
    "Eco Responsif": {
        "stapm": 10000,
        "fast": 15000,
        "slow": 10000,
        "apu": 10000,
        "temp": 68,
        "boost": 0,
        "short": "15/10W",
        "desc": "Multitasking ringan maks 15W",
    },
}
AUTO_ECO_CHOICES = list(ECO_PRESETS.keys()) + ["Eco Kustom"]

PRESETS = {
    "Silent": {
        "stapm": 30000,
        "fast": 35000,
        "slow": 30000,
        "apu": 30000,
        "temp": 75,
        "boost": 0,
        "short": "35/30W",
        "tag": "QUIET",
    },
    "Balance": {
        "stapm": 35000,
        "fast": 45000,
        "slow": 35000,
        "apu": 35000,
        "temp": 80,
        "boost": 3,
        "short": "45/35W",
        "tag": "HYBRID",
    },
    "Turbo": {
        "stapm": 45000,
        "fast": 45000,
        "slow": 45000,
        "apu": 45000,
        "temp": 89,
        "boost": 2,
        "short": "45/45W",
        "tag": "MAX",
    },
}

DEFAULT_PROFILE = {
    "stapm": 54000,
    "fast": 55000,
    "slow": 44000,
    "apu": 54000,
    "temp": 100,
    "boost": 2,
}

DEFAULT_CUSTOM = {
    "stapm": 30,
    "fast": 45,
    "slow": 30,
    "apu": 30,
    "temp": 82,
    "boost": -1,
    "link_apu": True,
}

DEFAULT_ECO = {
    "tier": "Eco Harian",
    "custom_fast": 12,
    "custom_slow": 8,
    "custom_temp": 65,
    "custom_boost": 0,
    "auto_on_battery": True,
    "auto_restore_ac": True,
    "slow_poll": True,
}

DEFAULT_APP_PROFILES = {
    "enabled": True,
    "on_exit": "Kembalikan sebelumnya",
    "rules": [],
}
APP_PROFILE_MODES = ["Turbo", "Balance", "Silent", "Eco", "Custom", "Slot 1", "Slot 2", "Slot 3"]
APP_EXIT_ACTIONS = ["Kembalikan sebelumnya", "Reset Default", "Balance", "Silent", "Eco"]

ACCENT = "#00E5FF"
ACCENT_DIM = "#0B2430"
TURBO_ACCENT = "#FF2E54"
TURBO_DIM = "#2E0F1A"
SILENT_ACCENT = "#38BDF8"
SILENT_DIM = "#0C2234"
CUSTOM_ACCENT = "#B36BFF"
CUSTOM_DIM = "#211438"
ECO_ACCENT = "#00E699"
ECO_DIM = "#0A2A20"
OFF_ACCENT = "#64748B"
OFF_DIM = "#161D2A"
TEXT_MAIN = "#EEF4FF"
TEXT_MUTED = "#70819E"
COLOR_OK = "#00E699"
COLOR_WARN = "#FFB020"
COLOR_HOT = "#FF2E54"
COLOR_FAST = "#00E5FF"
COLOR_SLOW = "#FFB020"
COLOR_STAPM = "#00E699"


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) != 6:
        return (0, 229, 255)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def blend_hex(fg: str, bg: str, alpha: float) -> str:
    a = max(0.0, min(1.0, float(alpha)))
    r1, g1, b1 = _hex_to_rgb(fg)
    r2, g2, b2 = _hex_to_rgb(bg)
    r = int(round(r1 * a + r2 * (1.0 - a)))
    g = int(round(g1 * a + g2 * (1.0 - a)))
    b = int(round(b1 * a + b2 * (1.0 - a)))
    return f"#{r:02X}{g:02X}{b:02X}"


def hex_to_colorref(h: str) -> int:
    r, g, b = _hex_to_rgb(h)
    return (b << 16) | (g << 8) | r


def clamp_int(val: int | float | str, lo: int, hi: int) -> int:
    try:
        num = int(round(float(val)))
    except (ValueError, TypeError):
        return lo
    return max(lo, min(hi, num))


def parse_metric(output: str, label: str) -> float | None:
    match = re.search(rf"\|\s*{re.escape(label)}\s*\|\s*([0-9]+(?:\.[0-9]+)?)", output)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def parse_info_output(output: str, latency_ms: int) -> dict:
    return {
        "temp_val": parse_metric(output, "THM VALUE CORE"),
        "temp_lim": parse_metric(output, "THM LIMIT CORE"),
        "stapm_val": parse_metric(output, "STAPM VALUE"),
        "stapm_lim": parse_metric(output, "STAPM LIMIT"),
        "fast_val": parse_metric(output, "PPT VALUE FAST"),
        "fast_lim": parse_metric(output, "PPT LIMIT FAST"),
        "slow_val": parse_metric(output, "PPT VALUE SLOW"),
        "slow_lim": parse_metric(output, "PPT LIMIT SLOW"),
        "apu_lim": parse_metric(output, "PPT LIMIT APU"),
        "latency_ms": latency_ms,
    }


def temp_to_color(temp: float, limit: float = 95.0) -> str:
    if temp >= max(84.0, limit - 2.0) or temp >= 86.0:
        return COLOR_HOT
    if temp >= max(75.0, limit - 8.0) or temp >= 77.0:
        return COLOR_WARN
    return ACCENT


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", wintypes.BYTE),
        ("BatteryFlag", wintypes.BYTE),
        ("BatteryLifePercent", wintypes.BYTE),
        ("SystemStatusFlag", wintypes.BYTE),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


def get_battery_status() -> dict:
    try:
        sps = SYSTEM_POWER_STATUS()
        ok = ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps))
        if not ok:
            return {
                "ac_online": None,
                "percent": None,
                "life_sec": None,
                "charging": False,
                "has_battery": False,
                "saver_on": False,
            }
        ac = int(sps.ACLineStatus)
        ac_online = ac if ac in (0, 1) else None
        pct = int(sps.BatteryLifePercent)
        percent = pct if 0 <= pct <= 100 else None
        life = int(sps.BatteryLifeTime)
        life_sec = life if life not in (0xFFFFFFFF, 0) else None
        flag = int(sps.BatteryFlag)
        has_battery = not (flag != 255 and (flag & 128) != 0)
        charging = flag != 255 and (flag & 8) != 0
        saver_on = int(sps.SystemStatusFlag) == 1
        return {
            "ac_online": ac_online,
            "percent": percent,
            "life_sec": life_sec,
            "charging": charging,
            "has_battery": has_battery,
            "saver_on": saver_on,
        }
    except Exception:
        return {
            "ac_online": None,
            "percent": None,
            "life_sec": None,
            "charging": False,
            "has_battery": False,
            "saver_on": False,
        }


def format_duration(sec: int | None) -> str:
    if sec is None or sec <= 0:
        return "Menghitung..."
    hours, rem = divmod(sec, 3600)
    mins = rem // 60
    if hours > 0:
        return f"~{hours}j {mins}m"
    return f"~{mins}m"


def is_admin() -> bool:
    try:
        return ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        return False


TH32CS_SNAPPROCESS = 0x00000002
_INVALID_HANDLE = ctypes.c_void_p(-1).value


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


if sys.platform == "win32":
    _k32 = ctypes.windll.kernel32
    _k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    _k32.Process32FirstW.restype = wintypes.BOOL
    _k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    _k32.Process32NextW.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.CloseHandle.restype = wintypes.BOOL


def get_running_processes() -> dict[str, str]:
    if sys.platform != "win32":
        return {}
    snap = _k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == _INVALID_HANDLE:
        return {}
    procs: dict[str, str] = {}
    try:
        pe = PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = _k32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            name = pe.szExeFile.strip()
            if name:
                low = name.lower()
                if low not in procs:
                    procs[low] = name
            ok = _k32.Process32NextW(snap, ctypes.byref(pe))
    except Exception:
        return {}
    finally:
        _k32.CloseHandle(snap)
    return procs


# ---------- Pure Win32 System Tray ----------

if sys.platform == "win32":
    _T_LRESULT = ctypes.c_ssize_t
    _T_WNDPROC = ctypes.WINFUNCTYPE(
        _T_LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    )

    class _TRAY_GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    class _NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("hWnd", wintypes.HWND),
            ("uID", wintypes.UINT),
            ("uFlags", wintypes.UINT),
            ("uCallbackMessage", wintypes.UINT),
            ("hIcon", wintypes.HICON),
            ("szTip", wintypes.WCHAR * 128),
            ("dwState", wintypes.DWORD),
            ("dwStateMask", wintypes.DWORD),
            ("szInfo", wintypes.WCHAR * 256),
            ("uTimeoutOrVersion", wintypes.UINT),
            ("szInfoTitle", wintypes.WCHAR * 64),
            ("dwInfoFlags", wintypes.DWORD),
            ("guidItem", _TRAY_GUID),
            ("hBalloonIcon", wintypes.HICON),
        ]

    class _TRAY_WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", _T_WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    class _TRAY_BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    class _TRAY_ICONINFO(ctypes.Structure):
        _fields_ = [
            ("fIcon", wintypes.BOOL),
            ("xHotspot", wintypes.DWORD),
            ("yHotspot", wintypes.DWORD),
            ("hbmMask", wintypes.HBITMAP),
            ("hbmColor", wintypes.HBITMAP),
        ]


def _dist_to_seg(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    denom = vx * vx + vy * vy
    if denom == 0.0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, (wx * vx + wy * vy) / denom))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def _render_hex_icon_bgra(accent_hex: str, size: int = 32) -> bytes:
    ar, ag, ab = _hex_to_rgb(accent_hex)
    br, bg, bb = _hex_to_rgb("#080C14")
    cx = cy = (size - 1) / 2.0
    r = size * 0.43

    verts = [
        (cx + r * math.cos(math.radians(60 * i - 30)), cy + r * math.sin(math.radians(60 * i - 30)))
        for i in range(6)
    ]
    w_pts = [
        (cx - size * 0.20, cy - size * 0.12),
        (cx - size * 0.09, cy + size * 0.14),
        (cx, cy - size * 0.04),
        (cx + size * 0.09, cy + size * 0.14),
        (cx + size * 0.20, cy - size * 0.12),
    ]
    w_segs = [(w_pts[i], w_pts[i + 1]) for i in range(len(w_pts) - 1)]
    hex_segs = [(verts[i], verts[(i + 1) % 6]) for i in range(6)]

    buf = bytearray(size * size * 4)
    idx = 0
    for y in range(size):
        for x in range(size):
            px, py = float(x), float(y)
            inside = True
            min_edge = 999.0
            for (ax, ay), (bx, by) in hex_segs:
                cross = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
                if cross < 0.0:
                    inside = False
                d = _dist_to_seg(px, py, ax, ay, bx, by)
                if d < min_edge:
                    min_edge = d
            sdf = min_edge if inside else -min_edge
            fill_a = max(0.0, min(1.0, sdf + 0.9))
            if fill_a <= 0.0:
                idx += 4
                continue
            ring = max(0.0, min(1.0, 1.0 - max(0.0, abs(sdf - 1.3) - 1.0) / 1.1))
            min_w = min(_dist_to_seg(px, py, a[0], a[1], b[0], b[1]) for a, b in w_segs)
            w_cov = max(0.0, min(1.0, (1.55 - min_w) / 0.95)) if inside else 0.0
            fg = max(ring, w_cov)

            buf[idx] = int(round(bb * (1.0 - fg) + ab * fg))
            buf[idx + 1] = int(round(bg * (1.0 - fg) + ag * fg))
            buf[idx + 2] = int(round(br * (1.0 - fg) + ar * fg))
            buf[idx + 3] = int(round(fill_a * 255.0))
            idx += 4
    return bytes(buf)


class Win32SystemTray:
    _WM_TRAY_CALLBACK = 0x8000 + 41
    _WM_TRAY_UPDATE = 0x8000 + 42
    _WM_TRAY_BALLOON = 0x8000 + 43
    _WM_TRAY_QUIT = 0x8000 + 44

    _NIM_ADD = 0x00000000
    _NIM_MODIFY = 0x00000001
    _NIM_DELETE = 0x00000002

    _NIF_MESSAGE = 0x00000001
    _NIF_ICON = 0x00000002
    _NIF_TIP = 0x00000004
    _NIF_INFO = 0x00000010

    _NIIF_INFO = 0x00000001
    _NIIF_NOSOUND = 0x00000010

    _WM_DESTROY = 0x0002
    _WM_NULL = 0x0000
    _WM_LBUTTONUP = 0x0202
    _WM_LBUTTONDBLCLK = 0x0203
    _WM_RBUTTONUP = 0x0205
    _WM_CONTEXTMENU = 0x007B

    _MF_STRING = 0x0000
    _MF_GRAYED = 0x0001
    _MF_CHECKED = 0x0008
    _MF_SEPARATOR = 0x0800

    _TPM_RIGHTBUTTON = 0x0002
    _TPM_NONOTIFY = 0x0080
    _TPM_RETURNCMD = 0x0100

    _ID_OPEN = 1001
    _ID_ECO = 1010
    _ID_SILENT = 1011
    _ID_BALANCE = 1012
    _ID_TURBO = 1013
    _ID_RESET = 1014
    _ID_TOGGLE_ENGINE = 1020
    _ID_EXIT = 1099

    def __init__(self, on_open, on_action, on_exit):
        self._on_open = on_open
        self._on_action = on_action
        self._on_exit = on_exit
        self._lock = threading.Lock()
        self._ready_evt = threading.Event()
        self._started = False
        self._hwnd = None
        self._hinst = None
        self._cls_name = f"WorkplusTrayWndV2_{os.getpid()}"
        self._msg_taskbar_created = 0
        self._thread: threading.Thread | None = None
        self._wndproc_ref = None
        self._custom_ico = None
        self._owns_custom_ico = False
        self._icon_cache: dict[str, int] = {}
        self._pending_balloon: tuple[str, str] | None = None
        self._last_err = ""
        self._state = {
            "tip": "Workplus Control Center",
            "mode_label": "STANDBY",
            "accent": ACCENT,
            "engine_on": True,
            "active_name": None,
            "active_is_eco": False,
            "igpu_label": "",
        }
        if sys.platform == "win32":
            self._u32 = ctypes.WinDLL("user32")
            self._k32 = ctypes.WinDLL("kernel32")
            self._g32 = ctypes.WinDLL("gdi32")
            self._s32 = ctypes.WinDLL("shell32")
            self._bind_apis()

    def _bind_apis(self):
        self._k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        self._k32.GetModuleHandleW.restype = wintypes.HMODULE
        self._u32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
        self._u32.RegisterWindowMessageW.restype = wintypes.UINT
        self._u32.RegisterClassW.argtypes = [ctypes.POINTER(_TRAY_WNDCLASSW)]
        self._u32.RegisterClassW.restype = wintypes.ATOM
        self._u32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
        self._u32.UnregisterClassW.restype = wintypes.BOOL
        self._u32.CreateWindowExW.argtypes = [
            wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
        ]
        self._u32.CreateWindowExW.restype = wintypes.HWND
        self._u32.DestroyWindow.argtypes = [wintypes.HWND]
        self._u32.DestroyWindow.restype = wintypes.BOOL
        self._u32.DefWindowProcW.argtypes = [
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        ]
        self._u32.DefWindowProcW.restype = _T_LRESULT
        self._u32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT
        ]
        self._u32.GetMessageW.restype = ctypes.c_int
        self._u32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        self._u32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        self._u32.DispatchMessageW.restype = _T_LRESULT
        self._u32.PostMessageW.argtypes = [
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        ]
        self._u32.PostMessageW.restype = wintypes.BOOL
        self._u32.PostQuitMessage.argtypes = [ctypes.c_int]
        self._u32.CreatePopupMenu.argtypes = []
        self._u32.CreatePopupMenu.restype = wintypes.HMENU
        self._u32.AppendMenuW.argtypes = [
            wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR
        ]
        self._u32.AppendMenuW.restype = wintypes.BOOL
        self._u32.SetMenuDefaultItem.argtypes = [wintypes.HMENU, wintypes.UINT, wintypes.UINT]
        self._u32.SetMenuDefaultItem.restype = wintypes.BOOL
        self._u32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        self._u32.GetCursorPos.restype = wintypes.BOOL
        self._u32.SetForegroundWindow.argtypes = [wintypes.HWND]
        self._u32.SetForegroundWindow.restype = wintypes.BOOL
        self._u32.TrackPopupMenu.argtypes = [
            wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
            ctypes.c_int, wintypes.HWND, ctypes.c_void_p,
        ]
        self._u32.TrackPopupMenu.restype = wintypes.UINT
        self._u32.DestroyMenu.argtypes = [wintypes.HMENU]
        self._u32.DestroyMenu.restype = wintypes.BOOL
        self._u32.LoadImageW.argtypes = [
            wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        self._u32.LoadImageW.restype = wintypes.HANDLE
        self._u32.LoadIconW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
        self._u32.LoadIconW.restype = wintypes.HICON
        self._u32.CreateIconIndirect.argtypes = [ctypes.POINTER(_TRAY_ICONINFO)]
        self._u32.CreateIconIndirect.restype = wintypes.HICON
        self._u32.DestroyIcon.argtypes = [wintypes.HICON]
        self._u32.DestroyIcon.restype = wintypes.BOOL
        self._u32.GetDC.argtypes = [wintypes.HWND]
        self._u32.GetDC.restype = wintypes.HDC
        self._u32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        self._u32.ReleaseDC.restype = ctypes.c_int
        self._g32.CreateDIBSection.argtypes = [
            wintypes.HDC, ctypes.POINTER(_TRAY_BITMAPINFOHEADER), wintypes.UINT,
            ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD,
        ]
        self._g32.CreateDIBSection.restype = wintypes.HBITMAP
        self._g32.CreateBitmap.argtypes = [
            ctypes.c_int, ctypes.c_int, wintypes.UINT, wintypes.UINT, ctypes.c_void_p
        ]
        self._g32.CreateBitmap.restype = wintypes.HBITMAP
        self._g32.DeleteObject.argtypes = [wintypes.HANDLE]
        self._g32.DeleteObject.restype = wintypes.BOOL
        self._s32.Shell_NotifyIconW.argtypes = [
            wintypes.DWORD, ctypes.POINTER(_NOTIFYICONDATAW)
        ]
        self._s32.Shell_NotifyIconW.restype = wintypes.BOOL

    def _load_logo_ico(self):
        for path in (
            os.path.join(BASE_DIR, "logo.ico"),
            os.path.join(APP_DIR, "logo.ico"),
            os.path.join(PARENT_DIR, "logo.ico"),
        ):
            if os.path.exists(path):
                h = self._u32.LoadImageW(None, path, 1, 0, 0, 0x0010 | 0x0040)
                if h:
                    self._custom_ico = h
                    self._owns_custom_ico = True
                    return

    def _get_hicon(self, accent_hex: str):
        if self._custom_ico:
            return self._custom_ico
        key = accent_hex.upper()
        if key in self._icon_cache:
            return self._icon_cache[key]
        hicon = None
        hdc = self._u32.GetDC(None)
        try:
            bmi = _TRAY_BITMAPINFOHEADER()
            bmi.biSize = ctypes.sizeof(_TRAY_BITMAPINFOHEADER)
            bmi.biWidth = 32
            bmi.biHeight = -32
            bmi.biPlanes = 1
            bmi.biBitCount = 32
            bmi.biCompression = 0
            bmi.biSizeImage = 32 * 32 * 4
            bits = ctypes.c_void_p()
            hbm_color = self._g32.CreateDIBSection(
                hdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0
            )
            if hbm_color and bits.value:
                pixels = _render_hex_icon_bgra(key, 32)
                ctypes.memmove(bits.value, pixels, len(pixels))
                mask_buf = bytes(32 * 4)
                hbm_mask = self._g32.CreateBitmap(32, 32, 1, 1, mask_buf)
                if hbm_mask:
                    ii = _TRAY_ICONINFO(1, 0, 0, hbm_mask, hbm_color)
                    hicon = self._u32.CreateIconIndirect(ctypes.byref(ii))
                    self._g32.DeleteObject(hbm_mask)
                self._g32.DeleteObject(hbm_color)
        except Exception:
            hicon = None
        finally:
            if hdc:
                self._u32.ReleaseDC(None, hdc)
        if hicon:
            self._icon_cache[key] = hicon
            return hicon
        return self._u32.LoadIconW(None, ctypes.c_void_p(32512))

    def _build_nid(self, hwnd, flags: int, state: dict) -> _NOTIFYICONDATAW:
        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = flags
        nid.uCallbackMessage = self._WM_TRAY_CALLBACK
        if flags & self._NIF_ICON:
            nid.hIcon = self._get_hicon(state["accent"])
        if flags & self._NIF_TIP:
            nid.szTip = state["tip"][:127]
        return nid

    def _add_icon(self, hwnd) -> bool:
        with self._lock:
            state = dict(self._state)
        nid = self._build_nid(
            hwnd, self._NIF_MESSAGE | self._NIF_ICON | self._NIF_TIP, state
        )
        return bool(self._s32.Shell_NotifyIconW(self._NIM_ADD, ctypes.byref(nid)))

    def _modify_icon(self, hwnd):
        with self._lock:
            state = dict(self._state)
        nid = self._build_nid(hwnd, self._NIF_ICON | self._NIF_TIP, state)
        self._s32.Shell_NotifyIconW(self._NIM_MODIFY, ctypes.byref(nid))

    def _send_balloon(self, hwnd):
        with self._lock:
            info = self._pending_balloon
            self._pending_balloon = None
        if not info:
            return
        title, msg = info
        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = self._NIF_INFO
        nid.szInfoTitle = title[:63]
        nid.szInfo = msg[:255]
        nid.dwInfoFlags = self._NIIF_INFO | self._NIIF_NOSOUND
        self._s32.Shell_NotifyIconW(self._NIM_MODIFY, ctypes.byref(nid))

    def _show_menu(self, hwnd):
        with self._lock:
            st = dict(self._state)
        hmenu = self._u32.CreatePopupMenu()
        if not hmenu:
            return
        cmd = 0
        try:
            en = bool(st["engine_on"])
            an = st["active_name"]
            is_eco = bool(st["active_is_eco"])
            m_flags = self._MF_STRING if en else (self._MF_STRING | self._MF_GRAYED)

            self._u32.AppendMenuW(
                hmenu, self._MF_STRING | self._MF_GRAYED, 0, f"Workplus • {st['mode_label']}"
            )
            if st.get("igpu_label"):
                self._u32.AppendMenuW(
                    hmenu, self._MF_STRING | self._MF_GRAYED, 0, f"iGPU: {st['igpu_label']}"
                )
            self._u32.AppendMenuW(hmenu, self._MF_STRING, self._ID_OPEN, "Buka Control Center")
            self._u32.SetMenuDefaultItem(hmenu, self._ID_OPEN, 0)
            self._u32.AppendMenuW(hmenu, self._MF_SEPARATOR, 0, None)

            def _item(cmd_id: int, text: str, checked: bool = False):
                flags = m_flags | (self._MF_CHECKED if (en and checked) else 0)
                self._u32.AppendMenuW(hmenu, flags, cmd_id, text)

            _item(self._ID_ECO, "Mode Eco (5–15W)", is_eco)
            _item(self._ID_SILENT, "Mode Silent (35/30W)", (not is_eco) and an == "Silent")
            _item(self._ID_BALANCE, "Mode Balance (45/35W)", (not is_eco) and an == "Balance")
            _item(self._ID_TURBO, "Mode Turbo (45/45W)", (not is_eco) and an == "Turbo")
            self._u32.AppendMenuW(hmenu, m_flags, self._ID_RESET, "Reset Default Advan")
            self._u32.AppendMenuW(hmenu, self._MF_SEPARATOR, 0, None)

            eng_flags = self._MF_STRING | (self._MF_CHECKED if en else 0)
            self._u32.AppendMenuW(hmenu, eng_flags, self._ID_TOGGLE_ENGINE, "Engine ON")
            self._u32.AppendMenuW(hmenu, self._MF_SEPARATOR, 0, None)
            self._u32.AppendMenuW(hmenu, self._MF_STRING, self._ID_EXIT, "Keluar (Exit)")

            pt = wintypes.POINT()
            self._u32.GetCursorPos(ctypes.byref(pt))
            self._u32.SetForegroundWindow(hwnd)
            cmd = self._u32.TrackPopupMenu(
                hmenu,
                self._TPM_RIGHTBUTTON | self._TPM_NONOTIFY | self._TPM_RETURNCMD,
                pt.x,
                pt.y,
                0,
                hwnd,
                None,
            )
            self._u32.PostMessageW(hwnd, self._WM_NULL, 0, 0)
        finally:
            self._u32.DestroyMenu(hmenu)

        if cmd == self._ID_OPEN:
            self._on_open()
        elif cmd == self._ID_ECO:
            self._on_action("eco")
        elif cmd == self._ID_SILENT:
            self._on_action("Silent")
        elif cmd == self._ID_BALANCE:
            self._on_action("Balance")
        elif cmd == self._ID_TURBO:
            self._on_action("Turbo")
        elif cmd == self._ID_RESET:
            self._on_action("reset")
        elif cmd == self._ID_TOGGLE_ENGINE:
            self._on_action("toggle_engine")
        elif cmd == self._ID_EXIT:
            self._on_exit()

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == self._WM_TRAY_CALLBACK:
                ev = lparam & 0xFFFF
                if ev in (self._WM_LBUTTONUP, self._WM_LBUTTONDBLCLK):
                    self._on_open()
                elif ev in (self._WM_RBUTTONUP, self._WM_CONTEXTMENU):
                    self._show_menu(hwnd)
                return 0
            if msg == self._WM_TRAY_UPDATE:
                self._modify_icon(hwnd)
                return 0
            if msg == self._WM_TRAY_BALLOON:
                self._send_balloon(hwnd)
                return 0
            if msg == self._WM_TRAY_QUIT:
                nid = _NOTIFYICONDATAW()
                nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
                nid.hWnd = hwnd
                nid.uID = 1
                self._s32.Shell_NotifyIconW(self._NIM_DELETE, ctypes.byref(nid))
                self._u32.DestroyWindow(hwnd)
                return 0
            if self._msg_taskbar_created and msg == self._msg_taskbar_created:
                self._add_icon(hwnd)
                return 0
            if msg == self._WM_DESTROY:
                self._u32.PostQuitMessage(0)
                return 0
        except Exception:
            pass
        return self._u32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _run_thread(self):
        try:
            self._hinst = self._k32.GetModuleHandleW(None)
            self._msg_taskbar_created = self._u32.RegisterWindowMessageW("TaskbarCreated")
            self._load_logo_ico()

            self._wndproc_ref = _T_WNDPROC(self._wndproc)
            wc = _TRAY_WNDCLASSW()
            wc.lpfnWndProc = self._wndproc_ref
            wc.hInstance = self._hinst
            wc.lpszClassName = self._cls_name
            self._u32.RegisterClassW(ctypes.byref(wc))

            hwnd = self._u32.CreateWindowExW(
                0, self._cls_name, "WorkplusTrayMsgWndV2", 0,
                0, 0, 0, 0, None, None, self._hinst, None,
            )
            if not hwnd:
                self._last_err = f"CreateWindowExW gagal (err={self._k32.GetLastError()})"
                return
            self._hwnd = hwnd
            if self._add_icon(hwnd):
                self._started = True
            else:
                self._last_err = f"Shell_NotifyIconW gagal (err={self._k32.GetLastError()})"
        except Exception as e:
            self._last_err = f"{type(e).__name__}: {e}"
        finally:
            self._ready_evt.set()

        if not self._hwnd:
            return
        msg = wintypes.MSG()
        while True:
            ret = self._u32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret <= 0:
                break
            self._u32.TranslateMessage(ctypes.byref(msg))
            self._u32.DispatchMessageW(ctypes.byref(msg))

        self._hwnd = None
        try:
            self._u32.UnregisterClassW(self._cls_name, self._hinst)
        except Exception:
            pass
        for h in self._icon_cache.values():
            try:
                self._u32.DestroyIcon(h)
            except Exception:
                pass
        self._icon_cache.clear()
        if self._owns_custom_ico and self._custom_ico:
            try:
                self._u32.DestroyIcon(self._custom_ico)
            except Exception:
                pass
            self._custom_ico = None

    def start(self, timeout: float = 2.0) -> bool:
        if sys.platform != "win32":
            return False
        self._thread = threading.Thread(target=self._run_thread, daemon=True)
        self._thread.start()
        self._ready_evt.wait(timeout)
        return self._started

    def update_state(
        self,
        tip: str,
        mode_label: str,
        accent: str,
        engine_on: bool,
        active_name: str | None,
        active_is_eco: bool,
        igpu_label: str = "",
    ):
        new_st = {
            "tip": tip[:127],
            "mode_label": mode_label,
            "accent": accent,
            "engine_on": engine_on,
            "active_name": active_name,
            "active_is_eco": active_is_eco,
            "igpu_label": igpu_label,
        }
        with self._lock:
            if new_st == self._state:
                return
            self._state = new_st
        if self._hwnd:
            self._u32.PostMessageW(self._hwnd, self._WM_TRAY_UPDATE, 0, 0)

    def notify(self, title: str, msg: str):
        if not self._hwnd:
            return
        with self._lock:
            self._pending_balloon = (title, msg)
        self._u32.PostMessageW(self._hwnd, self._WM_TRAY_BALLOON, 0, 0)

    def stop(self):
        hwnd = self._hwnd
        if hwnd:
            self._u32.PostMessageW(hwnd, self._WM_TRAY_QUIT, 0, 0)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)


# ---------- Pure ctypes Radeon iGPU Monitor (AMD ADL2 + Windows PDH) ----------

if sys.platform == "win32":
    _IGPU_MALLOC_CB = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_int)

    class _IGPU_AdapterInfo(ctypes.Structure):
        _fields_ = [
            ("iSize", ctypes.c_int),
            ("iAdapterIndex", ctypes.c_int),
            ("strUDID", ctypes.c_char * 256),
            ("iBusNumber", ctypes.c_int),
            ("iDeviceNumber", ctypes.c_int),
            ("iFunctionNumber", ctypes.c_int),
            ("iVendorID", ctypes.c_int),
            ("strAdapterName", ctypes.c_char * 256),
            ("strDisplayName", ctypes.c_char * 256),
            ("iPresent", ctypes.c_int),
            ("iExist", ctypes.c_int),
            ("strDriverPath", ctypes.c_char * 256),
            ("strDriverPathExt", ctypes.c_char * 256),
            ("strPNPString", ctypes.c_char * 256),
            ("iOSDisplayIndex", ctypes.c_int),
        ]

    class _IGPU_ADLSingleSensor(ctypes.Structure):
        _fields_ = [("supported", ctypes.c_int), ("value", ctypes.c_int)]

    class _IGPU_ADLPMLogDataOutput(ctypes.Structure):
        _fields_ = [("size", ctypes.c_int), ("sensors", _IGPU_ADLSingleSensor * 256)]

    class _IGPU_PDH_VAL(ctypes.Structure):
        _fields_ = [("CStatus", wintypes.DWORD), ("doubleValue", ctypes.c_double)]

    class _IGPU_PDH_ITEM(ctypes.Structure):
        _fields_ = [("szName", wintypes.LPWSTR), ("FmtValue", _IGPU_PDH_VAL)]


class RadeonIgpuMonitor:
    _PDH_MORE_DATA = 0x800007D2
    _PDH_FMT_DOUBLE = 0x00000200

    _ID_CLK_GFXCLK = 1
    _ID_CLK_MEMCLK = 2
    _ID_CLK_SOCCLK = 3
    _ID_ACTIVITY_GFX = 19
    _ID_ASIC_POWER = 23
    _ID_TEMP_GFX = 28
    _ID_TEMP_SOC = 29

    def __init__(self):
        self._lock = threading.Lock()
        self._inited = False
        self._adl = None
        self._adl_ctx = None
        self._adl_idx = None
        self._adl_malloc_cb = None
        self._pdh = None
        self._pdh_hq = None
        self._hc_eng = None
        self._hc_ded = None
        self._hc_shr = None
        self._pdh_primed = False
        self._pdh_last_ts = 0.0
        self._pdh_cache = {
            "load": None,
            "vram_ded_mb": None,
            "vram_shr_mb": None,
        }

    def _init_adl(self):
        adl_path = r"C:\Windows\System32\atiadlxx.dll"
        if not os.path.exists(adl_path):
            return
        try:
            adl = ctypes.CDLL(adl_path)
            msvcrt = ctypes.CDLL("msvcrt")
            msvcrt.malloc.argtypes = [ctypes.c_size_t]
            msvcrt.malloc.restype = ctypes.c_void_p
            cb = _IGPU_MALLOC_CB(lambda sz: msvcrt.malloc(sz) if sz > 0 else 0)

            adl.ADL2_Main_Control_Create.argtypes = [
                _IGPU_MALLOC_CB, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)
            ]
            adl.ADL2_Main_Control_Create.restype = ctypes.c_int
            adl.ADL2_Main_Control_Destroy.argtypes = [ctypes.c_void_p]
            adl.ADL2_Main_Control_Destroy.restype = ctypes.c_int
            adl.ADL2_Adapter_NumberOfAdapters_Get.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)
            ]
            adl.ADL2_Adapter_NumberOfAdapters_Get.restype = ctypes.c_int
            adl.ADL2_Adapter_AdapterInfo_Get.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int
            ]
            adl.ADL2_Adapter_AdapterInfo_Get.restype = ctypes.c_int
            if not hasattr(adl, "ADL2_New_QueryPMLogData_Get"):
                return
            adl.ADL2_New_QueryPMLogData_Get.argtypes = [
                ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(_IGPU_ADLPMLogDataOutput)
            ]
            adl.ADL2_New_QueryPMLogData_Get.restype = ctypes.c_int

            ctx = ctypes.c_void_p()
            if adl.ADL2_Main_Control_Create(cb, 1, ctypes.byref(ctx)) != 0 or not ctx.value:
                return

            num = ctypes.c_int(0)
            adl.ADL2_Adapter_NumberOfAdapters_Get(ctx, ctypes.byref(num))
            if num.value <= 0:
                adl.ADL2_Main_Control_Destroy(ctx)
                return

            arr = (_IGPU_AdapterInfo * num.value)()
            if adl.ADL2_Adapter_AdapterInfo_Get(ctx, arr, ctypes.sizeof(arr)) != 0:
                adl.ADL2_Main_Control_Destroy(ctx)
                return

            idx_pick = None
            fallback_idx = None
            seen = set()
            for a in arr:
                key = (a.iBusNumber, a.iDeviceNumber, a.iFunctionNumber)
                if key in seen:
                    continue
                seen.add(key)
                if fallback_idx is None:
                    fallback_idx = int(a.iAdapterIndex)
                name = a.strAdapterName.decode("utf-8", "ignore").lower()
                if "radeon" in name or a.iVendorID in (1002, 0x1002):
                    idx_pick = int(a.iAdapterIndex)
                    break

            target_idx = idx_pick if idx_pick is not None else fallback_idx
            if target_idx is None:
                adl.ADL2_Main_Control_Destroy(ctx)
                return

            self._adl_malloc_cb = cb
            self._adl = adl
            self._adl_ctx = ctx
            self._adl_idx = target_idx
        except Exception:
            self._adl = None
            self._adl_ctx = None
            self._adl_idx = None

    def _init_pdh(self):
        try:
            pdh = ctypes.WinDLL("pdh")
            pdh.PdhOpenQueryW.argtypes = [
                wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(wintypes.HANDLE)
            ]
            pdh.PdhOpenQueryW.restype = ctypes.c_uint32
            pdh.PdhAddEnglishCounterW.argtypes = [
                wintypes.HANDLE, wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(wintypes.HANDLE)
            ]
            pdh.PdhAddEnglishCounterW.restype = ctypes.c_uint32
            pdh.PdhCollectQueryData.argtypes = [wintypes.HANDLE]
            pdh.PdhCollectQueryData.restype = ctypes.c_uint32
            pdh.PdhGetFormattedCounterArrayW.argtypes = [
                wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
            ]
            pdh.PdhGetFormattedCounterArrayW.restype = ctypes.c_uint32
            pdh.PdhCloseQuery.argtypes = [wintypes.HANDLE]
            pdh.PdhCloseQuery.restype = ctypes.c_uint32

            hq = wintypes.HANDLE()
            if pdh.PdhOpenQueryW(None, 0, ctypes.byref(hq)) != 0:
                return

            hc_eng = wintypes.HANDLE()
            hc_ded = wintypes.HANDLE()
            hc_shr = wintypes.HANDLE()
            ok_e = pdh.PdhAddEnglishCounterW(
                hq, r"\GPU Engine(*)\Utilization Percentage", 0, ctypes.byref(hc_eng)
            ) == 0
            ok_d = pdh.PdhAddEnglishCounterW(
                hq, r"\GPU Adapter Memory(*)\Dedicated Usage", 0, ctypes.byref(hc_ded)
            ) == 0
            ok_s = pdh.PdhAddEnglishCounterW(
                hq, r"\GPU Adapter Memory(*)\Shared Usage", 0, ctypes.byref(hc_shr)
            ) == 0
            if not (ok_e or ok_d or ok_s):
                pdh.PdhCloseQuery(hq)
                return

            self._pdh = pdh
            self._pdh_hq = hq
            self._hc_eng = hc_eng if ok_e else None
            self._hc_ded = hc_ded if ok_d else None
            self._hc_shr = hc_shr if ok_s else None
        except Exception:
            self._pdh = None
            self._pdh_hq = None

    def _ensure_init(self):
        if self._inited:
            return
        self._inited = True
        if sys.platform != "win32":
            return
        self._init_adl()
        self._init_pdh()

    def _read_adl(self) -> dict:
        res = {}
        if not self._adl or not self._adl_ctx or self._adl_idx is None:
            return res
        try:
            out = _IGPU_ADLPMLogDataOutput()
            out.size = ctypes.sizeof(out)
            if self._adl.ADL2_New_QueryPMLogData_Get(self._adl_ctx, self._adl_idx, ctypes.byref(out)) != 0:
                return res

            def _get(sid: int):
                s = out.sensors[sid]
                return int(s.value) if s.supported else None

            res["gfx_clk"] = _get(self._ID_CLK_GFXCLK)
            res["mem_clk"] = _get(self._ID_CLK_MEMCLK)
            res["soc_clk"] = _get(self._ID_CLK_SOCCLK)
            res["adl_load"] = _get(self._ID_ACTIVITY_GFX)
            res["asic_pwr"] = _get(self._ID_ASIC_POWER)
            res["temp"] = _get(self._ID_TEMP_GFX)
            res["soc_temp"] = _get(self._ID_TEMP_SOC)
        except Exception:
            pass
        return res

    def _pdh_read_arr(self, hc) -> list[tuple[str, float]]:
        if not hc or not self._pdh:
            return []
        bsz = wintypes.DWORD(0)
        cnt = wintypes.DWORD(0)
        rc = self._pdh.PdhGetFormattedCounterArrayW(
            hc, self._PDH_FMT_DOUBLE, ctypes.byref(bsz), ctypes.byref(cnt), None
        )
        if rc != self._PDH_MORE_DATA or bsz.value == 0:
            return []
        buf = ctypes.create_string_buffer(bsz.value)
        rc = self._pdh.PdhGetFormattedCounterArrayW(
            hc, self._PDH_FMT_DOUBLE, ctypes.byref(bsz), ctypes.byref(cnt), buf
        )
        if rc != 0:
            return []
        arr = ctypes.cast(buf, ctypes.POINTER(_IGPU_PDH_ITEM))
        out = []
        for i in range(cnt.value):
            it = arr[i]
            if it.FmtValue.CStatus in (0, 1):
                out.append((it.szName or "", float(it.FmtValue.doubleValue)))
        return out

    def _read_pdh(self):
        if not self._pdh or not self._pdh_hq:
            return
        now = time.monotonic()
        if self._pdh_primed and (now - self._pdh_last_ts) < 1.0:
            return
        self._pdh_last_ts = now
        try:
            if self._pdh.PdhCollectQueryData(self._pdh_hq) != 0:
                return
            ded = self._pdh_read_arr(self._hc_ded)
            shr = self._pdh_read_arr(self._hc_shr)
            target_luid = ""
            best_name = ""
            if ded:
                best_name, best_val = max(ded, key=lambda x: x[1])
                self._pdh_cache["vram_ded_mb"] = round(best_val / 1048576.0, 1)
                m = re.search(r"(luid_0x[0-9a-fA-F]+_0x[0-9a-fA-F]+)", best_name)
                if m:
                    target_luid = m.group(1).lower()
            if shr:
                picked_shr = None
                if best_name:
                    for n, v in shr:
                        if n.lower() == best_name.lower():
                            picked_shr = v
                            break
                if picked_shr is None:
                    picked_shr = max(shr, key=lambda x: x[1])[1]
                self._pdh_cache["vram_shr_mb"] = round(picked_shr / 1048576.0, 1)
            if self._pdh_primed and self._hc_eng:
                eng = self._pdh_read_arr(self._hc_eng)
                by_type: dict[str, float] = {}
                for n, v in eng:
                    if target_luid and target_luid not in n.lower():
                        continue
                    m = re.search(r"engtype_([^_]+)", n)
                    k = m.group(1) if m else "other"
                    by_type[k] = by_type.get(k, 0.0) + max(0.0, v)
                self._pdh_cache["load"] = round(min(100.0, max(by_type.values())), 1) if by_type else 0.0
            self._pdh_primed = True
        except Exception:
            pass

    def read(self) -> dict:
        with self._lock:
            self._ensure_init()
            adl = self._read_adl()
            self._read_pdh()
            adl_load = adl.get("adl_load")
            pdh_load = self._pdh_cache.get("load")
            if adl_load is not None and (adl_load > 0 or pdh_load is None or pdh_load < 1.0):
                load = float(adl_load)
            else:
                load = pdh_load
            v_ded = self._pdh_cache.get("vram_ded_mb")
            v_shr = self._pdh_cache.get("vram_shr_mb")
            available = any(
                v is not None
                for v in (adl.get("temp"), adl.get("gfx_clk"), load, v_ded, adl.get("asic_pwr"))
            )
            return {
                "available": available,
                "temp": adl.get("temp"),
                "soc_temp": adl.get("soc_temp"),
                "gfx_clk": adl.get("gfx_clk"),
                "mem_clk": adl.get("mem_clk"),
                "load": load,
                "asic_pwr": adl.get("asic_pwr"),
                "vram_ded_mb": v_ded,
                "vram_shr_mb": v_shr,
            }

    def close(self):
        with self._lock:
            if self._adl and self._adl_ctx:
                try:
                    self._adl.ADL2_Main_Control_Destroy(self._adl_ctx)
                except Exception:
                    pass
            self._adl = None
            self._adl_ctx = None
            if self._pdh and self._pdh_hq:
                try:
                    self._pdh.PdhCloseQuery(self._pdh_hq)
                except Exception:
                    pass
            self._pdh = None
            self._pdh_hq = None


# ---------- Headless Backend Core ----------


class WorkplusBackend:
    def __init__(
        self,
        on_update: Callable[[dict], None] | None = None,
        on_open_window: Callable[[], None] | None = None,
        on_exit_app: Callable[[], None] | None = None,
    ):
        self._on_update = on_update
        self._on_open_window = on_open_window
        self._on_exit_app = on_exit_app

        self.io_lock = threading.Lock()
        self.state_lock = threading.Lock()
        self.stop_event = threading.Event()
        self._monitor_thread: threading.Thread | None = None
        self._shutdown_done = False

        self.busy_write = False
        self.active_name: str | None = None
        self.active_cfg: dict | None = None
        self.active_is_eco = False
        self.prev_before_eco: tuple[str, dict] | None = None
        self.active_app_exe: str | None = None
        self.active_app_mode: str | None = None
        self.prev_before_app: tuple[str, dict, bool] | None = None
        self.app_rule_suppressed_exe: str | None = None
        self.last_app_scan = 0.0
        self.last_app_attempt = 0.0
        self.app_status_text = "STANDBY"
        self.app_status_color = TEXT_MUTED
        self.last_running_procs: set[str] = set()
        self._is_admin = is_admin()
        self._diag_cache: dict = {}
        self._guide_cache: dict | None = None

        self._tray_hint_shown = False
        self.tray: Win32SystemTray | None = None
        self.igpu_monitor = RadeonIgpuMonitor()
        self.last_igpu: dict = {}
        self.last_reapply = 0.0
        self.drift_cooldown = DRIFT_COOLDOWN_SEC
        self.last_data: dict | None = None
        self.last_latency_ms: int | None = None
        self.last_ac_state: int | None = None
        self.last_battery: dict = get_battery_status()
        self.has_ready_status = False

        self.status_text = "Membaca sensor RyzenAdj..."
        self.status_color = TEXT_MUTED

        self.temp_history: deque[float] = deque(maxlen=90)
        self.igpu_temp_history: deque[float | None] = deque(maxlen=90)
        self.fast_history: deque[float] = deque(maxlen=90)
        self.slow_history: deque[float] = deque(maxlen=90)
        self.stapm_history: deque[float] = deque(maxlen=90)
        self.temp_min: float | None = None
        self.temp_max: float | None = None
        self.temp_sum = 0.0
        self.temp_count = 0
        self.fast_max: float | None = None
        self.slow_max: float | None = None
        self.stapm_max: float | None = None
        self.last_temp_limit = 100.0
        self.log_entries: deque[str] = deque(maxlen=150)

        cfg = self._load_config()
        self.engine_enabled = bool(cfg.get("engine_enabled", True))
        custom = cfg.get("custom", DEFAULT_CUSTOM)
        eco_cfg = cfg.get("eco", DEFAULT_ECO)
        self.custom_slots: dict[str, dict] = cfg.get("slots", {})
        if not isinstance(self.custom_slots, dict):
            self.custom_slots = {}
        self.poll_interval = float(cfg.get("poll_interval", 0.5))
        if self.poll_interval not in POLL_OPTIONS.values():
            self.poll_interval = 0.5

        link_apu = bool(custom.get("link_apu", True))
        slow_w = clamp_int(custom.get("slow", 30), MIN_WATT, MAX_WATT)
        self.custom = {
            "stapm": clamp_int(custom.get("stapm", 30), MIN_WATT, MAX_WATT),
            "fast": clamp_int(custom.get("fast", 45), MIN_WATT, MAX_WATT),
            "slow": slow_w,
            "apu": slow_w if link_apu else clamp_int(custom.get("apu", 30), MIN_WATT, MAX_WATT),
            "temp": clamp_int(custom.get("temp", 82), MIN_TEMP, MAX_TEMP),
            "boost": int(custom.get("boost", -1)),
            "link_apu": link_apu,
        }

        eco_tier = str(eco_cfg.get("tier", "Eco Harian"))
        if eco_tier not in AUTO_ECO_CHOICES:
            eco_tier = "Eco Harian"
        self.eco = {
            "tier": eco_tier,
            "custom_fast": clamp_int(eco_cfg.get("custom_fast", 12), ECO_MIN_WATT, ECO_MAX_WATT),
            "custom_slow": clamp_int(eco_cfg.get("custom_slow", 8), ECO_MIN_WATT, ECO_MAX_WATT),
            "custom_temp": clamp_int(eco_cfg.get("custom_temp", 65), ECO_MIN_TEMP, ECO_MAX_TEMP),
            "custom_boost": int(eco_cfg.get("custom_boost", 0)),
            "auto_on_battery": bool(eco_cfg.get("auto_on_battery", True)),
            "auto_restore_ac": bool(eco_cfg.get("auto_restore_ac", True)),
            "slow_poll": bool(eco_cfg.get("slow_poll", True)),
        }

        self.reapply_enabled = bool(cfg.get("reapply_enabled", True))
        self.reset_on_close = bool(cfg.get("reset_on_close", False))
        self.minimize_to_tray = bool(cfg.get("minimize_to_tray", True))

        app_cfg = cfg.get("app_profiles", DEFAULT_APP_PROFILES)
        if not isinstance(app_cfg, dict):
            app_cfg = DEFAULT_APP_PROFILES
        self.app_profiles_enabled = bool(app_cfg.get("enabled", True))
        on_exit_val = str(app_cfg.get("on_exit", "Kembalikan sebelumnya"))
        if on_exit_val not in APP_EXIT_ACTIONS:
            on_exit_val = "Kembalikan sebelumnya"
        self.app_exit_action = on_exit_val
        self.app_rules: list[dict] = []
        raw_rules = app_cfg.get("rules", [])
        if isinstance(raw_rules, list):
            for r in raw_rules:
                if not isinstance(r, dict):
                    continue
                exe = str(r.get("exe", "")).strip()
                mode = str(r.get("mode", "Turbo")).strip()
                if not exe:
                    continue
                if mode not in APP_PROFILE_MODES:
                    mode = "Turbo"
                self.app_rules.append({
                    "exe": exe,
                    "mode": mode,
                    "enabled": bool(r.get("enabled", True)),
                })

        self._add_log(
            f"Control Center v2 dimulai (Engine: {'ON' if self.engine_enabled else 'OFF/Bypass'})."
        )
        self._sync_app_status()

    def start(self):
        self._init_system_tray()
        if not os.path.exists(RYZENADJ_PATH):
            self._set_status(f"File tidak ditemukan: {RYZENADJ_PATH}", COLOR_HOT)
            self._add_log(f"ERROR: {RYZENADJ_PATH} tidak ditemukan.")
            self._emit()
            return
        self._refresh_diag_cache()
        if self._monitor_thread is None or not self._monitor_thread.is_alive():
            self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
            self._monitor_thread.start()

    def _emit(self):
        if self._on_update and not self.stop_event.is_set():
            try:
                self._on_update(self.get_snapshot())
            except Exception:
                pass

    def _add_log(self, message: str):
        ts = datetime.now().strftime("%H:%M:%S")
        with self.state_lock:
            self.log_entries.append(f"[{ts}] {message}")

    def _set_status(self, text: str, color: str):
        self.status_text = text
        self.status_color = color

    def _load_config(self) -> dict:
        if not os.path.exists(CONFIG_PATH):
            return {}
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_config(self):
        payload = {
            "engine_enabled": self.engine_enabled,
            "custom": dict(self.custom),
            "eco": dict(self.eco),
            "slots": self.custom_slots,
            "poll_interval": self.poll_interval,
            "reapply_enabled": self.reapply_enabled,
            "reset_on_close": self.reset_on_close,
            "minimize_to_tray": self.minimize_to_tray,
            "app_profiles": {
                "enabled": self.app_profiles_enabled,
                "on_exit": self.app_exit_action,
                "rules": self.app_rules,
            },
        }
        try:
            os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
        except Exception as e:
            self._add_log(f"Gagal simpan config: {e}")

    def _effective_poll_interval(self) -> float:
        if self.engine_enabled and self.eco["slow_poll"] and self.active_is_eco:
            return max(self.poll_interval, 3.0)
        return self.poll_interval

    def _get_default_eco_short(self) -> str:
        tier = self.eco["tier"]
        if tier in ECO_PRESETS:
            return ECO_PRESETS[tier]["short"]
        return f"{self.eco['custom_fast']}/{self.eco['custom_slow']}W"

    def _eco_custom_cfg(self) -> dict:
        fast = self.eco["custom_fast"]
        slow = self.eco["custom_slow"]
        return {
            "stapm": slow * 1000,
            "fast": fast * 1000,
            "slow": slow * 1000,
            "apu": slow * 1000,
            "temp": self.eco["custom_temp"],
            "boost": self.eco["custom_boost"],
        }

    def _current_theme(self) -> dict:
        if not self.engine_enabled:
            return {"accent": OFF_ACCENT, "dim": OFF_DIM, "fg": TEXT_MAIN}
        if self.active_is_eco:
            return {"accent": ECO_ACCENT, "dim": ECO_DIM, "fg": "#041610"}
        if self.active_name == "Turbo":
            return {"accent": TURBO_ACCENT, "dim": TURBO_DIM, "fg": "#FFFFFF"}
        if self.active_name == "Silent":
            return {"accent": SILENT_ACCENT, "dim": SILENT_DIM, "fg": "#04121D"}
        if self.active_name == "Custom" or (self.active_name and self.active_name.startswith("Slot ")):
            return {"accent": CUSTOM_ACCENT, "dim": CUSTOM_DIM, "fg": "#FFFFFF"}
        return {"accent": ACCENT, "dim": ACCENT_DIM, "fg": "#04131A"}

    def _mode_labels(self) -> tuple[str, str]:
        if not self.engine_enabled:
            return "NONAKTIF (DEFAULT)", "BYPASS / OFF"
        if self.active_is_eco and self.active_cfg and self.active_name:
            fw = self.active_cfg["fast"] // 1000
            sw = self.active_cfg["slow"] // 1000
            tc = self.active_cfg["temp"]
            return f"{self.active_name.upper()} {fw}/{sw}W • {tc}°C", f"ECO • {fw}/{sw}W"
        if self.active_name == "Custom" and self.active_cfg:
            fw = self.active_cfg["fast"] // 1000
            sw = self.active_cfg["slow"] // 1000
            tc = self.active_cfg["temp"]
            return f"CUSTOM {fw}/{sw}W • {tc}°C", f"CUSTOM • {fw}/{sw}W"
        if self.active_name and self.active_name.startswith("Slot ") and self.active_cfg:
            fw = self.active_cfg["fast"] // 1000
            sw = self.active_cfg["slow"] // 1000
            tc = self.active_cfg["temp"]
            return f"{self.active_name.upper()} {fw}/{sw}W • {tc}°C", f"{self.active_name.upper()} • {fw}/{sw}W"
        if self.active_name in PRESETS and self.active_cfg:
            short = PRESETS[self.active_name]["short"]
            return f"{self.active_name.upper()} ({short})", f"{self.active_name.upper()} • {short}"
        return "DEFAULT / BEBAS", "STANDBY"

    def get_snapshot(self) -> dict:
        with self.state_lock:
            d = dict(self.last_data) if self.last_data else {}
            ig = dict(self.last_igpu) if self.last_igpu else {}
            t_hist = list(self.temp_history)
            ig_t_hist = list(self.igpu_temp_history)
            f_hist = list(self.fast_history)
            s_hist = list(self.slow_history)
            st_hist = list(self.stapm_history)
            t_min = self.temp_min
            t_max = self.temp_max
            t_cnt = self.temp_count
            t_avg = (self.temp_sum / t_cnt) if t_cnt > 0 else None
            f_max = self.fast_max
            s_max = self.slow_max
            st_max = self.stapm_max
            t_lim_last = self.last_temp_limit
            logs = list(self.log_entries)
            bat = dict(self.last_battery)

        theme = self._current_theme()
        side_mode, badge_text = self._mode_labels()
        eff_poll = self._effective_poll_interval()
        t_val = d.get("temp_val")
        t_col = temp_to_color(t_val, t_lim_last) if t_val is not None else TEXT_MUTED
        g_temp = ig.get("temp")
        g_col = temp_to_color(float(g_temp), t_lim_last) if g_temp is not None else TEXT_MUTED

        pct = bat.get("percent")
        ac = bat.get("ac_online")
        if ac in (0, 1):
            if self._last_ac_state is not None and ac != self._last_ac_state:
                self._ac_transition_until = time.monotonic() + 3.0
            self._last_ac_state = ac
        if time.monotonic() < self._ac_transition_until:
            return False

        has_bat = bat.get("has_battery", False)
        if not has_bat or pct is None:
            bat_chip = "BAT N/A"
            bat_side = "BAT: AC / N/A"
            bat_color = TEXT_MUTED
            bat_ratio = 0.0
        elif ac == 1:
            charging = bat.get("charging", False)
            bat_chip = f"BAT {pct}% {'AC+' if charging else 'AC'}"
            bat_side = f"BAT: {pct}% (AC{'+' if charging else ''})"
            bat_color = ACCENT
            bat_ratio = pct / 100.0
        else:
            bat_chip = f"BAT {pct}% DC"
            bat_side = f"BAT: {pct}% (DC)"
            bat_color = COLOR_HOT if pct <= 20 else (COLOR_WARN if pct <= 40 else ECO_ACCENT)
            bat_ratio = pct / 100.0

        return {
            "engine_enabled": self.engine_enabled,
            "busy_write": self.busy_write,
            "active_name": self.active_name,
            "active_is_eco": self.active_is_eco,
            "side_mode": side_mode,
            "badge_text": badge_text,
            "theme": theme,
            "lock_on": self.reapply_enabled,
            "status": {"text": self.status_text, "color": self.status_color},
            "poll_interval": self.poll_interval,
            "effective_poll_interval": eff_poll,
            "is_eco_throttled": (
                self.engine_enabled and self.eco["slow_poll"] and self.active_is_eco and eff_poll > self.poll_interval
            ),
            "latency_ms": self.last_latency_ms,
            "sensors": {
                "temp_val": t_val,
                "temp_lim": d.get("temp_lim"),
                "temp_color": t_col,
                "stapm_val": d.get("stapm_val"),
                "stapm_lim": d.get("stapm_lim"),
                "fast_val": d.get("fast_val"),
                "fast_lim": d.get("fast_lim"),
                "slow_val": d.get("slow_val"),
                "slow_lim": d.get("slow_lim"),
                "apu_lim": d.get("apu_lim"),
                "last_temp_limit": t_lim_last,
                "igpu": {
                    "available": ig.get("available", False),
                    "temp": g_temp,
                    "temp_color": g_col,
                    "gfx_clk": ig.get("gfx_clk"),
                    "load": ig.get("load"),
                    "vram_ded_mb": ig.get("vram_ded_mb"),
                    "vram_shr_mb": ig.get("vram_shr_mb"),
                    "asic_pwr": ig.get("asic_pwr"),
                    "soc_temp": ig.get("soc_temp"),
                    "mem_clk": ig.get("mem_clk"),
                },
            },
            "history": {
                "temp": t_hist,
                "igpu_temp": ig_t_hist,
                "fast": f_hist,
                "slow": s_hist,
                "stapm": st_hist,
                "temp_min": t_min,
                "temp_max": t_max,
                "temp_avg": t_avg,
                "fast_max": f_max,
                "slow_max": s_max,
                "stapm_max": st_max,
                "sample_count": t_cnt,
                "maxlen": 90,
            },
            "battery": {
                **bat,
                "chip_text": bat_chip,
                "side_text": bat_side,
                "color": bat_color,
                "ratio": bat_ratio,
                "life_text": format_duration(bat.get("life_sec")),
            },
            "custom": dict(self.custom),
            "eco": {**self.eco, "short": self._get_default_eco_short()},
            "presets": {k: {"short": v["short"], "tag": v["tag"]} for k, v in PRESETS.items()},
            "eco_presets": {
                k: {
                    "stapm": v["stapm"] // 1000,
                    "fast": v["fast"] // 1000,
                    "slow": v["slow"] // 1000,
                    "temp": v["temp"],
                    "boost": v["boost"],
                    "short": v["short"],
                    "desc": v["desc"],
                }
                for k, v in ECO_PRESETS.items()
            },
            "slots": {
                k: dict(v)
                for k, v in self.custom_slots.items()
                if isinstance(v, dict)
            },
            "app_profiles": {
                "enabled": self.app_profiles_enabled,
                "on_exit": self.app_exit_action,
                "rules": [
                    {
                        "exe": r["exe"],
                        "mode": r["mode"],
                        "enabled": bool(r.get("enabled", True)),
                        "running": r["exe"].lower() in self.last_running_procs,
                        "active": r["exe"].lower() == self.active_app_exe,
                        "suppressed": r["exe"].lower() == self.app_rule_suppressed_exe,
                    }
                    for r in self.app_rules
                ],
                "active_exe": self.active_app_exe,
                "active_mode": self.active_app_mode,
                "suppressed_exe": self.app_rule_suppressed_exe,
                "available_modes": list(APP_PROFILE_MODES),
                "exit_actions": list(APP_EXIT_ACTIONS),
                "status_text": self.app_status_text,
                "status_color": self.app_status_color,
            },
            "settings": {
                "reapply_enabled": self.reapply_enabled,
                "reset_on_close": self.reset_on_close,
                "minimize_to_tray": self.minimize_to_tray,
                "poll_interval": self.poll_interval,
                "poll_label": self._current_poll_label(),
                "poll_options": list(POLL_OPTIONS.keys()),
            },
            "diagnostics": self.get_diagnostics(),
            "logs": logs,
        }

    # ---------- RyzenAdj & Powercfg Execution ----------

    def _run_cmd(self, args: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(
            args,
            cwd=APP_DIR,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=CREATE_NO_WINDOW,
            timeout=8,
        )

    @staticmethod
    def _limits_match(data: dict | None, cfg: dict, tol: float = 0.6) -> bool:
        if not data:
            return False
        required = [
            (data.get("stapm_lim"), cfg["stapm"] / 1000.0),
            (data.get("fast_lim"), cfg["fast"] / 1000.0),
            (data.get("slow_lim"), cfg["slow"] / 1000.0),
            (data.get("temp_lim"), float(cfg["temp"])),
        ]
        if any(val is None or abs(val - target) > tol for val, target in required):
            return False
        apu_val = data.get("apu_lim")
        if apu_val is not None and abs(apu_val - cfg["apu"] / 1000.0) > tol:
            return False
        return True

    @staticmethod
    def _mismatch_text(data: dict | None, cfg: dict, tol: float = 0.6) -> str:
        if not data:
            return "sensor --info gagal dibaca ulang"
        diffs = []
        for key, label, target in (
            ("stapm_lim", "STAPM", cfg["stapm"] / 1000.0),
            ("fast_lim", "Fast", cfg["fast"] / 1000.0),
            ("slow_lim", "Slow", cfg["slow"] / 1000.0),
            ("apu_lim", "APU", cfg["apu"] / 1000.0),
            ("temp_lim", "Temp", float(cfg["temp"])),
        ):
            val = data.get(key)
            if val is not None and abs(val - target) > tol:
                diffs.append(f"{label}={val:.0f}/{target:.0f}")
        return ", ".join(diffs)

    def _set_boost_mode(self, boost_value: int) -> str | None:
        if boost_value < 0:
            return None
        exe = POWERCFG_PATH if os.path.exists(POWERCFG_PATH) else "powercfg"
        boost = str(boost_value)
        try:
            rcs = []
            for sub_args in (
                [exe, "/SETACVALUEINDEX", "SCHEME_CURRENT", "SUB_PROCESSOR", "PERFBOOSTMODE", boost],
                [exe, "/SETDCVALUEINDEX", "SCHEME_CURRENT", "SUB_PROCESSOR", "PERFBOOSTMODE", boost],
                [exe, "/SETACTIVE", "SCHEME_CURRENT"],
            ):
                p_res = self._run_cmd(sub_args)
                rcs.append(p_res.returncode)
            if any(rc != 0 for rc in rcs):
                self._add_log(f"powercfg non-zero rc={rcs}")
                return f"boost dilewati (rc={rcs})"
            return None
        except Exception as e:
            self._add_log(f"powercfg error: {e}")
            return f"boost error ({type(e).__name__})"

    def _apply_profile(self, cfg: dict, set_boost: bool = True) -> tuple[bool, str, dict | None]:
        if not os.path.exists(RYZENADJ_PATH):
            return False, "ryzenadj.exe tidak ditemukan", None
        cmd = [
            RYZENADJ_PATH,
            f"--stapm-limit={cfg['stapm']}",
            f"--fast-limit={cfg['fast']}",
            f"--slow-limit={cfg['slow']}",
            f"--apu-slow-limit={cfg['apu']}",
            f"--tctl-temp={cfg['temp']}",
        ]
        verify_data = None
        res = None
        matched = False
        try:
            with self.io_lock:
                for attempt in range(3):
                    res = self._run_cmd(cmd)
                    t0 = time.monotonic()
                    v_res = self._run_cmd([RYZENADJ_PATH, "--info"])
                    v_lat = int((time.monotonic() - t0) * 1000)
                    if v_res.returncode == 0 and v_res.stdout:
                        verify_data = parse_info_output(v_res.stdout, v_lat)
                    matched = self._limits_match(verify_data, cfg)
                    if matched:
                        break
                    if attempt < 2:
                        time.sleep(1.0 + attempt * 0.5)
            if res is not None and res.returncode != 0:
                detail = " | ".join(
                    part.strip().replace("\n", " ")
                    for part in (res.stderr, res.stdout)
                    if part.strip()
                )
                is_quirk = res.returncode in (3221225477, -1073741819)
                if not (is_quirk and matched):
                    self._add_log(f"ryzenadj rc={res.returncode} matched={matched} {detail[:60]}")
                if not matched:
                    mismatch = self._mismatch_text(verify_data, cfg)
                    msg = f"rc={res.returncode}"
                    if detail:
                        msg += f" | {detail[:80]}"
                    elif mismatch:
                        msg += f" | aktual beda: {mismatch}"
                    return False, msg, verify_data
            elif not matched:
                mismatch = self._mismatch_text(verify_data, cfg)
                msg = f"aktual beda: {mismatch}" if mismatch else "verifikasi limit gagal"
                return False, msg, verify_data
            boost_note = self._set_boost_mode(cfg["boost"]) if set_boost else None
            if boost_note:
                return True, boost_note, verify_data
            return True, "OK", verify_data
        except subprocess.TimeoutExpired:
            self._add_log("ERROR: timeout menjalankan ryzenadj.exe")
            return False, "timeout saat menjalankan ryzenadj.exe", None
        except Exception as e:
            self._add_log(f"ERROR: {e}")
            return False, str(e), None

    def _update_sensors(self, d: dict):
        with self.state_lock:
            self.last_data = d
            self.last_latency_ms = d["latency_ms"]
            if "igpu" in d and d["igpu"]:
                self.last_igpu = d["igpu"]
            t_val = d["temp_val"]
            t_lim = d["temp_lim"]
            if t_lim is not None and t_lim > 0:
                self.last_temp_limit = t_lim
            if t_val is not None:
                self.temp_history.append(t_val)
                self.temp_min = t_val if self.temp_min is None else min(self.temp_min, t_val)
                self.temp_max = t_val if self.temp_max is None else max(self.temp_max, t_val)
                self.temp_sum += t_val
                self.temp_count += 1
            if t_val is not None:
                ig_t = self.last_igpu.get("temp")
                self.igpu_temp_history.append(float(ig_t) if ig_t is not None else None)
            if d["fast_val"] is not None:
                self.fast_history.append(d["fast_val"])
                self.fast_max = d["fast_val"] if self.fast_max is None else max(self.fast_max, d["fast_val"])
            if d["slow_val"] is not None:
                self.slow_history.append(d["slow_val"])
                self.slow_max = d["slow_val"] if self.slow_max is None else max(self.slow_max, d["slow_val"])
            if d["stapm_val"] is not None:
                self.stapm_history.append(d["stapm_val"])
                self.stapm_max = d["stapm_val"] if self.stapm_max is None else max(self.stapm_max, d["stapm_val"])

        if not self.has_ready_status and self.active_name is None:
            self.has_ready_status = True
            if self.engine_enabled:
                self._set_status("Siap • Sensor aktif, pilih Mode Eco / Preset / Custom", COLOR_OK)
            else:
                self._set_status("Engine OFF (Bypass) • Mode monitoring saja", TEXT_MUTED)

        self._sync_tray_state()
        self._emit()

    # ---------- User & Auto Actions ----------

    def toggle_engine(self):
        if self.busy_write:
            return
        if self.engine_enabled:
            self._turn_engine_off_async()
        else:
            self.engine_enabled = True
            self.last_ac_state = None
            self._save_config()
            self._set_status("Engine ON • Siap digunakan, pilih Mode Eco / Preset / Custom", COLOR_OK)
            self._add_log("Engine diaktifkan (ON).")
            self._sync_app_status()
            self._sync_tray_state()
            self._emit()

    def _turn_engine_off_async(self):
        self.busy_write = True
        self.drift_cooldown = DRIFT_COOLDOWN_SEC
        self.prev_before_eco = None
        self.active_app_exe = None
        self.active_app_mode = None
        self.prev_before_app = None
        self.app_rule_suppressed_exe = None
        self._set_status("Mematikan Engine & mereset ke Default Advan (54W / 100°C)...", TEXT_MUTED)
        self._emit()

        def worker():
            try:
                ok, msg, vdata = self._apply_profile(DEFAULT_PROFILE, set_boost=True)
                if vdata is not None:
                    self._update_sensors(vdata)
                if ok:
                    self.engine_enabled = False
                    self.active_name = None
                    self.active_cfg = None
                    self.active_is_eco = False
                    self.last_ac_state = None
                    self._save_config()
                    status_text = (
                        "Engine OFF • Reset ke Default Advan (54W / 100°C), mode monitoring saja"
                        if msg == "OK"
                        else f"Engine OFF • Reset aktif ({msg})"
                    )
                    self._set_status(status_text, TEXT_MUTED if msg == "OK" else COLOR_WARN)
                    self._add_log("OK: Engine OFF & reset ke Default Advan.")
                else:
                    self._add_log(f"GAGAL Engine OFF (reset): {msg}")
                    self._set_status(f"Gagal mematikan/reset: {msg}", COLOR_HOT)
            finally:
                self.busy_write = False
                self._sync_app_status()
                self._sync_tray_state()
                self._emit()

        threading.Thread(target=worker, daemon=True).start()

    def apply_selected_eco_tier(self, tier_name: str | None = None, from_auto: bool = False):
        if self.busy_write or not self.engine_enabled:
            return
        tier = tier_name or self.eco["tier"]
        if tier == "Eco Kustom":
            cfg = self._eco_custom_cfg()
            label_info = f"Eco Kustom ({cfg['fast']//1000}/{cfg['slow']//1000}W • {cfg['temp']}°C)"
            target_name = "Eco Kustom"
        else:
            if tier not in ECO_PRESETS:
                tier = "Eco Harian"
            p = ECO_PRESETS[tier]
            cfg = {
                "stapm": p["stapm"],
                "fast": p["fast"],
                "slow": p["slow"],
                "apu": p["apu"],
                "temp": p["temp"],
                "boost": p["boost"],
            }
            label_info = f"{tier} ({p['short']} • {p['temp']}°C)"
            target_name = tier
        if from_auto:
            label_info += " [Auto Baterai]"
        self._run_apply_async(target_name, cfg, label_info, is_eco=True, from_auto=from_auto)

    def apply_preset(self, mode_name: str):
        if self.busy_write or not self.engine_enabled or mode_name not in PRESETS:
            return
        p = PRESETS[mode_name]
        cfg = {
            "stapm": p["stapm"],
            "fast": p["fast"],
            "slow": p["slow"],
            "apu": p["apu"],
            "temp": p["temp"],
            "boost": p["boost"],
        }
        self._run_apply_async(
            mode_name, cfg, f"{mode_name} ({p['short']} • {p['temp']}°C)", is_eco=False, from_auto=False
        )

    def _sanitize_custom(self, values: dict | None, base: dict | None = None) -> dict:
        ref = base if isinstance(base, dict) else self.custom
        src = values if isinstance(values, dict) else {}
        fast = clamp_int(src.get("fast", ref.get("fast", 45)), MIN_WATT, MAX_WATT)
        slow = clamp_int(src.get("slow", ref.get("slow", 30)), MIN_WATT, MAX_WATT)
        stapm = clamp_int(src.get("stapm", ref.get("stapm", 30)), MIN_WATT, MAX_WATT)
        temp = clamp_int(src.get("temp", ref.get("temp", 82)), MIN_TEMP, MAX_TEMP)
        link_apu = bool(src.get("link_apu", ref.get("link_apu", True)))
        apu = slow if link_apu else clamp_int(src.get("apu", ref.get("apu", slow)), MIN_WATT, MAX_WATT)
        try:
            boost = int(src.get("boost", ref.get("boost", -1)))
        except (ValueError, TypeError):
            boost = -1
        if boost not in BOOST_VAL_TO_LABEL:
            boost = -1
        return {
            "stapm": stapm,
            "fast": fast,
            "slow": slow,
            "apu": apu,
            "temp": temp,
            "boost": boost,
            "link_apu": link_apu,
        }

    def apply_custom(self, values: dict | None = None):
        if self.busy_write or not self.engine_enabled:
            return
        if isinstance(values, dict):
            self.custom = self._sanitize_custom(values, base=self.custom)
        self._save_config()
        c = self.custom
        cfg = {
            "stapm": c["stapm"] * 1000,
            "fast": c["fast"] * 1000,
            "slow": c["slow"] * 1000,
            "apu": c["apu"] * 1000,
            "temp": c["temp"],
            "boost": c["boost"],
        }
        label_info = f"{c['fast']}/{c['slow']}W • STAPM {c['stapm']}W • {c['temp']}°C"
        self._run_apply_async("Custom", cfg, label_info, is_eco=False, from_auto=False)

    def save_eco(self, values: dict | None, apply_now: bool = False):
        src = values if isinstance(values, dict) else {}
        tier = str(src.get("tier", self.eco["tier"]))
        if tier not in AUTO_ECO_CHOICES:
            tier = "Eco Harian"
        try:
            boost = int(src.get("custom_boost", self.eco["custom_boost"]))
        except (ValueError, TypeError):
            boost = 0
        if boost not in BOOST_VAL_TO_LABEL:
            boost = 0
        self.eco = {
            "tier": tier,
            "custom_fast": clamp_int(src.get("custom_fast", self.eco["custom_fast"]), ECO_MIN_WATT, ECO_MAX_WATT),
            "custom_slow": clamp_int(src.get("custom_slow", self.eco["custom_slow"]), ECO_MIN_WATT, ECO_MAX_WATT),
            "custom_temp": clamp_int(src.get("custom_temp", self.eco["custom_temp"]), ECO_MIN_TEMP, ECO_MAX_TEMP),
            "custom_boost": boost,
            "auto_on_battery": bool(src.get("auto_on_battery", self.eco["auto_on_battery"])),
            "auto_restore_ac": bool(src.get("auto_restore_ac", self.eco["auto_restore_ac"])),
            "slow_poll": bool(src.get("slow_poll", self.eco["slow_poll"])),
        }
        self._save_config()
        if apply_now and self.engine_enabled and not self.busy_write:
            self.apply_selected_eco_tier(tier, from_auto=False)
            return
        self._set_status(f"Pengaturan Mode Eco disimpan ({tier})", ECO_ACCENT)
        self._add_log(f"Pengaturan Eco disimpan: {tier} ({self._get_default_eco_short()})")
        self._sync_tray_state()
        self._emit()

    def save_slot(self, slot_name: str, values: dict | None):
        if slot_name not in ("Slot 1", "Slot 2", "Slot 3"):
            return
        s = self._sanitize_custom(values, base=self.custom)
        self.custom_slots[slot_name] = s
        self.custom = dict(s)
        self._save_config()
        self._set_status(f"{slot_name} disimpan ({s['fast']}/{s['slow']}W • {s['temp']}°C)", CUSTOM_ACCENT)
        self._add_log(f"Simpan {slot_name}: {s['fast']}/{s['slow']}W • STAPM {s['stapm']}W • {s['temp']}°C")
        self._emit()

    def apply_slot(self, slot_name: str):
        if self.busy_write or not self.engine_enabled or slot_name not in self.custom_slots:
            return
        s = self._sanitize_custom(self.custom_slots[slot_name], base=self.custom)
        apu_w = s["slow"] if s.get("link_apu", True) else s["apu"]
        cfg = {
            "stapm": s["stapm"] * 1000,
            "fast": s["fast"] * 1000,
            "slow": s["slow"] * 1000,
            "apu": apu_w * 1000,
            "temp": s["temp"],
            "boost": s["boost"],
        }
        label_info = f"{slot_name} ({s['fast']}/{s['slow']}W • STAPM {s['stapm']}W • {s['temp']}°C)"
        self._run_apply_async(slot_name, cfg, label_info, is_eco=False, from_auto=False)

    def delete_slot(self, slot_name: str):
        if slot_name not in self.custom_slots:
            return
        del self.custom_slots[slot_name]
        self._save_config()
        self._set_status(f"{slot_name} dihapus (limit aktif tidak diubah)", TEXT_MUTED)
        self._add_log(f"Hapus {slot_name}.")
        self._sync_app_status()
        self._emit()

    def reset_default(self, reason: str | None = None, from_auto: bool = False):
        if self.busy_write or not self.engine_enabled:
            return
        self.busy_write = True
        self.drift_cooldown = DRIFT_COOLDOWN_SEC
        self.prev_before_eco = None
        if not from_auto:
            if self.active_app_exe is not None:
                self.app_rule_suppressed_exe = self.active_app_exe
            self.active_app_exe = None
            self.active_app_mode = None
            self.prev_before_app = None
        self._set_status(reason or "Mengembalikan ke Default Advan (54W / 100°C)...", TEXT_MUTED)
        self._sync_app_status()
        self._emit()

        def worker():
            try:
                ok, msg, vdata = self._apply_profile(DEFAULT_PROFILE, set_boost=True)
                if vdata is not None:
                    self._update_sensors(vdata)
                if ok:
                    self.active_name = None
                    self.active_cfg = None
                    self.active_is_eco = False
                    st = (
                        reason
                        if reason and msg == "OK"
                        else (
                            "Kembali ke Default Advan (54W / 100°C)"
                            if msg == "OK"
                            else f"Reset aktif ({msg})"
                        )
                    )
                    self._set_status(st, COLOR_WARN)
                    self._add_log("OK: Reset ke Default Advan.")
                else:
                    self._add_log(f"GAGAL Reset: {msg}")
                    self._set_status(f"Error reset: {msg}", COLOR_HOT)
            finally:
                self.busy_write = False
                self._sync_tray_state()
                self._sync_app_status()
                self._emit()

        threading.Thread(target=worker, daemon=True).start()

    _EXIT_CRASH_QUIRK = (3221225477, -1073741819)
    _last_ac_state: int | None = None
    _ac_transition_until: float = 0.0

    def _run_apply_async(
        self,
        target_name: str,
        cfg: dict,
        label_info: str,
        is_eco: bool = False,
        from_auto: bool = False,
        app_exe: str | None = None,
        app_mode: str | None = None,
    ):
        self.busy_write = True
        self.drift_cooldown = DRIFT_COOLDOWN_SEC
        if not from_auto:
            if self.active_app_exe is not None:
                self.app_rule_suppressed_exe = self.active_app_exe
            self.active_app_exe = None
            self.active_app_mode = None
            self.prev_before_app = None
        elif is_eco and app_exe is None:
            self.active_app_exe = None
            self.active_app_mode = None
        if is_eco and not self.active_is_eco and self.active_cfg is not None and self.active_name:
            self.prev_before_eco = (self.active_name, dict(self.active_cfg))
        elif not is_eco and not from_auto:
            self.prev_before_eco = None

        self._set_status(f"Menerapkan {label_info}...", TEXT_MUTED)
        self._sync_app_status()
        self._emit()

        def worker():
            try:
                ok, msg, vdata = self._apply_profile(cfg, set_boost=True)
                if vdata is not None:
                    self._update_sensors(vdata)
                if ok:
                    self.active_name = target_name
                    self.active_cfg = cfg
                    self.active_is_eco = is_eco
                    if app_exe is not None:
                        self.active_app_exe = app_exe
                        self.active_app_mode = app_mode
                    self.last_reapply = time.monotonic()
                    status_text = (
                        f"{label_info} aktif & terverifikasi"
                        if msg == "OK"
                        else f"{label_info} aktif ({msg})"
                    )
                    if msg != "OK":
                        col = COLOR_WARN
                    elif is_eco:
                        col = ECO_ACCENT
                    elif target_name == "Turbo":
                        col = TURBO_ACCENT
                    else:
                        col = COLOR_OK
                    self._set_status(status_text, col)
                    self._add_log(f"OK: {label_info}")
                else:
                    self._add_log(f"GAGAL {target_name}: {msg}")
                    self._set_status(f"Gagal: {msg}", COLOR_HOT)
            finally:
                self.busy_write = False
                self._sync_tray_state()
                self._sync_app_status()
                self._emit()

        threading.Thread(target=worker, daemon=True).start()

    def _restore_after_ac(self):
        if self.busy_write or not self.engine_enabled or not self.active_is_eco:
            return
        if self.prev_before_eco is not None:
            prev_name, prev_cfg = self.prev_before_eco
            self.prev_before_eco = None
            self._run_apply_async(
                prev_name, prev_cfg, f"{prev_name} [Charger Terpasang]", is_eco=False, from_auto=True
            )
        else:
            self.reset_default(reason="Charger terpasang — kembali ke Default Advan (54W / 100°C)")

    def _resolve_app_mode_cfg(self, mode_name: str) -> tuple[str, dict, str, bool] | None:
        if mode_name == "Eco":
            tier = self.eco["tier"]
            if tier == "Eco Kustom":
                cfg = self._eco_custom_cfg()
                return "Eco Kustom", cfg, f"Eco Kustom ({cfg['fast']//1000}/{cfg['slow']//1000}W • {cfg['temp']}°C)", True
            if tier not in ECO_PRESETS:
                tier = "Eco Harian"
            p = ECO_PRESETS[tier]
            cfg = {
                "stapm": p["stapm"], "fast": p["fast"], "slow": p["slow"],
                "apu": p["apu"], "temp": p["temp"], "boost": p["boost"],
            }
            return tier, cfg, f"{tier} ({p['short']} • {p['temp']}°C)", True
        if mode_name in PRESETS:
            p = PRESETS[mode_name]
            cfg = {
                "stapm": p["stapm"], "fast": p["fast"], "slow": p["slow"],
                "apu": p["apu"], "temp": p["temp"], "boost": p["boost"],
            }
            return mode_name, cfg, f"{mode_name} ({p['short']} • {p['temp']}°C)", False
        if mode_name == "Custom":
            c = self.custom
            cfg = {
                "stapm": c["stapm"] * 1000, "fast": c["fast"] * 1000,
                "slow": c["slow"] * 1000, "apu": c["apu"] * 1000,
                "temp": c["temp"], "boost": c["boost"],
            }
            return "Custom", cfg, f"Custom ({c['fast']}/{c['slow']}W • {c['temp']}°C)", False
        if mode_name in self.custom_slots:
            s = self.custom_slots[mode_name]
            apu_w = s["slow"] if s.get("link_apu", True) else s["apu"]
            cfg = {
                "stapm": s["stapm"] * 1000, "fast": s["fast"] * 1000,
                "slow": s["slow"] * 1000, "apu": apu_w * 1000,
                "temp": s["temp"], "boost": int(s.get("boost", -1)),
            }
            return mode_name, cfg, f"{mode_name} ({s['fast']}/{s['slow']}W • {s['temp']}°C)", False
        return None

    def _exit_app_profile(self, closed_exe: str, prev: tuple[str, dict, bool] | None):
        if self.busy_write or not self.engine_enabled:
            return
        action = self.app_exit_action
        if action == "Kembalikan sebelumnya":
            if prev is not None:
                p_name, p_cfg, p_eco = prev
                self._run_apply_async(p_name, p_cfg, f"{p_name} [{closed_exe} ditutup]", is_eco=p_eco, from_auto=True)
            else:
                self.reset_default(reason=f"{closed_exe} ditutup — kembali ke Default Advan (54W / 100°C)", from_auto=True)
        elif action == "Reset Default":
            self.reset_default(reason=f"{closed_exe} ditutup — reset ke Default Advan (54W / 100°C)", from_auto=True)
        else:
            resolved = self._resolve_app_mode_cfg(action)
            if resolved:
                t_name, cfg, lbl_info, is_eco = resolved
                self._run_apply_async(t_name, cfg, f"{lbl_info} [{closed_exe} ditutup]", is_eco=is_eco, from_auto=True)

    def _handle_app_profiles(self, bat: dict) -> bool:
        if not self.engine_enabled:
            self.app_status_text = "BYPASS (ENGINE OFF)"
            self.app_status_color = TEXT_MUTED
            return False
        if not self.app_profiles_enabled:
            self.app_status_text = "NONAKTIF"
            self.app_status_color = TEXT_MUTED
            return False
        if self.busy_write:
            return False
        if not self.app_rules:
            self.app_status_text = "BELUM ADA ATURAN"
            self.app_status_color = TEXT_MUTED
            return False
        running = get_running_processes()
        self.last_running_procs = set(running.keys())
        if self.app_rule_suppressed_exe and self.app_rule_suppressed_exe not in running:
            self.app_rule_suppressed_exe = None
        matched = None
        for rule in list(self.app_rules):
            if rule.get("enabled", True) and rule["exe"].lower() in running:
                matched = rule
                break
        ac = bat.get("ac_online")
        on_bat_eco_guard = ac == 0 and self.eco["auto_on_battery"]

        if matched is not None:
            m_exe = matched["exe"]
            m_low = m_exe.lower()
            m_mode = matched["mode"]
            if m_low == self.app_rule_suppressed_exe:
                self.app_status_text = f"DILEWATI: {m_exe}"
                self.app_status_color = COLOR_WARN
                return False
            if on_bat_eco_guard and m_mode != "Eco":
                self.app_status_text = f"ECO GUARD: {m_exe}"
                self.app_status_color = ECO_ACCENT
                return False
            if self.active_app_exe == m_low and self.active_app_mode == m_mode:
                self.app_status_text = f"AKTIF: {m_exe} -> {m_mode}"
                self.app_status_color = TURBO_ACCENT if m_mode == "Turbo" else COLOR_OK
                return False
            if (time.monotonic() - self.last_app_attempt) < 5.0:
                return False
            self.last_app_attempt = time.monotonic()
            resolved = self._resolve_app_mode_cfg(m_mode)
            if resolved is None:
                self.app_status_text = f"SLOT KOSONG: {m_mode}"
                self.app_status_color = COLOR_WARN
                return False
            t_name, cfg, lbl_info, is_eco = resolved
            if self.active_app_exe is None:
                if self.active_cfg is not None and self.active_name is not None:
                    self.prev_before_app = (self.active_name, dict(self.active_cfg), self.active_is_eco)
                else:
                    self.prev_before_app = None
            self.app_status_text = f"AKTIF: {m_exe} -> {m_mode}"
            self.app_status_color = TURBO_ACCENT if m_mode == "Turbo" else COLOR_OK
            self._run_apply_async(
                t_name, cfg, f"{lbl_info} [Auto: {m_exe}]",
                is_eco=is_eco, from_auto=True, app_exe=m_low, app_mode=m_mode
            )
            return True

        if self.active_app_exe is not None:
            closed_exe = self.active_app_exe
            prev = self.prev_before_app
            self.active_app_exe = None
            self.active_app_mode = None
            self.prev_before_app = None
            self.app_status_text = "STANDBY • Memantau"
            self.app_status_color = TEXT_MUTED
            if on_bat_eco_guard:
                return False
            self._exit_app_profile(closed_exe, prev)
            return True

        if self.prev_before_app is not None:
            self.prev_before_eco = (self.prev_before_app[0], dict(self.prev_before_app[1]))
            self.prev_before_app = None
        self.app_status_text = "STANDBY • Memantau"
        self.app_status_color = TEXT_MUTED
        return False

    # ---------- Polling Loop ----------

    def _poll_once(self) -> dict | None:
        if not self.io_lock.acquire(blocking=False):
            return None
        try:
            t0 = time.monotonic()
            res = self._run_cmd([RYZENADJ_PATH, "--info"])
            latency_ms = int((time.monotonic() - t0) * 1000)
        except Exception as e:
            self._add_log(f"Poll error: {type(e).__name__}: {str(e)[:40]}")
            return None
        finally:
            self.io_lock.release()

        if res.returncode != 0:
            return None
        data = parse_info_output(res.stdout, latency_ms)
        data["igpu"] = self.igpu_monitor.read()
        self._update_sensors(data)
        return data

    def _monitor_loop(self):
        while not self.stop_event.is_set():
            t_start = time.monotonic()
            data = self._poll_once()

            bat = get_battery_status()
            with self.state_lock:
                self.last_battery = bat

            ac_switched = False
            ac = bat.get("ac_online")
            if ac in (0, 1):
                if self._last_ac_state is not None and ac != self._last_ac_state:
                    self._ac_transition_until = time.monotonic() + 3.0
                self._last_ac_state = ac
            in_ac_transition = time.monotonic() < self._ac_transition_until

            if ac is not None:
                prev_ac = self.last_ac_state
                self.last_ac_state = ac
                if self.engine_enabled and not self.busy_write:
                    if prev_ac is None:
                        if ac == 0 and not in_ac_transition and self.eco["auto_on_battery"] and self.active_cfg is None:
                            ac_switched = True
                            self.apply_selected_eco_tier(self.eco["tier"], from_auto=True)
                    elif prev_ac == 1 and ac == 0:
                        if self.eco["auto_on_battery"] and not self.active_is_eco:
                            ac_switched = True
                            self.apply_selected_eco_tier(self.eco["tier"], from_auto=True)
                    elif prev_ac == 0 and ac == 1:
                        if self.eco["auto_restore_ac"] and self.active_is_eco:
                            ac_switched = True
                            self._restore_after_ac()

            app_switched = False
            if not ac_switched and (time.monotonic() - self.last_app_scan) >= APP_SCAN_INTERVAL_SEC:
                self.last_app_scan = time.monotonic()
                app_switched = self._handle_app_profiles(bat)

            if (
                not ac_switched
                and not app_switched
                and self.engine_enabled
                and data is not None
                and self.active_cfg is not None
                and self.reapply_enabled
                and not self.busy_write
            ):
                cfg_snap = self.active_cfg
                name_snap = self.active_name or "Custom"
                now = time.monotonic()
                if not self._limits_match(data, cfg_snap) and (now - self.last_reapply) >= self.drift_cooldown:
                    self.last_reapply = now
                    ok, msg, vdata = self._apply_profile(cfg_snap, set_boost=False)
                    if vdata is not None:
                        self._update_sensors(vdata)
                    if self.active_cfg is cfg_snap:
                        if ok:
                            self.drift_cooldown = DRIFT_COOLDOWN_SEC
                            self._add_log(f"Auto-lock ulang: {name_snap}")
                            self._set_status(
                                f"{name_snap} dikunci ulang otomatis (limit sempat berubah)",
                                ECO_ACCENT if self.active_is_eco else COLOR_OK,
                            )
                        else:
                            self.drift_cooldown = DRIFT_BACKOFF_SEC
                            self._add_log(f"Gagal auto-lock {name_snap} (retry 30s): {msg}")
                            self._set_status(f"Gagal kunci ulang: {msg}", COLOR_HOT)
                        self._emit()

            elapsed = time.monotonic() - t_start
            wait_sec = max(0.15, self._effective_poll_interval() - elapsed)
            self.stop_event.wait(wait_sec)

    # ---------- System Tray ----------

    def _init_system_tray(self):
        if sys.platform != "win32":
            return
        try:
            tray = Win32SystemTray(
                on_open=lambda: self._on_open_window() if self._on_open_window else None,
                on_action=self._handle_tray_action,
                on_exit=lambda: self._on_exit_app() if self._on_exit_app else None,
            )
            if tray.start():
                self.tray = tray
                self._sync_tray_state()
                self._add_log("System Tray aktif.")
            else:
                self._add_log(f"System Tray gagal ({tray._last_err}).")
        except Exception as e:
            self._add_log(f"System Tray error: {e}")

    def _handle_tray_action(self, action: str):
        if action == "toggle_engine":
            self.toggle_engine()
        elif action == "eco":
            self.apply_selected_eco_tier(self.eco["tier"])
        elif action in PRESETS:
            self.apply_preset(action)
        elif action == "reset":
            self.reset_default()

    def _sync_tray_state(self):
        if self.tray is None:
            return
        if not self.engine_enabled:
            mode_lbl = "ENGINE OFF"
        elif self.active_is_eco and self.active_cfg:
            mode_lbl = f"ECO {self.active_cfg['fast']//1000}/{self.active_cfg['slow']//1000}W"
        elif self.active_name and self.active_cfg:
            mode_lbl = f"{self.active_name.upper()} {self.active_cfg['fast']//1000}/{self.active_cfg['slow']//1000}W"
        else:
            mode_lbl = "STANDBY"

        parts = ["Workplus v2", mode_lbl]
        if self.active_app_exe:
            parts.append(self.active_app_exe)
        with self.state_lock:
            d = self.last_data or {}
            ig = self.last_igpu or {}
            bat = self.last_battery or {}
        if d.get("temp_val") is not None:
            parts.append(f"CPU {d['temp_val']:.0f}°C")
        g_tip, g_menu = [], []
        if ig.get("temp") is not None:
            g_tip.append(f"{ig['temp']}°C")
            g_menu.append(f"{ig['temp']}°C")
        if ig.get("gfx_clk") is not None:
            g_tip.append(f"{ig['gfx_clk']}MHz")
            g_menu.append(f"{ig['gfx_clk']} MHz")
        if ig.get("load") is not None:
            g_tip.append(f"{ig['load']:.0f}%")
            g_menu.append(f"{ig['load']:.0f}%")
        if ig.get("vram_ded_mb") is not None:
            g_menu.append(f"VRAM {ig['vram_ded_mb']:.0f} MB")
        if ig.get("asic_pwr") is not None:
            g_menu.append(f"{ig['asic_pwr']}W")
        if g_tip:
            parts.append("GPU " + " ".join(g_tip))
        if bat.get("has_battery") and bat.get("percent") is not None:
            parts.append(f"{bat['percent']}% {'AC' if bat.get('ac_online') == 1 else 'DC'}")

        self.tray.update_state(
            tip=" | ".join(parts),
            mode_label=mode_lbl,
            accent=self._current_theme()["accent"],
            engine_on=self.engine_enabled,
            active_name=self.active_name,
            active_is_eco=self.active_is_eco,
            igpu_label=" • ".join(g_menu),
        )

    def notify_hidden_to_tray(self):
        if self.tray and not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.tray.notify(
                "Workplus Control Center v2",
                "Tetap aktif di latar belakang (Auto-Eco & Auto Game / App berjalan). Klik kanan ikon untuk Keluar.",
            )

    def set_poll_interval(self, label: str):
        self.poll_interval = POLL_OPTIONS.get(label, 0.5)
        self._save_config()
        self._emit()

    def reset_stats(self):
        with self.state_lock:
            self.temp_history.clear()
            self.igpu_temp_history.clear()
            self.fast_history.clear()
            self.slow_history.clear()
            self.stapm_history.clear()
            self.temp_min = None
            self.temp_max = None
            self.temp_sum = 0.0
            self.temp_count = 0
            self.fast_max = None
            self.slow_max = None
            self.stapm_max = None
        self._emit()

    # ---------- Tambahan Tahap 3: Monitor, Auto App, Panduan, Pengaturan ----------

    def _current_poll_label(self) -> str:
        best_lbl = "0.5s"
        best_diff = 999.0
        for lbl, sec in POLL_OPTIONS.items():
            diff = abs(sec - self.poll_interval)
            if diff < best_diff:
                best_diff = diff
                best_lbl = lbl
        return best_lbl

    def _refresh_diag_cache(self) -> dict:
        winring_path = os.path.join(APP_DIR, "WinRing0x64.sys")
        self._diag_cache = {
            "is_admin": self._is_admin,
            "ryzenadj_path": RYZENADJ_PATH,
            "ryzenadj_exists": os.path.exists(RYZENADJ_PATH),
            "winring_path": winring_path,
            "winring_exists": os.path.exists(winring_path),
            "app_dir": APP_DIR,
            "config_path": CONFIG_PATH,
            "config_exists": os.path.exists(CONFIG_PATH),
            "tray_active": self.tray is not None,
            "tray_err": "" if self.tray is not None else "Tidak aktif",
        }
        return dict(self._diag_cache)

    def refresh_diagnostics(self):
        self._refresh_diag_cache()
        self._set_status("Diagnostik sistem diperbarui.", COLOR_OK)
        self._emit()

    def get_diagnostics(self) -> dict:
        if not self._diag_cache:
            self._refresh_diag_cache()
        with self.state_lock:
            ig_avail = bool(self.last_igpu.get("available", False))
            lat = self.last_latency_ms
            cnt = self.temp_count
            log_cnt = len(self.log_entries)
        return {
            **self._diag_cache,
            "tray_active": self.tray is not None,
            "igpu_available": ig_avail,
            "latency_ms": lat,
            "sample_count": cnt,
            "log_count": log_cnt,
            "rules_count": len(self.app_rules),
            "guide_source": self._guide_cache["source"] if self._guide_cache else "auto",
        }

    def get_running_apps(self, include_system: bool = False) -> list[dict]:
        sys_exclude = {
            "system", "system idle process", "registry", "smss.exe", "csrss.exe",
            "wininit.exe", "services.exe", "lsass.exe", "svchost.exe", "fontdrvhost.exe",
            "dwm.exe", "conhost.exe", "wudfhost.exe", "dllhost.exe", "sihost.exe",
            "taskhostw.exe", "ctfmon.exe", "searchindexer.exe", "spoolsv.exe",
            "memory compression", "audiodg.exe", "msmpeng.exe", "nissrv.exe",
            "securityhealthservice.exe", "runtimebroker.exe", "winlogon.exe",
            "dashost.exe", "aggregatorhost.exe", "sgrmbroker.exe", "searchhost.exe",
            "startmenuexperiencehost.exe", "shellexperiencehost.exe", "textinputhost.exe",
            "widgetservice.exe", "widgets.exe", "lockapp.exe", "werfault.exe",
        }
        procs = get_running_processes()
        self.last_running_procs = set(procs.keys())
        existing = {r["exe"].lower() for r in self.app_rules}
        out = []
        for low, orig in procs.items():
            if not include_system and low in sys_exclude:
                continue
            if not low.endswith(".exe") and not include_system:
                continue
            out.append({"exe": orig, "has_rule": low in existing})
        out.sort(key=lambda x: x["exe"].lower())
        return out

    def _sync_app_status(self):
        if not self.engine_enabled:
            self.app_status_text = "BYPASS (ENGINE OFF)"
            self.app_status_color = TEXT_MUTED
            return
        if not self.app_profiles_enabled:
            self.app_status_text = "NONAKTIF"
            self.app_status_color = TEXT_MUTED
            return
        rules = list(self.app_rules)
        if not rules:
            self.app_status_text = "BELUM ADA ATURAN"
            self.app_status_color = TEXT_MUTED
            return
        if self.active_app_exe and self.active_app_mode:
            disp_exe = next(
                (r["exe"] for r in rules if r["exe"].lower() == self.active_app_exe),
                self.active_app_exe,
            )
            self.app_status_text = f"AKTIF: {disp_exe} -> {self.active_app_mode}"
            self.app_status_color = TURBO_ACCENT if self.active_app_mode == "Turbo" else COLOR_OK
            return
        running = set(self.last_running_procs)
        if running:
            ac = self.last_battery.get("ac_online")
            on_bat_eco_guard = ac == 0 and self.eco["auto_on_battery"]
            for r in rules:
                if not r.get("enabled", True):
                    continue
                low = r["exe"].lower()
                if low not in running:
                    continue
                if low == self.app_rule_suppressed_exe:
                    self.app_status_text = f"DILEWATI: {r['exe']}"
                    self.app_status_color = COLOR_WARN
                    return
                if on_bat_eco_guard and r["mode"] != "Eco":
                    self.app_status_text = f"ECO GUARD: {r['exe']}"
                    self.app_status_color = ECO_ACCENT
                    return
                if r["mode"].startswith("Slot ") and r["mode"] not in self.custom_slots:
                    self.app_status_text = f"SLOT KOSONG: {r['mode']}"
                    self.app_status_color = COLOR_WARN
                    return
                self.app_status_text = f"TERDETEKSI: {r['exe']} -> {r['mode']}"
                self.app_status_color = ACCENT
                return
        self.app_status_text = "STANDBY • Memantau"
        self.app_status_color = TEXT_MUTED

    def save_app_settings(self, enabled: bool, on_exit: str):
        self.app_profiles_enabled = bool(enabled)
        if on_exit in APP_EXIT_ACTIONS:
            self.app_exit_action = on_exit
        if not self.app_profiles_enabled:
            self.active_app_exe = None
            self.active_app_mode = None
            self.prev_before_app = None
            self.app_status_text = "NONAKTIF"
            self.app_status_color = TEXT_MUTED
        else:
            self.app_status_text = "STANDBY • Memantau" if self.app_rules else "BELUM ADA ATURAN"
            self.app_status_color = TEXT_MUTED
        self._sync_app_status()
        self._save_config()
        self._set_status(
            f"Auto Game / App {'diaktifkan' if self.app_profiles_enabled else 'dinonaktifkan'} (Saat tutup: {self.app_exit_action})",
            COLOR_OK if self.app_profiles_enabled else TEXT_MUTED,
        )
        self._add_log(f"Auto App setting: enabled={self.app_profiles_enabled}, on_exit={self.app_exit_action}")
        self._emit()

    @staticmethod
    def _normalize_exe_name(raw: str) -> str:
        name = str(raw or "").strip().strip('"').strip("'")
        if not name:
            return ""
        name = os.path.basename(name.replace("/", "\\"))
        if not name:
            return ""
        if not name.lower().endswith(".exe"):
            name += ".exe"
        return name

    def add_app_rule(self, exe: str, mode: str):
        clean_exe = self._normalize_exe_name(exe)
        if not clean_exe:
            self._set_status("Nama proses .exe tidak boleh kosong.", COLOR_WARN)
            self._emit()
            return
        if mode not in APP_PROFILE_MODES:
            mode = "Turbo"
        low = clean_exe.lower()
        found = False
        for r in self.app_rules:
            if r["exe"].lower() == low:
                r["exe"] = clean_exe
                r["mode"] = mode
                r["enabled"] = True
                found = True
                break
        if not found:
            self.app_rules.append({"exe": clean_exe, "mode": mode, "enabled": True})
        if self.app_rule_suppressed_exe == low:
            self.app_rule_suppressed_exe = None
        self.last_running_procs = set(get_running_processes().keys())
        self._sync_app_status()
        self._save_config()
        verb = "diperbarui" if found else "ditambahkan"
        self._set_status(f"Aturan {clean_exe} -> {mode} {verb}", COLOR_OK)
        self._add_log(f"Auto App rule {verb}: {clean_exe} -> {mode}")
        self._emit()

    def update_app_rule(self, exe: str, mode: str, enabled: bool):
        low = str(exe or "").strip().lower()
        if mode not in APP_PROFILE_MODES:
            mode = "Turbo"
        target = None
        for r in self.app_rules:
            if r["exe"].lower() == low:
                target = r
                break
        if target is None:
            return
        target["mode"] = mode
        target["enabled"] = bool(enabled)
        if not target["enabled"] and self.active_app_exe == low:
            self.active_app_exe = None
            self.active_app_mode = None
            self.prev_before_app = None
        if target["enabled"] and self.app_rule_suppressed_exe == low:
            self.app_rule_suppressed_exe = None
        self.last_app_attempt = 0.0
        self._sync_app_status()
        self._save_config()
        self._set_status(
            f"Aturan {target['exe']} -> {mode} ({'ON' if target['enabled'] else 'OFF'})",
            COLOR_OK if target["enabled"] else TEXT_MUTED,
        )
        self._emit()

    def delete_app_rule(self, exe: str):
        low = str(exe or "").strip().lower()
        before = len(self.app_rules)
        self.app_rules = [r for r in self.app_rules if r["exe"].lower() != low]
        if len(self.app_rules) == before:
            return
        if self.active_app_exe == low:
            self.active_app_exe = None
            self.active_app_mode = None
            self.prev_before_app = None
        if self.app_rule_suppressed_exe == low:
            self.app_rule_suppressed_exe = None
        if not self.app_rules and self.app_profiles_enabled:
            self.app_status_text = "BELUM ADA ATURAN"
            self.app_status_color = TEXT_MUTED
        self._sync_app_status()
        self._save_config()
        self._set_status(f"Aturan {exe} dihapus (limit aktif tidak diubah)", TEXT_MUTED)
        self._add_log(f"Auto App rule dihapus: {exe}")
        self._emit()

    def move_app_rule(self, exe: str, direction: int):
        low = str(exe or "").strip().lower()
        idx = next((i for i, r in enumerate(self.app_rules) if r["exe"].lower() == low), None)
        if idx is None:
            return
        new_idx = idx + (-1 if direction < 0 else 1)
        if not (0 <= new_idx < len(self.app_rules)):
            return
        self.app_rules[idx], self.app_rules[new_idx] = self.app_rules[new_idx], self.app_rules[idx]
        self._sync_app_status()
        self._save_config()
        self._emit()

    def update_settings(self, values: dict | None):
        src = values if isinstance(values, dict) else {}
        if "poll_label" in src and src["poll_label"] in POLL_OPTIONS:
            self.poll_interval = POLL_OPTIONS[src["poll_label"]]
        if "reapply_enabled" in src:
            self.reapply_enabled = bool(src["reapply_enabled"])
        if "reset_on_close" in src:
            self.reset_on_close = bool(src["reset_on_close"])
        if "minimize_to_tray" in src:
            self.minimize_to_tray = bool(src["minimize_to_tray"])
        self._save_config()
        self._set_status("Pengaturan aplikasi disimpan.", COLOR_OK)
        self._add_log(
            f"Pengaturan: poll={self._current_poll_label()}, lock={self.reapply_enabled}, "
            f"tray={self.minimize_to_tray}, reset_close={self.reset_on_close}"
        )
        self._emit()

    def clear_logs(self):
        with self.state_lock:
            self.log_entries.clear()
        self._add_log("Log aktivitas dibersihkan.")
        self._emit()

    def export_logs(self) -> dict:
        with self.state_lock:
            lines = list(self.log_entries)
        if not lines:
            return {"ok": False, "message": "Log masih kosong."}
        try:
            folder = os.path.dirname(CONFIG_PATH)
            os.makedirs(folder, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            out_path = os.path.join(folder, f"workplus_log_{stamp}.txt")
            with open(out_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            self._add_log(f"Log diekspor ke {out_path}")
            self._set_status(f"Log tersimpan: {os.path.basename(out_path)}", COLOR_OK)
            self._emit()
            return {"ok": True, "path": out_path, "message": f"Log disimpan ke {out_path}"}
        except Exception as e:
            return {"ok": False, "message": f"Gagal ekspor log: {e}"}

    def open_app_folder(self) -> dict:
        try:
            if sys.platform == "win32":
                os.startfile(APP_DIR)
            return {"ok": True, "path": APP_DIR}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def open_config_folder(self) -> dict:
        try:
            folder = os.path.dirname(CONFIG_PATH)
            os.makedirs(folder, exist_ok=True)
            if sys.platform == "win32":
                os.startfile(folder)
            return {"ok": True, "path": folder}
        except Exception as e:
            return {"ok": False, "message": str(e)}

    @staticmethod
    def _builtin_guide_sections() -> list[dict]:
        return [
            {
                "id": "kamus-watt",
                "title": "Kamus Watt & Suhu",
                "badge": "DASAR",
                "summary": "Arti setiap parameter daya RyzenAdj yang mengatur performa dan suhu AMD Ryzen 5 6600H.",
                "blocks": [
                    {
                        "type": "kv",
                        "title": "Parameter Daya & Termal",
                        "items": [
                            {"k": "STAPM Limit", "v": "Batas daya rata-rata jangka panjang (Skin Temperature Aware Power Management). Menjaga suhu sasis tetap stabil selama sesi panjang."},
                            {"k": "PPT Fast (Boost)", "v": "Batas lonjakan daya singkat saat membuka aplikasi, loading game, atau beban burst mendadak."},
                            {"k": "PPT Slow (Sustained)", "v": "Batas daya berkelanjutan selama beban sedang hingga berat (render, gaming panjang)."},
                            {"k": "APU Slow Limit", "v": "Batas gabungan CPU + iGPU Radeon 660M. Aktifkan 'Link APU = Slow' bila ingin ikut nilai PPT Slow secara otomatis."},
                            {"k": "Batas Suhu (Tctl)", "v": "Plafon suhu inti CPU. Saat menyentuh nilai ini, clock akan diturunkan perlahan agar aman (throttling)."},
                        ],
                    },
                    {
                        "type": "kv",
                        "title": "Processor Performance Boost Mode (powercfg)",
                        "items": [
                            {"k": "Jangan ubah (-1)", "v": "Membiarkan mode boost Windows sesuai setelan aktif saat ini."},
                            {"k": "Disabled (0)", "v": "Mematikan Turbo Boost — paling adem & hemat baterai (cocok untuk Eco dan Silent)."},
                            {"k": "Efficient (3)", "v": "Boost efisien — naik clock saat perlu dengan lonjakan voltase lebih terkendali (dipakai di Balance)."},
                            {"k": "Aggressive (2)", "v": "Boost maksimal untuk respons tercepat (dipakai di Turbo & Default Advan)."},
                        ],
                    },
                ],
            },
            {
                "id": "profil-mode",
                "title": "Profil Mode Kerja",
                "badge": "PRESET",
                "summary": "Perbandingan profil bawaan pada Workplus Control Center v2 beserta rekomendasi pemakaian harian.",
                "blocks": [
                    {
                        "type": "table",
                        "title": "Ringkasan Batas Daya",
                        "headers": ["Mode", "PPT Fast / Slow", "STAPM", "Tctl", "Boost", "Cocok Untuk"],
                        "rows": [
                            ["Ultra Eco", "8 / 6 W", "6 W", "62°C", "Disabled (0)", "Dokumen & baca"],
                            ["Eco Harian", "12 / 8 W", "8 W", "65°C", "Disabled (0)", "Word + YouTube 1080p"],
                            ["Eco Responsif", "15 / 10 W", "10 W", "68°C", "Disabled (0)", "Multitasking baterai"],
                            ["Silent", "35 / 30 W", "30 W", "75°C", "Disabled (0)", "Kerja tenang & dingin"],
                            ["Balance", "45 / 35 W", "35 W", "80°C", "Efficient (3)", "Coding, browser, harian"],
                            ["Turbo", "45 / 45 W", "45 W", "89°C", "Aggressive (2)", "Gaming & render"],
                            ["Default Advan", "55 / 44 W", "54 W", "100°C", "Aggressive (2)", "Reset bawaan pabrik"],
                        ],
                    },
                    {
                        "type": "bullets",
                        "title": "Custom Tuning & Slot 1–3",
                        "items": [
                            "Rentang slider bebas adalah 5–65 W dan suhu 60–100°C, namun daya efektif tetap tunduk pada batas firmware EC dan adaptor charger.",
                            "Simpan racikan favorit ke Slot 1, Slot 2, atau Slot 3 agar mudah dipanggil manual maupun otomatis lewat halaman Auto Game / App.",
                            "Gunakan 'Reset Default' di pojok kanan bawah kapan saja untuk mengembalikan limit ke 54W / 100°C.",
                        ],
                    },
                ],
            },
            {
                "id": "otomatisasi",
                "title": "Auto-Eco & Auto Game / App",
                "badge": "OTOMATIS",
                "summary": "Aturan prioritas agar peralihan profil baterai dan profil game/aplikasi tidak saling bertabrakan.",
                "blocks": [
                    {
                        "type": "bullets",
                        "title": "Urutan Prioritas Aturan",
                        "items": [
                            "Saat laptop berjalan di baterai (DC) dan 'Auto-Eco saat cabut charger' aktif, aturan Auto App non-Eco akan ditahan (ECO GUARD) supaya baterai tidak cepat habis.",
                            "Saat banyak aplikasi yang punya aturan berjalan bersamaan, aturan dengan posisi paling atas di daftar akan diprioritaskan (gunakan panah naik/turun).",
                            "Jika kamu mengganti mode secara manual selagi aplikasi terdaftar masih aktif, aturan itu ditandai 'Dilewati (manual)' dan tidak memaksa kembali sampai aplikasi tersebut ditutup.",
                            "Tombol X pada jendela menyembunyikan aplikasi ke System Tray (jika opsi Minimize ke Tray aktif) agar Auto-Eco dan Auto App tetap bekerja di latar belakang.",
                        ],
                    },
                    {
                        "type": "kv",
                        "title": "Aksi Saat Aplikasi Ditutup",
                        "items": [
                            {"k": "Kembalikan sebelumnya", "v": "Mengembalikan mode persis sebelum aplikasi dibuka (atau Default Advan jika sebelumnya standby)."},
                            {"k": "Reset Default", "v": "Selalu mengembalikan ke limit bawaan 54W / 100°C."},
                            {"k": "Balance / Silent / Eco", "v": "Langsung berpindah ke mode pilihan setelah aplikasi ditutup."},
                        ],
                    },
                ],
            },
            {
                "id": "keamanan",
                "title": "Tips Aman Workplus 6600H",
                "badge": "HARDWARE",
                "summary": "Panduan menjaga suhu, kestabilan VRM, dan usia baterai pada Advan Workplus Ryzen 5 6600H.",
                "blocks": [
                    {
                        "type": "bullets",
                        "title": "Rekomendasi Harian",
                        "items": [
                            "Suhu berkelanjutan 70–85°C tergolong wajar saat beban berat; bila sering menembus 90°C, turunkan STAPM/PPT Slow ke 35–40 W atau Tctl ke 82–85°C.",
                            "Aktifkan 'Auto-Lock Limit (Re-apply)' agar limit yang sempat di-reset oleh firmware/sleep mode dikunci ulang otomatis.",
                            "Gunakan 'Slow polling di mode Eco (3s)' saat memakai baterai untuk meminimalkan wake-up CPU.",
                            "Pastikan ventilasi bawah laptop tidak tertutup kain/kasur ketika menjalankan Turbo 45/45 W.",
                        ],
                    },
                ],
            },
            {
                "id": "troubleshoot",
                "title": "Troubleshooting & WinRing0",
                "badge": "SOLUSI",
                "summary": "Solusi cepat jika sensor tidak terbaca atau muncul error Unable to get os_access Obj.",
                "blocks": [
                    {
                        "type": "kv",
                        "title": "Cek Wajib Bila Error rc=4294967295",
                        "items": [
                            {"k": "Hak Administrator", "v": "Aplikasi wajib berjalan sebagai Admin. Cek chip status 'Hak Administrator' di halaman Pengaturan & Diagnostik."},
                            {"k": "File WinRing0x64.sys", "v": "Pastikan ada di folder C:\\RyzenAdj\\. Jika hilang karena karantina, tambahkan C:\\RyzenAdj ke Exclusion Windows Defender lalu pulihkan."},
                            {"k": "Vulnerable Driver Blocklist", "v": "Jika Windows memblokir driver, cek opsi Microsoft Vulnerable Driver Blocklist di Windows Security -> Core isolation details lalu restart."},
                            {"k": "Catatan Keamanan", "v": "Pengecualian Defender dan menonaktifkan Blocklist menurunkan proteksi kernel; hanya lakukan jika menggunakan arsip RyzenAdj tepercaya."},
                        ],
                    },
                    {
                        "type": "bullets",
                        "title": "Gejala Umum Lain",
                        "items": [
                            "Sensor iGPU Radeon 660M kosong: pastikan driver resmi AMD Adrenalin terpasang (atiadlxx.dll di System32).",
                            "Watt aktual berbeda sesaat dari slider: wajar karena SMU memproses transisi bertahap dan suhu/beban aktual menentukan tarikan daya (limit tetap sesuai target).",
                        ],
                    },
                ],
            },
        ]

    @staticmethod
    def _normalize_guide_module(mod) -> list[dict]:
        candidates = []
        for attr in ("GUIDE_SECTIONS", "SECTIONS", "GUIDE_DATA", "USER_GUIDE", "GUIDE_PAGES", "GUIDE", "DATA"):
            val = getattr(mod, attr, None)
            if isinstance(val, (list, dict)) and val:
                candidates.append(val)
        if not candidates:
            for name in dir(mod):
                if name.startswith("_"):
                    continue
                val = getattr(mod, name, None)
                if isinstance(val, list) and len(val) >= 2 and isinstance(val[0], dict):
                    candidates.append(val)
                    break

        if not candidates:
            return []

        raw = candidates[0]
        sections: list[dict] = []

        def to_text(x) -> str:
            if isinstance(x, str):
                return x.strip()
            if isinstance(x, dict):
                return " • ".join(f"{k}: {v}" for k, v in x.items() if v is not None)
            return str(x).strip()

        def entry_to_blocks(entry) -> list[dict]:
            blocks = []
            if isinstance(entry, str):
                return [{"type": "text", "text": entry}]
            if not isinstance(entry, dict):
                if isinstance(entry, list):
                    return [{"type": "bullets", "items": [to_text(i) for i in entry if to_text(i)]}]
                return [{"type": "text", "text": str(entry)}]

            for bkey in ("body", "text", "content", "description"):
                v = entry.get(bkey)
                if isinstance(v, str) and v.strip():
                    blocks.append({"type": "text", "text": v.strip()})
                elif isinstance(v, list) and v:
                    if all(isinstance(i, dict) and ("k" in i or "term" in i or "label" in i or "name" in i) for i in v):
                        blocks.append({
                            "type": "kv",
                            "items": [
                                {
                                    "k": str(i.get("k") or i.get("term") or i.get("label") or i.get("name") or ""),
                                    "v": str(i.get("v") or i.get("desc") or i.get("value") or i.get("detail") or i.get("text") or ""),
                                }
                                for i in v
                            ],
                        })
                    else:
                        blocks.append({"type": "bullets", "items": [to_text(i) for i in v if to_text(i)]})

            for ikey in ("items", "points", "tips", "bullets", "cards", "entries"):
                v = entry.get(ikey)
                if isinstance(v, list) and v:
                    if all(isinstance(i, dict) and len(i) >= 2 for i in v):
                        kv = []
                        for i in v:
                            k = i.get("k") or i.get("title") or i.get("term") or i.get("name") or i.get("label") or ""
                            d = i.get("v") or i.get("desc") or i.get("body") or i.get("text") or i.get("detail") or i.get("value") or ""
                            if k or d:
                                kv.append({"k": str(k), "v": str(d)})
                        if kv:
                            blocks.append({"type": "kv", "items": kv})
                    elif all(isinstance(i, (tuple, list)) and len(i) == 2 for i in v):
                        blocks.append({"type": "kv", "items": [{"k": str(a), "v": str(b)} for a, b in v]})
                    else:
                        blocks.append({"type": "bullets", "items": [to_text(i) for i in v if to_text(i)]})
                elif isinstance(v, dict) and v:
                    blocks.append({"type": "kv", "items": [{"k": str(k), "v": to_text(val)} for k, val in v.items()]})

            for skey in ("subsections", "sections"):
                sv = entry.get(skey)
                if isinstance(sv, list):
                    for sub in sv:
                        if isinstance(sub, dict):
                            stitle = str(sub.get("title") or sub.get("heading") or "")
                            sblocks = entry_to_blocks(sub)
                            for sb in sblocks:
                                if stitle and not sb.get("title"):
                                    sb["title"] = stitle
                                blocks.append(sb)
            return blocks

        if isinstance(raw, list):
            for idx, item in enumerate(raw):
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title") or item.get("heading") or item.get("name") or f"Bagian {idx + 1}")
                summary = str(item.get("summary") or item.get("subtitle") or item.get("desc") or "")
                badge = str(item.get("badge") or item.get("tag") or "INFO").upper()[:12]
                blocks = entry_to_blocks(item)
                if blocks or summary:
                    sections.append({
                        "id": f"ext-{idx}",
                        "title": title,
                        "badge": badge,
                        "summary": summary,
                        "blocks": blocks,
                    })
        elif isinstance(raw, dict):
            for idx, (k, v) in enumerate(raw.items()):
                blocks = entry_to_blocks(v)
                if blocks:
                    sections.append({
                        "id": f"ext-{idx}",
                        "title": str(k),
                        "badge": "PANDUAN",
                        "summary": "",
                        "blocks": blocks,
                    })
        return sections

    def get_guide_data(self) -> dict:
        if self._guide_cache is not None:
            return self._guide_cache
        for candidate in (
            os.path.join(APP_DIR, "user_guide_data.py"),
            os.path.join(PARENT_DIR, "user_guide_data.py"),
        ):
            if os.path.exists(candidate):
                try:
                    spec = importlib.util.spec_from_file_location("user_guide_data_ext", candidate)
                    if spec and spec.loader:
                        mod = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(mod)
                        parsed = self._normalize_guide_module(mod)
                        if len(parsed) >= 2:
                            self._guide_cache = {"source": "user_guide_data.py", "sections": parsed}
                            return self._guide_cache
                except Exception as e:
                    self._add_log(f"Panduan eksternal dilewati ({type(e).__name__}).")
        self._guide_cache = {"source": "built-in", "sections": self._builtin_guide_sections()}
        return self._guide_cache


    def shutdown(self):
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self.stop_event.set()
        if self._monitor_thread and self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=1.2)
        if self.tray is not None:
            self.tray.stop()
            self.tray = None
        self.igpu_monitor.close()
        if self.reset_on_close and self.active_cfg is not None:
            self._apply_profile(DEFAULT_PROFILE, set_boost=True)