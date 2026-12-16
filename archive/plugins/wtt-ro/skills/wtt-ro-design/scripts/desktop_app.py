"""Design Studio as a desktop app: the same React UI in its own window (Edge WebView2), no browser.

    pythonw desktop_app.py          # what the desktop shortcut runs

* Reuses the Design Studio server when one is already listening on 127.0.0.1:8765, otherwise starts
  it in this process (waitress, localhost only) and stops with the window.
* Login cookie, window size and position persist in AI-DESIGNS\\UI\\work\\desktop (WebView2 profile).
* `python -I desktop_app.py --shortcut` (re)creates the "WTT Design Studio" desktop shortcut with the WTT icon.
"""
import os
import socket
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)
ICON = os.path.join(ROOT, "ui", "design_studio.ico")
PORT = int(os.environ.get("WTT_UI_PORT", "8765"))
URL = f"http://127.0.0.1:{PORT}/app"
APP_ID = "WTTInternational.DesignStudio"


def _work():
    out = os.environ.get("WTT_OUT_ROOT", r"C:\Users\Administrator\Desktop\ST8 3d\AI-DESIGNS\UI")
    p = os.path.join(out, "work", "desktop")
    os.makedirs(p, exist_ok=True)
    return p


def server_up(timeout=0.6):
    try:
        with urllib.request.urlopen(URL, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def start_server():
    """Run the Flask app with waitress in a daemon thread (dies with the window)."""
    import ui_app
    from waitress import serve

    def run():
        serve(ui_app.app, listen=f"127.0.0.1:{PORT} [::1]:{PORT}", threads=16, _quiet=True)
    threading.Thread(target=run, daemon=True).start()
    for _ in range(100):
        if server_up(0.4):
            return True
        time.sleep(0.15)
    return False


def make_icon():
    if not os.path.exists(ICON):
        import make_icon as mi                            # navy tile, orange ring, WTT emblem
        mi.main()
    return ICON


_WIN = {"w": None, "max": True}


def _fill_work_area(w):
    """Frameless 'maximize' that keeps the taskbar visible (native maximize would cover it)."""
    from System.Windows.Forms import Screen
    a = Screen.FromControl(w.native).WorkingArea if w.native else Screen.PrimaryScreen.WorkingArea
    w.move(a.X, a.Y)
    w.resize(a.Width, a.Height)


class Api:
    """Window controls for the app's own (navy) title bar; the native white one is hidden."""

    def minimize(self):
        _WIN["w"].minimize()

    def toggle_max(self):
        w = _WIN["w"]
        if _WIN["max"]:
            w.resize(1400, 860)
            w.move(80, 60)
        else:
            _fill_work_area(w)
        _WIN["max"] = not _WIN["max"]
        return _WIN["max"]

    def is_max(self):
        return _WIN["max"]

    def close(self):
        _WIN["w"].destroy()


def make_shortcut():
    """Desktop shortcut -> pythonw desktop_app.py with the WTT icon."""
    import win32com.client
    make_icon()
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    desk = os.path.join(os.path.expanduser("~"), "Desktop")
    lnk = os.path.join(desk, "WTT Design Studio.lnk")
    sh = win32com.client.Dispatch("WScript.Shell")
    s = sh.CreateShortcut(lnk)
    s.TargetPath = pyw
    s.Arguments = f'-I "{os.path.abspath(__file__)}"'
    s.WorkingDirectory = HERE
    s.IconLocation = ICON
    s.Description = "WTT Design Studio - engineering design automation"
    s.Save()
    return lnk


def main():
    if "--shortcut" in sys.argv:
        print(make_shortcut())
        return
    if sys.executable.lower().endswith("pythonw.exe"):       # no console: keep a log instead
        log = open(os.path.join(_work(), "desktop_app.log"), "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "WTT Design Studio desktop starting")
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)   # own taskbar button + icon
    except Exception:
        pass
    own = False
    if not server_up():
        own = start_server()
        if not own:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, f"WTT Design Studio could not start its server on port {PORT}.\nSee {_work()}\\desktop_app.log",
                                             "WTT Design Studio", 0x10)
            return
    print("server:", "started in this process" if own else "already running", URL)
    import webview
    icon = make_icon()
    win = webview.create_window("WTT Design Studio", URL, width=1560, height=960, min_size=(1100, 700),
                                background_color="#062c69", text_select=True, zoomable=True,
                                frameless=True, easy_drag=False, js_api=Api())
    _WIN["w"] = win

    def on_shown():
        try:                                                  # WinForms window icon (taskbar + title bar)
            import clr  # noqa: F401  (pythonnet, used by pywebview on Windows)
            from System.Drawing import Icon
            win.native.Icon = Icon(icon)
        except Exception as ex:
            print("icon:", ex)
        try:
            _fill_work_area(win)
        except Exception as ex:
            print("fill:", ex)
    win.events.shown += on_shown
    webview.start(gui="edgechromium", private_mode=False, storage_path=_work(), debug=False)
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "window closed")


if __name__ == "__main__":
    main()
