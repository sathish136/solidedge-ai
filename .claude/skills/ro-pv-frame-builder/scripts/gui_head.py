"""Common header of the GUI scripts (same as the head of TEST-RO-FRAME-B\\gui_editdef.py): Solid Edge GUI driver
(se_gui_driver, pywinauto), Windows-key pause / continue, ribbon button press, command-bar move, PathFinder
right-click mini-toolbar (ctx / ctx_at). Usage in a script: `from gui_head import *` (run it detached, see SKILL.md).
Hands off the PC while a GUI script runs; the Windows key pauses / continues it."""
import sys, os, time, math, threading, traceback
sys.path.insert(0, r"C:\Users\Administrator\Documents\api\skid")
import pythoncom, win32api, win32gui, win32process
from win32com.client import dynamic
import se_gui_driver as G
import ro_skid_build06 as B
from pywinauto import Desktop
from PIL import ImageGrab
log = B.log
G.Driver._remember = lambda self: None
PAUSE = {"on": False}


def _watch():
    prev = False
    while True:
        down = bool(win32api.GetAsyncKeyState(0x5B) & 0x8000) or bool(win32api.GetAsyncKeyState(0x5C) & 0x8000)
        if down and not prev:
            PAUSE["on"] = not PAUSE["on"]; log("WINDOWS KEY ->", "PAUSED" if PAUSE["on"] else "CONTINUE")
        prev = down; time.sleep(0.05)


threading.Thread(target=_watch, daemon=True).start()
_click = G.Driver.click


def _paused_click(self, xy, **kw):
    while PAUSE["on"]: time.sleep(0.3)
    return _click(self, xy, **kw)


G.Driver.click = _paused_click
app = dynamic.Dispatch(pythoncom.GetActiveObject("SolidEdge.Application").QueryInterface(pythoncom.IID_IDispatch))
d = G.Driver(log=log)


def press(nm, anywin=False):
    """Click a visible ribbon / command-bar button by its UIA name (e.g. 'Distance Between', 'Connect', 'Finish')."""
    wins = Desktop(backend="uia").windows() if anywin else [Desktop(backend="uia").window(handle=d.hwnd)]
    for w in wins:
        try:
            for e in w.descendants(control_type="Button"):
                if (e.element_info.name or "") == nm and e.rectangle().width() > 0:
                    rc = e.rectangle(); d.click(((rc.left + rc.right) // 2, (rc.top + rc.bottom) // 2)); time.sleep(1.3); return True
        except Exception: pass
    return False


def bar_away(title):
    """Move a floating command bar (e.g. '3D Line', 'Cut') off the drawing area."""
    hs = []
    def cb(h, _):
        if win32gui.IsWindowVisible(h) and win32process.GetWindowThreadProcessId(h)[1] == d.pid and win32gui.GetWindowText(h) == title: hs.append(h)
        return True
    win32gui.EnumWindows(cb, None)
    for h in hs:
        r = win32gui.GetWindowRect(h); win32gui.MoveWindow(h, 1930, 560, r[2] - r[0], r[3] - r[1], True)


def ctx_at(pt, item):
    """Right-click a screen point (e.g. a PathFinder entry) and click a mini-toolbar item ('Edit Profile', 'Edit Definition')."""
    d.click(pt); time.sleep(0.6); d.click(pt, right=True)
    for k in range(12):
        time.sleep(0.4); hs = []
        def cb(h, _):
            if win32gui.IsWindowVisible(h) and win32gui.GetClassName(h) in ("XTPToolBar", "XTPPopupBar"): hs.append(h)
            return True
        win32gui.EnumWindows(cb, None)
        for h in hs:
            try:
                for e in Desktop(backend="uia").window(handle=h).descendants():
                    if e.element_info.name == item:
                        rr = e.rectangle(); d.click(((rr.left + rr.right) // 2, (rr.top + rr.bottom) // 2)); return True
            except Exception: pass
    return False


def ctx(path, item):
    el = d.pathfinder(*path); r = el.rectangle()
    return ctx_at((r.left + 50, (r.top + r.bottom) // 2), item)


def lays():
    f = app.ActiveDocument
    return {f.Layouts.Item(i).Name: f.Layouts.Item(i) for i in range(1, f.Layouts.Count + 1)}


def st():
    """Layout status per sketch: 0 OK, 1 failed, 2 warned (1216476310 + n)."""
    f = app.ActiveDocument
    return [(f.Layouts.Item(i).Name, f.Layouts.Item(i).Status - 1216476310) for i in range(1, f.Layouts.Count + 1)]
