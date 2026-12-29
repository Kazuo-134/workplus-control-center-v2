import ctypes
import json
import os
from pathlib import Path
import sys
import threading
import webview

from backend import (
    ACCENT,
    WorkplusBackend,
    blend_hex,
    hex_to_colorref,
    is_admin,
)

WINDOW_TITLE = "Workplus Control Center v2"
UI_INDEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "index.html")


def ensure_admin():
    if sys.platform != "win32" or is_admin():
        return
    if getattr(sys, "frozen", False):
        params = " ".join(f'"{a}"' for a in sys.argv[1:])
        cwd = os.path.dirname(sys.executable)
    else:
        script = os.path.abspath(sys.argv[0])
        params = " ".join(f'"{a}"' for a in [script, *sys.argv[1:]])
        cwd = os.path.dirname(script)
    rc = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", sys.executable, params, cwd, 1
    )
    if rc <= 32:
        print(f"Gagal meminta izin Administrator (kode {rc}).")
    sys.exit(0)


def apply_win_chrome(border_hex: str):
    if sys.platform != "win32":
        return
    try:
        hwnd = ctypes.windll.user32.FindWindowW(None, WINDOW_TITLE)
        if not hwnd:
            return
        dwm = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
        dwm.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(dark), ctypes.sizeof(dark))
        caption = ctypes.c_int(hex_to_colorref("#06080E"))
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(caption), ctypes.sizeof(caption))
        text_c = ctypes.c_int(hex_to_colorref("#EEF4FF"))
        dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(text_c), ctypes.sizeof(text_c))
        b_col = ctypes.c_int(hex_to_colorref(blend_hex(border_hex, "#06080E", 0.55)))
        dwm.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(b_col), ctypes.sizeof(b_col))
    except Exception:
        pass


class BridgeApi:
    """Seluruh atribut internal diawali '_' agar pywebview tidak memindainya ke JS."""

    def __init__(self, backend: WorkplusBackend):
        self._backend = backend
        self._window = None
        self._page_ready = False
        self._force_quit = False
        self._destroyed = False
        self._last_accent = ""

    def _attach_window(self, window):
        self._window = window

    def _push_snapshot(self, snap: dict):
        accent = snap.get("theme", {}).get("accent", ACCENT)
        if accent != self._last_accent:
            self._last_accent = accent
            apply_win_chrome(accent)
        if not self._page_ready or self._destroyed or self._window is None:
            return
        try:
            payload = json.dumps(snap, ensure_ascii=False)
            self._window.evaluate_js(f"window.__onTelemetry && window.__onTelemetry({payload});")
        except Exception:
            pass

    def _show_window(self):
        if self._window is None or self._destroyed:
            return
        try:
            if hasattr(self._window, "restore"):
                self._window.restore()
            self._window.show()
            if hasattr(self._window, "on_top"):
                self._window.on_top = True
                threading.Timer(0.15, lambda: setattr(self._window, "on_top", False)).start()
        except Exception:
            pass

    def _exit_app(self):
        self._force_quit = True
        self._destroyed = True
        self._backend.shutdown()
        if self._window is not None:
            try:
                self._window.destroy()
            except Exception:
                pass

    # --- Endpoint publik (window.pywebview.api.*) ---

    def mark_ui_ready(self) -> dict:
        self._page_ready = True
        snap = self._backend.get_snapshot()
        self._last_accent = snap.get("theme", {}).get("accent", ACCENT)
        apply_win_chrome(self._last_accent)
        return snap

    def get_state(self) -> dict:
        return self._backend.get_snapshot()

    def apply_preset(self, mode_name: str) -> dict:
        self._backend.apply_preset(mode_name)
        return self._backend.get_snapshot()

    def apply_eco(self, tier_name: str | None = None) -> dict:
        self._backend.apply_selected_eco_tier(tier_name)
        return self._backend.get_snapshot()

    def save_eco(self, values: dict, apply_now: bool = False) -> dict:
        self._backend.save_eco(values, apply_now=bool(apply_now))
        return self._backend.get_snapshot()

    def apply_custom(self, values: dict) -> dict:
        self._backend.apply_custom(values)
        return self._backend.get_snapshot()

    def save_slot(self, slot_name: str, values: dict) -> dict:
        self._backend.save_slot(slot_name, values)
        return self._backend.get_snapshot()

    def apply_slot(self, slot_name: str) -> dict:
        self._backend.apply_slot(slot_name)
        return self._backend.get_snapshot()

    def delete_slot(self, slot_name: str) -> dict:
        self._backend.delete_slot(slot_name)
        return self._backend.get_snapshot()

    def reset_default(self) -> dict:
        self._backend.reset_default()
        return self._backend.get_snapshot()

    def toggle_engine(self) -> dict:
        self._backend.toggle_engine()
        return self._backend.get_snapshot()

    def set_poll_interval(self, label: str) -> dict:
        self._backend.set_poll_interval(label)
        return self._backend.get_snapshot()

    def reset_stats(self) -> dict:
        self._backend.reset_stats()
        return self._backend.get_snapshot()

    # --- Auto Game / App ---

    def save_app_settings(self, enabled: bool, on_exit: str) -> dict:
        self._backend.save_app_settings(bool(enabled), str(on_exit))
        return self._backend.get_snapshot()

    def add_app_rule(self, exe: str, mode: str) -> dict:
        self._backend.add_app_rule(str(exe), str(mode))
        return self._backend.get_snapshot()

    def update_app_rule(self, exe: str, mode: str, enabled: bool) -> dict:
        self._backend.update_app_rule(str(exe), str(mode), bool(enabled))
        return self._backend.get_snapshot()

    def delete_app_rule(self, exe: str) -> dict:
        self._backend.delete_app_rule(str(exe))
        return self._backend.get_snapshot()

    def move_app_rule(self, exe: str, direction: int) -> dict:
        self._backend.move_app_rule(str(exe), int(direction))
        return self._backend.get_snapshot()

    def get_running_apps(self, include_system: bool = False) -> list:
        return self._backend.get_running_apps(include_system=bool(include_system))

    def browse_exe(self) -> dict:
        if self._window is None:
            return {"ok": False, "exe": "", "path": ""}
        try:
            dlg_type = getattr(getattr(webview, "FileDialog", None), "OPEN", None)
            if dlg_type is None:
                dlg_type = getattr(webview, "OPEN_DIALOG", 10)
            res = self._window.create_file_dialog(
                dlg_type,
                allow_multiple=False,
                file_types=("Aplikasi Windows (*.exe)", "Semua file (*.*)"),
            )
            if res and len(res) > 0:
                full = str(res[0])
                return {"ok": True, "exe": os.path.basename(full), "path": full}
            return {"ok": False, "exe": "", "path": ""}
        except Exception as e:
            return {"ok": False, "exe": "", "path": "", "error": str(e)}

    # --- Panduan, Pengaturan, Diagnostik & Log ---

    def get_guide_data(self) -> dict:
        return self._backend.get_guide_data()

    def update_settings(self, values: dict) -> dict:
        self._backend.update_settings(values)
        return self._backend.get_snapshot()

    def clear_logs(self) -> dict:
        self._backend.clear_logs()
        return self._backend.get_snapshot()

    def export_logs(self) -> dict:
        return self._backend.export_logs()

    def open_app_folder(self) -> dict:
        return self._backend.open_app_folder()

    def open_config_folder(self) -> dict:
        return self._backend.open_config_folder()

    def refresh_diagnostics(self) -> dict:
        self._backend.refresh_diagnostics()
        return self._backend.get_snapshot()


def main():
    ensure_admin()

    api_holder = {}
    backend = WorkplusBackend(
        on_update=lambda snap: api_holder["api"]._push_snapshot(snap),
        on_open_window=lambda: api_holder["api"]._show_window(),
        on_exit_app=lambda: api_holder["api"]._exit_app(),
    )
    api = BridgeApi(backend)
    api_holder["api"] = api

    window = webview.create_window(
        title=WINDOW_TITLE,
        url=Path(UI_INDEX).as_uri(),
        js_api=api,
        width=1020,
        height=650,
        min_size=(840, 560),
        background_color="#06080E",
        resizable=True,
        text_select=False,
    )
    api._attach_window(window)

    def on_shown():
        apply_win_chrome(backend._current_theme()["accent"])
        backend.start()

    def on_closing():
        if api._force_quit:
            api._destroyed = True
            backend.shutdown()
            return True
        if backend.minimize_to_tray and backend.tray is not None:
            backend.notify_hidden_to_tray()
            threading.Timer(0.04, window.hide).start()
            return False
        api._destroyed = True
        backend.shutdown()
        return True

    window.events.shown += on_shown
    window.events.closing += on_closing

    webview.start(debug=False)


if __name__ == "__main__":
    main()
