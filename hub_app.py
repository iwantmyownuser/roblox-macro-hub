"""Roblox Macro Hub - one macro app with many games. Windows and Mac.
Watches Roblox's own log to see which game you are in, then opens and selects it.

Steps, one per line:
    press e          tap a key
    hold w 5         hold a key for 5 seconds
    click 500 300    click that spot on the screen
    wait 2           wait 2 seconds
    # note           ignored
"""
import ctypes
import hashlib
import json
import os
import plistlib
import random
import re
import socket
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
import zlib
from tkinter import font as tkfont
from tkinter import messagebox, simpledialog, ttk

VERSION = 44
UPDATE_URL = "https://raw.githubusercontent.com/iwantmyownuser/roblox-macro-hub/main/"
UPDATE_API = "https://api.github.com/repos/iwantmyownuser/roblox-macro-hub/commits/main"
# The installed launcher (roblox_macro_hub.py) sets these. It runs this file.
LAUNCHER = os.environ.get("MACRO_HUB_LAUNCHER", os.path.abspath(__file__))
UPDATE_DIR = os.environ.get("MACRO_HUB_UPDATES", "")
SAVE_FILE = os.path.join(os.path.expanduser("~"), "RobloxMacroHub.json")
PORT = 48731  # local only: stops two copies running at once
IDLE_AFTER = 10 * 60  # Roblox disconnects after 20 minutes without input
BLANK = """# Write your steps here, one per line. Example:
# hold w 3
# press e
# wait 2
"""
EXAMPLE = """# Example only. Replace with steps for your game.
hold w 3
press e
wait 2
hold s 3
wait 5
"""

# ---------------------------------------------------------------- Windows
if sys.platform == "win32":
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    kernel32 = ctypes.WinDLL("kernel32")
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
    user32.mouse_event.argtypes = [wintypes.DWORD, wintypes.LONG, wintypes.LONG,
                                   wintypes.DWORD, ctypes.c_size_t]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel32.SetThreadExecutionState.argtypes = [wintypes.DWORD]
    import winreg

    LOG_DIR = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Roblox", "logs")
    RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    HIDDEN = {"creationflags": 0x08000000}  # no console flash

    class ProcessEntry(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD),
                    ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t),
                    ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("priority", wintypes.LONG),
                    ("flags", wintypes.DWORD), ("exe", wintypes.WCHAR * 260)]

    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    for _name in ("Process32FirstW", "Process32NextW"):
        getattr(kernel32, _name).argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessEntry)]

    def roblox_running():
        snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)
        entry = ProcessEntry(size=ctypes.sizeof(ProcessEntry))
        found, more = False, kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more and not found:
            found = entry.exe.lower().startswith("robloxplayer")
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
        kernel32.CloseHandle(snapshot)
        return found

    def set_autostart(on):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if on:
                command = f'"{sys.executable}" "{LAUNCHER}" --background'
                winreg.SetValueEx(key, "RobloxMacroHub", 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, "RobloxMacroHub")
                except FileNotFoundError:
                    pass

    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    except (OSError, AttributeError):
        pass

    KEYS = {c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}
    KEYS.update(space=0x20, backspace=0x08, enter=0x0D, tab=0x09, esc=0x1B, shift=0xA0, ctrl=0xA2,
                left=0x25, up=0x26, right=0x27, down=0x28)
    HOTKEYS = {"F6": 0x75, "F7": 0x76}

    def key_event(name, down):
        vk = KEYS[name]
        flags = (0 if down else 2) | (1 if name in ("left", "up", "right", "down") else 0)
        user32.keybd_event(vk, user32.MapVirtualKeyW(vk, 0), flags, 0)

    def click_at(x, y):
        user32.SetCursorPos(x, y)
        user32.mouse_event(1, 1, 0, 0, 0)  # small nudge so Roblox sees the move
        time.sleep(0.05)
        user32.mouse_event(2, 0, 0, 0, 0)
        time.sleep(0.05)
        user32.mouse_event(4, 0, 0, 0, 0)

    def mouse_move(x, y):
        user32.SetCursorPos(int(x), int(y))
        user32.mouse_event(1, 1, 0, 0, 0)

    def mouse_button(down):
        user32.mouse_event(2 if down else 4, 0, 0, 0, 0)

    user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
    user32.VkKeyScanW.restype = ctypes.c_short

    def tap_char(char):
        """Tap a typed character such as # on whatever keyboard layout is in use."""
        code = user32.VkKeyScanW(char)
        if code == -1:
            return
        vk, shift = code & 0xFF, code & 0x100
        if shift:
            key_event("shift", True)
        user32.keybd_event(vk, user32.MapVirtualKeyW(vk, 0), 0, 0)
        time.sleep(0.05)
        user32.keybd_event(vk, user32.MapVirtualKeyW(vk, 0), 2, 0)
        if shift:
            key_event("shift", False)

    gdi32 = ctypes.WinDLL("gdi32")
    user32.GetDC.restype = wintypes.HDC
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.BitBlt.argtypes = [wintypes.HDC] + [ctypes.c_int] * 4 + [
        wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]

    def roblox_area():
        """Screen position of the game picture: x, y, width, height."""
        hwnd, rect, corner = user32.GetForegroundWindow(), wintypes.RECT(), wintypes.POINT()
        if not hwnd or not user32.GetClientRect(hwnd, ctypes.byref(rect)):
            return None
        user32.ClientToScreen(hwnd, ctypes.byref(corner))
        return (corner.x, corner.y, rect.right, rect.bottom) if rect.right > 200 else None

    def grab(x, y, w, h):
        """Copy part of the screen. Returns pixels (4 bytes each, blue first), width, height, row size."""
        screen = user32.GetDC(None)
        memory = gdi32.CreateCompatibleDC(screen)
        bitmap = gdi32.CreateCompatibleBitmap(screen, w, h)
        old = gdi32.SelectObject(memory, bitmap)
        try:
            gdi32.BitBlt(memory, 0, 0, w, h, screen, x, y, 0x00CC0020)
            gdi32.SelectObject(memory, old)
            header = ctypes.create_string_buffer(struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32,
                                                             0, 0, 0, 0, 0, 0))
            data = ctypes.create_string_buffer(w * h * 4)
            gdi32.GetDIBits(memory, bitmap, 0, h, data, header, 0)
            return data.raw, w, h, w * 4
        finally:
            gdi32.DeleteObject(bitmap)
            gdi32.DeleteDC(memory)
            user32.ReleaseDC(None, screen)

    def can_see_screen():
        return True

    def hotkey_down(name):
        return bool(user32.GetAsyncKeyState(HOTKEYS[name]) & 0x8000)

    def roblox_in_front():
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel32.OpenProcess(0x1000, False, pid.value)
        exe = ""
        if handle:
            buf, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                exe = os.path.basename(buf.value).lower()
            kernel32.CloseHandle(handle)
        title = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, title, 256)
        return exe.startswith("robloxplayer") or (
            exe == "applicationframehost.exe" and title.value == "Roblox")

    class LastInput(ctypes.Structure):
        _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]

    def seconds_idle():
        """Seconds since the last key press or mouse move on this computer."""
        info = LastInput(size=ctypes.sizeof(LastInput))
        user32.GetLastInputInfo(ctypes.byref(info))
        return ((kernel32.GetTickCount() - info.time) & 0xFFFFFFFF) / 1000

    def keep_awake(on):
        kernel32.SetThreadExecutionState(0x80000003 if on else 0x80000000)

    def has_permission():
        return True

# -------------------------------------------------------------------- Mac
elif sys.platform == "darwin":
    app = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")

    class CGPoint(ctypes.Structure):
        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

    app.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
    app.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
    app.CGEventCreateMouseEvent.restype = ctypes.c_void_p
    app.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, CGPoint, ctypes.c_uint32]
    app.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    app.CGEventPost.restype = None
    app.CFRelease.argtypes = [ctypes.c_void_p]
    app.CFRelease.restype = None
    app.CGEventSourceKeyState.argtypes = [ctypes.c_int32, ctypes.c_uint16]
    app.CGEventSourceKeyState.restype = ctypes.c_bool
    app.AXIsProcessTrustedWithOptions.argtypes = [ctypes.c_void_p]
    app.AXIsProcessTrustedWithOptions.restype = ctypes.c_bool
    app.CFDictionaryCreate.restype = ctypes.c_void_p
    app.CFDictionaryCreate.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]

    KEYS = dict(a=0, s=1, d=2, f=3, h=4, g=5, z=6, x=7, c=8, v=9, b=11, q=12, w=13, e=14,
                r=15, y=16, t=17, o=31, u=32, i=34, p=35, l=37, j=38, k=40, n=45, m=46,
                enter=36, backspace=51, tab=48, space=49, esc=53, shift=56, ctrl=59,
                left=123, right=124, down=125, up=126)
    KEYS.update({"1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23,
                 "9": 25, "7": 26, "8": 28, "0": 29})
    HOTKEYS = {"F6": 97, "F7": 98}

    def _post(event):
        if event:
            app.CGEventPost(0, event)
            app.CFRelease(event)

    app.CGEventGetFlags.restype = ctypes.c_uint64
    app.CGEventGetFlags.argtypes = [ctypes.c_void_p]
    app.CGEventSetFlags.restype = None
    app.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]

    def key_event(name, down):
        event = app.CGEventCreateKeyboardEvent(None, KEYS[name], down)
        if event and name not in ("left", "right", "up", "down"):
            # After an arrow key, macOS keeps "fn" on for the next keys, and fn+D starts dictation.
            app.CGEventSetFlags(event, app.CGEventGetFlags(event) & ~0xA00000)
        _post(event)

    def click_at(x, y):
        global _mouse
        _mouse = point = CGPoint(x, y)  # later holds happen here too
        for kind in (5, 1, 2):  # move, button down, button up
            _post(app.CGEventCreateMouseEvent(None, kind, point, 0))
            time.sleep(0.05)

    _mouse = CGPoint(0, 0)

    def mouse_move(x, y):
        global _mouse
        _mouse = CGPoint(x, y)
        _post(app.CGEventCreateMouseEvent(None, 5, _mouse, 0))

    def mouse_button(down):
        _post(app.CGEventCreateMouseEvent(None, 1 if down else 2, _mouse, 0))

    CHARS = {"\\": (42, False), "#": (20, True), "]": (30, False), "[": (33, False),
             "`": (50, False), ";": (41, False), "'": (39, False), "=": (24, False), "-": (27, False),
             "(": (25, True), ")": (29, True), "!": (18, True), "?": (44, True), "&": (26, True),
             ":": (41, True), ".": (47, False), ",": (43, False)}

    def tap_char(char):
        code, shift = CHARS.get(char) or (KEYS.get(char), False)
        if code is None:
            return
        for down in (True, False):
            event = app.CGEventCreateKeyboardEvent(None, code, down)
            app.CGEventSetFlags(event, 0x20000 if shift else 0)  # 0: no "fn" left from an arrow key
            _post(event)
            time.sleep(0.05)

    class CGRect(ctypes.Structure):
        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double),
                    ("w", ctypes.c_double), ("h", ctypes.c_double)]

    def _declare(name, result, *arguments):
        function = getattr(app, name)
        function.restype, function.argtypes = result, list(arguments)

    _ptr = ctypes.c_void_p
    _declare("CGEventSetFlags", None, _ptr, ctypes.c_uint64)
    _declare("CGWindowListCopyWindowInfo", _ptr, ctypes.c_uint32, ctypes.c_uint32)
    _declare("CFArrayGetCount", ctypes.c_long, _ptr)
    _declare("CFArrayGetValueAtIndex", _ptr, _ptr, ctypes.c_long)
    _declare("CFDictionaryGetValue", _ptr, _ptr, _ptr)
    _declare("CFStringGetCString", ctypes.c_bool, _ptr, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32)
    _declare("CGRectMakeWithDictionaryRepresentation", ctypes.c_bool, _ptr, ctypes.POINTER(CGRect))
    _declare("CGMainDisplayID", ctypes.c_uint32)
    _declare("CGDisplayBounds", CGRect, ctypes.c_uint32)
    _declare("CGImageGetWidth", ctypes.c_size_t, _ptr)
    _declare("CGImageGetHeight", ctypes.c_size_t, _ptr)
    _declare("CGImageGetBytesPerRow", ctypes.c_size_t, _ptr)
    _declare("CGImageGetDataProvider", _ptr, _ptr)
    _declare("CGDataProviderCopyData", _ptr, _ptr)
    _declare("CFDataGetLength", ctypes.c_long, _ptr)
    _declare("CFDataGetBytePtr", _ptr, _ptr)

    _declare("CFNumberGetValue", ctypes.c_bool, _ptr, ctypes.c_long, _ptr)

    def _is_roblox(name):
        return name in ("Roblox", "RobloxPlayer")

    def _windows():
        """Visible windows from front to back: (app name, layer, position)."""
        keys = [_ptr.in_dll(app, "kCGWindow" + key) for key in ("OwnerName", "Layer", "Bounds")]
        windows = app.CGWindowListCopyWindowInfo(1 | 16, 0)
        found = []
        if not windows:
            return found
        try:
            for index in range(app.CFArrayGetCount(windows)):
                info = app.CFArrayGetValueAtIndex(windows, index)
                title, number, box = (app.CFDictionaryGetValue(info, key) for key in keys)
                if not title or not number or not box:
                    continue
                name, layer, rect = ctypes.create_string_buffer(256), ctypes.c_int32(), CGRect()
                app.CFStringGetCString(title, name, 256, 0x08000100)
                app.CFNumberGetValue(number, 3, ctypes.byref(layer))
                app.CGRectMakeWithDictionaryRepresentation(box, ctypes.byref(rect))
                found.append((name.value.decode("utf-8", "replace"), layer.value, rect))
        finally:
            app.CFRelease(windows)
        return found

    def roblox_area():
        """Screen position of the game picture: x, y, width, height."""
        sizes = [rect for name, _, rect in _windows() if _is_roblox(name) and rect.w > 200]
        if not sizes:
            return None
        best = max(sizes, key=lambda rect: rect.w * rect.h)
        full = app.CGDisplayBounds(app.CGMainDisplayID())
        bar = 0 if best.h >= full.h - 45 and best.w >= full.w else 28  # window title bar
        return int(best.x), int(best.y + bar), int(best.w), int(best.h - bar)

    def grab(x, y, w, h):
        """Copy part of the screen. Returns pixels (4 bytes each, blue first), width, height, row size."""
        _declare("CGWindowListCreateImage", _ptr, CGRect, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32)
        image = app.CGWindowListCreateImage(CGRect(x, y, w, h), 1, 0, 0)
        if not image:
            raise OSError("macOS wouldn't let the app see the screen")
        try:
            copy = app.CGDataProviderCopyData(app.CGImageGetDataProvider(image))
            try:
                data = ctypes.string_at(app.CFDataGetBytePtr(copy), app.CFDataGetLength(copy))
            finally:
                app.CFRelease(copy)
            return (data, app.CGImageGetWidth(image), app.CGImageGetHeight(image),
                    app.CGImageGetBytesPerRow(image))
        finally:
            app.CFRelease(image)

    def can_see_screen():
        """Ask macOS for Screen Recording, which reading the reel bar needs."""
        _declare("CGPreflightScreenCaptureAccess", ctypes.c_bool)
        _declare("CGRequestScreenCaptureAccess", ctypes.c_bool)
        return app.CGPreflightScreenCaptureAccess() or app.CGRequestScreenCaptureAccess()

    def hotkey_down(name):
        return any(app.CGEventSourceKeyState(source, HOTKEYS[name]) for source in (0, 1))

    def roblox_in_front():
        """The top ordinary window belongs to Roblox, or macOS says Roblox is the active app."""
        for name, layer, rect in _windows():
            if layer == 0 and rect.w > 200 and rect.h > 200:
                if _is_roblox(name):
                    return True
                break
        try:
            front = subprocess.run(["lsappinfo", "front"], capture_output=True,
                                   text=True, timeout=3).stdout.strip()
            info = subprocess.run(["lsappinfo", "info", "-only", "bundleid", front],
                                  capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.SubprocessError):
            return False
        return "com.roblox.robloxplayer" in info.lower()

    LOG_DIR = os.path.expanduser("~/Library/Logs/Roblox")
    AGENT = os.path.expanduser("~/Library/LaunchAgents/com.robloxmacrohub.app.plist")
    HIDDEN = {}

    def roblox_running():
        return subprocess.run(["pgrep", "-x", "RobloxPlayer"], capture_output=True).returncode == 0

    def set_autostart(on):
        if on:
            bundle = LAUNCHER.split("/Contents/")[0]
            os.makedirs(os.path.dirname(AGENT), exist_ok=True)
            with open(AGENT, "wb") as file:
                plistlib.dump({"Label": "com.robloxmacrohub.app", "RunAtLoad": True,
                               "ProgramArguments": ["/usr/bin/open", "-g", bundle,
                                                    "--args", "--background"]}, file)
        elif os.path.exists(AGENT):
            os.remove(AGENT)

    _caffeinate = None

    def seconds_idle():
        """Seconds since the last key press or mouse move on this computer."""
        function = app.CGEventSourceSecondsSinceLastEventType
        function.restype, function.argtypes = ctypes.c_double, [ctypes.c_int32, ctypes.c_uint32]
        return function(0, 0xFFFFFFFF)

    def keep_awake(on):
        global _caffeinate
        if on:
            _caffeinate = subprocess.Popen(["caffeinate", "-di", "-w", str(os.getpid())])
        elif _caffeinate:
            _caffeinate.terminate()
            _caffeinate = None

    def has_permission():
        """Ask macOS, which shows its own permission prompt if needed."""
        prompt = ctypes.c_void_p.in_dll(app, "kAXTrustedCheckOptionPrompt")
        true = ctypes.c_void_p.in_dll(app, "kCFBooleanTrue")
        options = app.CFDictionaryCreate(None, ctypes.byref(prompt), ctypes.byref(true), 1, None, None)
        trusted = app.AXIsProcessTrustedWithOptions(options)
        app.CFRelease(options)
        return trusted

else:
    sys.exit("This app only runs on Windows and Mac.")


# ------------------------------------------------------------------ Steps
def parse_steps(text):
    """Turn the text into a list of steps, or raise ValueError naming the bad line."""
    steps = []
    for number, raw in enumerate(text.splitlines(), 1):
        parts = raw.split("#")[0].lower().split()
        if not parts:
            continue
        try:
            if parts[0] == "press" and len(parts) == 2 and parts[1] in KEYS:
                steps.append(("press", parts[1]))
            elif parts[0] == "hold" and len(parts) == 3 and parts[1] in KEYS:
                steps.append(("hold", parts[1], seconds(parts[2])))
            elif parts[0] == "wait" and len(parts) == 2:
                steps.append(("wait", seconds(parts[1])))
            elif parts[0] == "click" and len(parts) == 3:
                steps.append(("click", int(parts[1]), int(parts[2])))
            else:
                raise ValueError
        except ValueError:
            raise ValueError(f"Line {number} isn't a valid step:\n{raw.strip()}") from None
    if not steps:
        raise ValueError("Add at least one step first.")
    return steps


def seconds(text):
    value = float(text)
    if not 0 <= value <= 86400:
        raise ValueError
    return value


def fetch_json(url):
    """curl ships with both Windows and macOS and uses the system's certificates."""
    result = subprocess.run(["curl", "-s", "-m", "10", url], capture_output=True, **HIDDEN)
    return json.loads(result.stdout)


class Updater(threading.Thread):
    """Downloads new versions of this file from GitHub. The app decides when to restart."""
    EVERY = 3 * 3600

    def __init__(self):
        super().__init__(daemon=True)
        self.ready = False
        self.closing = False
        self.message = ""
        self.wake = threading.Event()

    def run(self):
        while not self.closing:
            try:
                self.check()
            except Exception:
                self.message = "couldn't check for updates"
            self.wake.wait(self.EVERY)
            self.wake.clear()

    @staticmethod
    def download(name):
        return subprocess.run(["curl", "-fsSL", "-m", "60", UPDATE_URL + name],
                              capture_output=True, check=True, **HIDDEN).stdout

    def check(self):
        if self.ready or not UPDATE_DIR:
            return
        self.message = "checking for updates"
        # A link to the exact newest upload skips GitHub's five-minute cache.
        global UPDATE_URL
        try:
            newest = fetch_json(UPDATE_API)["sha"]
            if re.fullmatch(r"[0-9a-f]{40}", newest):
                UPDATE_URL = re.sub(r"/[^/]+/$", f"/{newest}/", UPDATE_URL)
        except (ValueError, KeyError, TypeError, OSError):
            pass
        latest = json.loads(self.download("version.json"))
        if int(latest["version"]) <= VERSION or latest["sha256"] in self.rejected():
            self.message = "up to date"
            return
        code = self.download("hub_app.py")
        if hashlib.sha256(code).hexdigest() != latest["sha256"]:
            self.message = "update incomplete, trying again later"
            return
        compile(code, "hub_app.py", "exec")
        os.makedirs(UPDATE_DIR, exist_ok=True)
        target = os.path.join(UPDATE_DIR, "hub_app.py")
        with open(target + ".new", "wb") as file:
            file.write(code)
        os.replace(target + ".new", target)
        self.message = "update ready"
        self.ready = True

    @staticmethod
    def rejected():
        """Updates that failed to run on this computer."""
        try:
            with open(os.path.join(UPDATE_DIR, "failed.txt"), encoding="utf-8") as file:
                return file.read().split()
        except OSError:
            return []


class GameWatcher(threading.Thread):
    """Reads Roblox's log file to learn which game is open. Read only."""
    JOIN = re.compile(rb"! Joining game '[0-9a-f-]+' place (\d+)")
    UNIVERSE = re.compile(rb"game_join_loadtime.*universeid:(\d+)")
    LEAVE = re.compile(rb"Time to disconnect replication data|leaveUGCGameInternal")

    def __init__(self):
        super().__init__(daemon=True)
        self.game = None    # (id, name) once known
        self.left = False   # True after leaving a game or being disconnected
        self.names = {}
        self.closing = False
        self.reset(None)

    def reset(self, path):
        self.path, self.offset, self.rest = path, 0, b""
        self.place = self.universe = None

    def run(self):
        while not self.closing:
            try:
                self.poll()
            except Exception:
                pass  # log rotated, no internet, etc: try again next time
            time.sleep(1.5)

    def poll(self):
        if not roblox_running():
            self.reset(None)
            self.game, self.left = None, False
            return
        logs = [os.path.join(LOG_DIR, name) for name in os.listdir(LOG_DIR)
                if "player" in name.lower() and name.endswith(".log")]
        if not logs:
            return
        newest = max(logs, key=os.path.getmtime)
        if newest != self.path:
            self.reset(newest)
        with open(newest, "rb") as file:
            file.seek(self.offset)
            data = file.read()
        self.offset += len(data)
        *lines, self.rest = (self.rest + data).split(b"\n")
        for line in lines:
            if match := self.JOIN.search(line):
                self.place, self.universe, self.left = match[1].decode(), None, False
            elif match := self.UNIVERSE.search(line):
                self.universe = match[1].decode()
            elif self.LEAVE.search(line):
                self.place, self.universe, self.left = None, None, True
        if not self.place:
            self.game = None
            return
        if not self.universe:
            self.universe = str(fetch_json(
                f"https://apis.roblox.com/universes/v1/places/{self.place}/universe")["universeId"])
        if self.universe not in self.names:
            try:
                self.names[self.universe] = fetch_json(
                    f"https://games.roblox.com/v1/games?universeIds={self.universe}")["data"][0]["name"].strip()
            except (ValueError, KeyError, IndexError, OSError):
                self.names[self.universe] = f"Roblox game {self.place}"
        self.game = (self.universe, self.names[self.universe])


# ------------------------------------------------------------------ Fisch
# Control and Resilience from public Fisch guides (December 2026). If a rod shows
# different numbers in the game, type the game's numbers into the app.
RODS = {}
for _line in """
Abaia's Spite|0.35|80
Abyssal Specter Rod|0.3|70
Acidgrinder|-0.02|30
Adventurer's Rod|0|15
Anchor n' Chain|0.5|100
Ancient Idol Rod|0.3|60
Antler Rod|0.02|-4
Apollo's Sunshot|0.1|40
Arctic Rod|0.06|15
Artisan Rod|0.15|40
Astraeus Serenade|0.3|20
Astral Rod|0.05|5
Astralhook Rod|0.2|20
Auric Rod|0.05|20
Aurora Rod|0.06|16
Avalanche Rod|0.15|10
Axe of Rhoads|0.25|65
Azur Rod|-0.01|55
Azure Of Lagoon|-0.01|55
Bat Whisperer Rod|0.15|30
Beach Ball Rod|0.05|15
Bellona's Waraxe|0.2|40
Birthday Candle Rod|0|35
Black Fairy Rod|0.08|28
Blade Of Glorp|0.05|45
Blazebringer Rod|0.15|15
Bloomspire|0|10
Bloomspire: Blooming Splendor|0.2|20
Bloomspire: Twisted Toxins|-0.04|-200
Boglin Branch|0.05|20
Bone Blade|-0.2|100
Boreal Rod|0.05|25
Breeze Caster|0.35|30
Brick Built Rod|0.1|10
Brick Rod|0.35|35
Brine-Infused Rod|0|350
Brother's Rod|0.1|5
Buddy Bond Rod|0|0
Bunnybloom Caster|-0.1|30
Candy Cane Rod|0.01|-2
Carbon Rod|0.05|10
Carrot Rod|0.15|25
Castbound|0.14|32
Celestial Rod|0.21|25
Cerebra|0.2|50
Cerulean Fang Rod|0.25|35
Challenger's Rod|0.2|35
Champions Rod|0.25|20
Chasm-Stalker|0.3|80
Cheeto Rod|-0.1|5
Christmas Tree Rod|0.1|10
Chrysalis|0.1|100
Cinder Block Rod|0.7|1000
Cinderstring|0.05|80
Clickbait Caster|0.25|30
Clover Rod|-0.14|3
Coral Rod|0.02|40
Cornucopia Rod|0.05|75
Creamsicle Rod|0.05|10
Crew Rod|-0.1|55
Crimsonwrath|-0.1|-10
Crowbar|0.15|35
Cryolash|-0.05|75
Crystalized Rod|0.15|15
Cupid's Bow|-0.02|-5
Cupid's Embrace|0.1|14
Cusk Purger|-0.05|25
D.R.E.D.|0.22|35
Darkheart|-0.1|-10
Dave Rod|0.7|-99999
Daybreaker Rod|-0.05|25
Dead Man's Rod|0.1|20
Decayed Rod|-0.05|-5
Depthseeker Rod|0.17|25
Destiny Rod|0.2|10
Doomsekkar Rod|0.1|-666
Dreambreaker|0.23|66
Dusekkar Rod|0.05|80
Duskwire|-0.2|175
Dutchman's Rod|0.1|10
Eardrum|0.3|15
Egg Rod|0.15|15
Eidolon Rod|0.25|0
Elder Mossripper|0.2|50
Eldritch Rod|0.05|15
Electric Guitar|0.14|44
Ethereal Prism Rod|0.25|40
Event Horizon Rod|0.05|5
Evil Pitchfork|-0.1|-10
Experimental Rod|0.123|12.35
Fabulous Rod|0|50
Fallen Rod|0.12|30
Fallen Snowblade|0.39|15
Fang of the Eclipse|0.15|20
Fangsplitter|0.22|22
Fast Rod|0.05|-5
Firefly Rod|-0.01|25
Firework Rod|0.15|15
Fischer's Rod|0.05|5
Fischmas Rod|0.05|15
Fish Photographer|0.3|40
Fixer's Rod|0.3|10
Flimsy Rod|0|0
Floatie Rod|0.05|20
Fortune Rod|0.05|10
Free Spirit Rod|0.15|10
Friendly Rod|0.05|40
Frog Rod|0.15|15
Frost Warden Rod|0.05|15
Frostbane Rod|0.05|35
Frostfire Rod|0.08|12
Fruitline|0|0
Fungal Rod|0|20
Gardenkeeper Rod|0.25|45
Gingerbread Rod|0.1|10
Great Dreamer Rod|0.17|17
Great Rod of Oscar|0.1|20
Hades' Soul-Scythe|0.1|10
Halibut Harpoon|0.1|56
Hammyshork|0.15|15
Haunted Rod|0.05|0
Heaven's Rod|0.2|30
Ice Warpers Rod|0.15|20
Igneous Rupturer|0.3|85
Jack-o-Blazer|0.16|66
Jinglestar Rod|0.4|5
Katana Rod|0.15|10
Kings Rod|0.15|35
Kraken Rod|0.2|15
Krampus's Rod|0.15|8
Lemonade Serenade|0.2|20
Leprechaun Line|0|14
Leviathan's Fang Rod|0.1|10
Liberty-Line|0.1|15
Lobster Rod|0.3|10
Long Rod|-0.1|20
Lucid Rod|-0.05|45
Lucky Rod|0.07|7
Lullaby|0.25|25
Luminescent Oath|0.1|12
Luminous Rod|0.1|25
Maelstrom|0.15|35
Magma Rod|0.15|0
Magnet Rod|0.05|0
Marrow Rod|0.1|11
Masterline Rod|0.2|50
Merchant Rod|0.05|18
Merlin's Staff|0.1|50
Meteoric Rod|0.05|25
Microphone Rod|0|30
Midas Rod|0.2|-30
MiguRod|0.101|-185
Mission Specialist's Rod|0.1|40
Moonlit Rod|0.05|30
Mythical Rod|0.05|15
Nates Blade|0|44
Necrotic Rod|0.05|66
New Years Rod|0.26|26
Nico's Yarncaster|0.1|35
nilCaster|0.101|10.1
No-Life Rod|0.28|10
Noctone|0.25|65
Nocturnal Rod|0.1|15
Noiseform|0|65
North Pole|0|25
North-Star Rod|0.04|12
Nutcracker Caster|0.1|15
Olympian Godbreaker|0.18|19.8
Omniscient Spinecaster|0.05|30
Onirifalx|0.17|-99999
Oppressor|0.1|35
Original No-Life Rod|0.2|10
Paintbrush|0.123|45
Paleontologist's Rod|0.1|10
Paper Fan Rod|-0.05|10
Part|0|0
Patriot Rod|0.04|7
Pen Rod|0.15|10
Peppermint Rod|0.12|12
Phoenix Rod|0.02|15
Pinion's Aria|0|4.2
Plaguereaver|0.4|0
Plastic Rod|0|10
Pool Noodle Rod|0.05|10
Popsicle Rod|0|0
Poseidon Rod|0.2|40
Poseidon's Lance|0|40
Precision Rod|0.05|25
Rainbow Cluster Rod|0|25
Random Rod|0.1|10
Rapid Rod|0|9
Record Breaker|0.22|27
Reinforced Rod|0.1|15
Relic Rod|-0.1|35
Remembrance|-0.1|20
Requiem|0.1|63
Resourceful Rod|-0.01|10
Riptide Rod|0.05|20
Rod of the Cosmos|0.1|10
Rod Of The Depths|0.15|10
Rod Of The Eternal King|0.175|15
Rod Of The Exalted One|0.15|20
Rod Of The Forgotten Fang|0.22|25
Rod of the Singularity|0.08|28
Rod Of The Zenith|-0.1|12
Rod Of Time|0.05|20
Rose Rend|0.15|15
Rose Rod|0.14|2
Ruinous Oath|0.08|25
Sand Castle Caster|0.05|20
Sanguine Spire|0.125|25
Santa's Miracle Rod|0.25|25
Scalding Hook|0.12|30
Scarlet Ravager|0.2|20
Scarlet Spincaster Rod|-0.2|150
Scavenger Rod|0.1|20
Scurvy Rod|0|15
Seasons Rod|0.03|20
Seraphic Rod|0.25|20
Shady Rod|0.08|40
Shamrock Rod|0.15|10
Silly Fun Happy Rod|-0.01|0
Smurf Rod|-0.3|-50
SOULREAPER|0.177|16.7
Soulseamed Felina|0|55
Sovereign Doombringer|0.15|10
Spirit Of The Forest|-0.02|10
Spiritbinder|0.03|5
Splitbranch Twig|-0.1|45
Spooky Rod|0.2|-10
Starshell Rod|0.1|25
Steady Rod|0.1|45
Steampunk Rod|0.1|30
Stellarwave Melody|0.1|30
Stone Hammer|0.5|0
Stone Rod|0.2|50
Summit Rod|0.25|15
Sunken Rod|0.15|15
Superstar Rod|0.1|15
Sweet Stinger|0.14|-10
Sword of Darkness|-0.17|-50
Sword of Light|0.17|50
Tempest Rod|0.15|40
Terrotrapper|0.05|47
Test Rod|0.15|15
Thalassar's Ruin|-0.2|-75
The Boom Ball|0.5|-500
The Lost Rod|0.08|20
Tidal Wave Rod|0.1|20
Tidemourner|0.4|0
Tiki Rod|0.05|15
Titanium Rod|0.3|75
Toxic Spire Rod|0.3|-20
Toxinburst Rod|-0.02|30
Training Rod|0.2|20
Tranquility Rod|0.15|30
Treasure Rod|0.12|5
Trident Rod|0.05|0
Tryhard Rod|-0.37|-500
Turkey-Leg Line|0.126|12.6
Upside-Down Rod|0|0
Verdant Oath|0.1|75
Verdant Rod|0.15|10
Verdant Shear Rod|0.1|20
View Smasher|0.25|25
Vinefang Rod|-0.11|-16
Vineweaver Rod|0.1|40
Volcanic Rod|0.1|15
Voyager Rod|0.08|20
Webweaver|0.03|10
Wicked Fang Rod|0|15
Wildflower Rod|0.17|17
Wind Elemental|0.055|55
Wingkeeper|0.11|33
Wingripper|0.22|22
Wisdom Rod|-0.02|40
Xorcist|0.08|25
Zeus Rod|0.13|20
Zeus's Thundermaul|0.08|35
""".strip().splitlines():
    _name, _control, _resilience = _line.split("|")
    RODS[_name] = (float(_control), float(_resilience))

# name: (Control, Resilience) change
ENCHANTS = {name: (0, 0) for name in (
    "Abyssal, Anomalous, Beached, Blessed, Blessed Song, Blood Reckoning, Breezed, Chaotic, Chronos, "
    "Clever, Crested, Cupid, Dune, Eerie, Eldritch, Empyrean, Ferocious, Festive, Flashline, Ghastly, "
    "Gingerbread, Greed, Hasty, Hunter, Immortal, Insight, Invincible, Lucky, Merry, Momentum, Mutated, "
    "Noir, Paradise, Peppermint, Pharaoh's Curse, Piercing, Putrid, Restricted, Sacrificial, Sanctified, "
    "Santa, Scavenger, Scrapper, Sea King, Sea Overlord, Sifting, Storming, Swift, Tropical, "
    "Unshakeable, Vile, Wormhole").split(", ")}
ENCHANTS.update({
    "Controlled": (0.15, 0), "Divine": (0, 20), "Doomed": (-0.15, 0), "Fractured": (-0.1, 0),
    "Frightful": (0, -20), "Grim": (0, -10), "Herculean": (0.2, 0), "Long": (0, 35),
    "Mystical": (0, 45), "Quality": (0, 10), "Quantum": (0, 25), "Rage": (0, -20),
    "Resilient": (0, 35), "Spooky": (0.1, 0), "Steady": (0.05, 0), "Twisted": (-0.1, 0),
    "Unbreakable": (0.1, 0), "Valentine's": (0, 10), "Weak": (0, -10), "Wobbly": (-0.05, 0)})
SOVEREIGN = {  # these take both enchantment slots
    "Steady Crown": (0.1, 25), "Glimmering Crown": (0, 0), "Stonewake Crown": (0, 35),
    "Immortal Might": (0, 0), "Magnitude Might": (0.25, 35), "Swift Might": (0, 0),
    "Menacing Spirit": (0, 0), "Starforged Spirit": (0, 15), "Propensity Spirit": (0, 0)}
# Guides disagree on which enchantments fit the second slot, so all of them can be picked.
SECOND = {**ENCHANTS, **{name: (0, 0) for name in (
    "Cryogenic", "Glittered", "Overclocked", "Sea Prince", "Tenacity", "Vicious", "Wise")},
    "Tryhard": (-0.1, 0), "Spooky": (0.05, 0), "Frightful": (0, -10), "Valentine's": (0, 5)}
NONE, OTHER = "None", "Other (not listed)"
FISCH = "Fisch"
FISCH_DEFAULTS = {"rod": "Flimsy Rod", "enchant": NONE, "second": NONE, "control": "0",
                  "resilience": "0", "cast": "0.5", "nav": "\\"}


# ----------------------------------------------------- Grand Piece Online
GPO = "Grand Piece Online"
GPO_RODS = {  # from public GPO guides (December 2026)
    "Common Fishing Rod": "Starter rod",
    "Rare Fishing Rod": "Better handling",
    "Epic Fishing Rod": "Better than Rare",
    "Merchants Banana Rod": "Faster bites",
    "Angler Rod": "Epic +7% handling",
    "Jack-O'Rod": "Epic +16% handling",
    "Lovestruck Rod": "Fastest bites",
    "ODM Rod": "Epic +15% handling",
    "Devil Fruit Rod": "Epic +25% handling"}
GPO_BAITS = {"Common Fishing Bait": "", "Rare Fishing Bait": "", "Legendary Fishing Bait": ""}
GPO_DEFAULTS = {"rod": "Common Fishing Rod", "bait": "Common Fishing Bait", "slot": "3",
                "buy": "yes", "amount": "50"}


class GpoMacro:
    """Cast, keep the fish in the gap of the blue meter, repeat. Buys bait when it runs out."""
    unit = "fish caught"
    BITE_LIMIT = 40
    # Places on the game picture, as fractions of its width and height.
    WATER, BAIT = (0.408, 0.3125), (0.5, 0.7397)
    YES, AMOUNT, CONTINUE = (0.403, 0.9068), (0.5, 0.9068), (0.5, 0.911)

    def __init__(self, settings):
        self.slot = settings["slot"].strip()
        if self.slot not in tuple("1234567890"):
            raise ValueError("Rod slot must be a number from 0 to 9.")
        self.buy = settings["buy"] == "yes" and settings["bait"] == "Common Fishing Bait"
        try:
            self.amount = int(settings["amount"])
        except ValueError:
            self.amount = 0
        if not 1 <= self.amount <= 300:
            raise ValueError("Bait to buy must be a number from 1 to 300.")
        self.failed_buys = self.misses = self.lost = 0
        self.ends = None    # where the meter's top and bottom were last seen
        self.length = None  # height of the meter compared with the game picture

    # ---- looking
    @staticmethod
    def share(area, left, top, right, bottom):
        """How much of a box is gold or orange, which the bait menu uses."""
        x, y, w, h = area
        data, width, height, row = grab(x + round(w * left), y + round(h * top),
                                        max(2, round(w * (right - left))), max(2, round(h * (bottom - top))))
        gold = 0
        for line in range(height):
            start = line * row
            pixels = data[start:start + width * 4]
            gold += sum(red > 130 and red - blue > 75 and green > blue + 35  # not the brown deck
                        for blue, green, red in zip(pixels[0::4], pixels[1::4], pixels[2::4]))
        return gold / (width * height)

    def rod_out(self, area):
        return self.share(area, 0.450, 0.760, 0.551, 0.792) > 0.025 or self.bait_picked(area)

    def has_bait(self, area):
        return self.share(area, 0.541, 0.730, 0.565, 0.750) > 0.1

    def bait_picked(self, area):
        return self.share(area, 0.437, 0.718, 0.563, 0.729) > 0.02

    @staticmethod
    def is_blue(blue, green, red):
        return blue > 200 and 130 < green < 195 and 60 < red < 150

    def look(self, area, near=None):
        """Read the meter: (gap middle, fish, progress, column). 0 is the top. None if not showing."""
        x, y, w, h = area
        left, right = (near - 0.035, near + 0.06) if near else (0.35, 0.85)
        top = 0.25
        data, width, height, row = grab(x + round(w * left), y + round(h * top),
                                        round(w * (right - left)), round(h * 0.6))
        scale = height / round(h * 0.6)
        blue = self.is_blue

        def ink(line, at):  # the meter's own black, which light and night don't change
            b, g, r = data[line * row + at:line * row + at + 3]
            low, high = min(b, g, r), max(b, g, r)
            return low >= 12 and high <= 42 and high - low <= 8

        def shade(line, at):  # the thin outline, which can be tinted by what's next to it
            return max(data[line * row + at:line * row + at + 3]) <= 64
        # The meter is the column with black outlines on both sides and blue inside. The sea can
        # be the same blue in daylight, but it has no outlines.
        across, down = max(1, round((1.5 if near else 3) * scale)), max(1, round(8 * scale))
        side = round(9.3 * scale)
        wobble = round(1.6 * scale)
        lines = range(0, height, down)
        columns = []
        for column in range(side + wobble, width - side - wobble, across):
            at = column * 4
            rows = [line for line in lines if (
                shade(line, at - (side - wobble) * 4) or shade(line, at - (side + wobble) * 4)) and (
                shade(line, at + (side - wobble) * 4) or shade(line, at + (side + wobble) * 4))]
            if len(rows) * down < height * 0.33:
                continue
            blues = sum(blue(*data[line * row + at:line * row + at + 3]) for line in rows)
            if blues * down > height * 0.15:
                columns.append((len(rows) + blues, column, rows))
        if not columns:
            return None
        most = max(columns)[0]
        good = [entry for entry in columns if entry[0] >= most * 0.93]
        _, column, outlined = good[len(good) // 2]
        # Keep to the outlined part, so the sea above it isn't read as part of the meter.
        near_rows = [line for line in outlined
                     if abs(line - outlined[len(outlined) // 2]) < 0.24 * h * scale]
        # The game's "HOLD CLICK" text can cover an end, so go on until the black cap.
        lowest, highest = near_rows[0], near_rows[-1]
        for _ in range(round(40 * scale)):
            if lowest <= 0 or ink(lowest, column * 4):
                break
            lowest -= 1
        for _ in range(round(40 * scale)):
            if highest >= height - 1 or ink(highest, column * 4):
                break
            highest += 1
        lowest, highest = max(0, lowest - down), min(height, highest + down)
        # Read down that column: blue, dark gap, white fish line.
        runs, at = [], column * 4
        skip = max(1, round(scale))
        for line in range(lowest, highest, skip):
            b, g, r = data[line * row + at:line * row + at + 3]
            kind = ("blue" if blue(b, g, r) else "white" if min(b, g, r) > 185 else
                    "dark" if ink(line, at) else "other")
            if runs and runs[-1][0] == kind:
                runs[-1][2] = line + skip
            else:
                runs.append([kind, line, line + skip])
        blues = [run for run in runs if run[0] == "blue" and run[2] - run[1] >= 3 * scale]
        if not blues:
            return None
        first, last = blues[0][1], blues[-1][2]

        def darkness(start, end):
            return sum(max(0, min(run[2], end) - max(run[1], start)) for run in runs if run[0] == "dark")
        # The biggest dark stretch between two blue parts, looking past the fish line.
        gap = max(((one[2], two[1]) for one, two in zip(blues, blues[1:])),
                  key=lambda pair: pair[1] - pair[0], default=None)
        known = (self.length or 0.363) * h * scale
        if gap and gap[1] - gap[0] > 0.06 * known and darkness(*gap) > 0.6 * (gap[1] - gap[0]):
            start, end = first, last
            self.length = (last - first) / scale / h
            self.ends = (first / scale / h, last / scale / h)
        else:  # the gap is at one end, so only one end of the meter is blue
            above, under = darkness(last - known, first), darkness(last, first + known)
            if self.ends:  # the end that hasn't moved is the real one
                above, under = -abs(last / scale / h - self.ends[1]), -abs(first / scale / h - self.ends[0])
            if above > under:
                start, end = last - known, last
                gap = (start, first)
            else:
                start, end = first, first + known
                gap = (last, end)
        size = max(1, end - start)
        lines = [run for run in runs if run[0] == "white" and 1.5 * scale <= run[2] - run[1] <= 9 * scale
                 and start - 4 * scale <= run[1] <= end + 4 * scale]
        fish = (lines[0][1] + lines[0][2]) / 2 if lines else None
        # The green progress bar stands to the right of the meter.
        progress, beside = None, column + round(0.0355 * w * scale)
        if beside < width:
            green = sum(g > 200 and g - b > 60 and g - r > 25
                        for b, g, r in (data[line * row + beside * 4:line * row + beside * 4 + 3]
                                        for line in range(0, height, skip))) * skip
            progress = green / (0.763 * size)
        return ((gap[0] + gap[1]) / 2 - start) / size, (
            None if fish is None else (fish - start) / size), progress, left + column / width * (right - left)

    # ---- doing
    @staticmethod
    def click(area, place):
        x, y, w, h = area
        click_at(x + round(w * place[0]), y + round(h * place[1]))

    @staticmethod
    def tap(key):
        key_event(key, True)
        time.sleep(0.06)
        key_event(key, False)

    def buy_bait(self, run, area):
        """Stand next to the bait: E, Yes, type the amount, Buy."""
        run.say("buying bait")
        self.tap("e")
        run._sleep(2)
        if not run._active():
            return
        self.click(area, self.YES)
        run._sleep(1.2)
        self.click(area, self.AMOUNT)
        run._sleep(0.4)
        for key in ["backspace"] * 4 + list(str(self.amount)):
            self.tap(key)
            time.sleep(0.15)
        run._sleep(0.4)
        if not run._active():
            return
        self.click(area, self.YES)  # Buy is in the same place as Yes
        run._sleep(1.5)
        self.click(area, self.CONTINUE)  # closes the empty message left behind
        run._sleep(1.5)

    def ready(self, run, area):
        """Rod out and bait picked. False if something still has to be done."""
        if not self.rod_out(area):
            run.say("taking out the rod")
            self.tap(self.slot)
            run._sleep(1.5)
            if not run._active():
                return False
            if not self.rod_out(area):
                # A leftover message can hide the bait menu.
                self.click(area, self.CONTINUE)
                run._sleep(1.5)
                self.misses += 1
                if self.misses > 5:
                    raise RuntimeError(f"couldn't find your rod in slot {self.slot}")
                return False
        if self.bait_picked(area):
            self.failed_buys = 0
            return True
        if self.has_bait(area):
            self.click(area, self.BAIT)
            run._sleep(0.7)
            return self.bait_picked(area)
        if not self.buy:
            raise RuntimeError("out of bait")
        if self.failed_buys >= 2:
            raise RuntimeError("out of bait, and buying more didn't work")
        self.failed_buys += 1
        self.buy_bait(run, area)
        return False

    def cycle(self, run):
        """One fish. True if it was caught."""
        area = roblox_area()
        if not area:
            run._sleep(0.5)
            return False
        seen = self.look(area)
        if seen:
            return self.play(run, area, seen)
        if not self.ready(run, area) or not run._active():
            return False
        run.say(f"waiting for a bite, {self.lost} got away")
        self.click(area, self.WATER)
        end = time.monotonic() + self.BITE_LIMIT
        while run._active() and time.monotonic() < end:
            seen = self.look(area)
            if seen:
                self.misses = 0
                return self.play(run, area, seen)
            run._sleep(0.08)
        self.click(area, self.CONTINUE)  # a leftover message may be blocking the cast
        run._sleep(1)
        return False

    def play(self, run, area, seen):
        run.say(f"fish on, {self.lost} got away so far")
        gap, fish, progress, column = seen
        fish = gap if fish is None else fish
        gap_speed = fish_speed = 0.0
        holding = False
        before = last_seen = started = time.monotonic()
        try:
            while run._active() and time.monotonic() - started < 120:
                seen = self.look(area, column)
                now = time.monotonic()
                if not seen:
                    if now - last_seen > 0.7:
                        break
                    time.sleep(0.01)
                    continue
                step, before, last_seen = max(now - before, 0.001), now, now
                new_gap, new_fish, new_progress, column = seen
                gap_speed += 0.5 * ((new_gap - gap) / step - gap_speed)
                gap = new_gap
                if new_fish is not None:
                    fish_speed += 0.3 * ((new_fish - fish) / step - fish_speed)
                    fish = new_fish
                if new_progress is not None:
                    progress = new_progress
                # Holding lifts the gap. Brake early, since it keeps gliding.
                want = gap - fish + gap_speed * 0.22 - fish_speed * 0.08 > 0
                if want != holding:
                    mouse_button(want)
                    holding = want
                time.sleep(0.004)
        finally:
            if holding:
                mouse_button(False)
        self.ends = None
        caught = (progress or 0) > 0.7
        self.lost += not caught
        run.say("got it" if caught else "it got away")
        run._sleep(3)
        return caught


# ----------------------------------------------------- Fruit Battlegrounds
FRUIT = "Fruit Battlegrounds"
FRUIT_DEFAULTS = {"moves": "1234", "switch": "yes"}
FUNKY = "Funky Friday"
ANY_SONG = "The one I pick in the game"
FUNKY_DEFAULTS = {"early": "46", "song": ANY_SONG, "level": "1st from the top", "auto": "yes", "recent": ""}
FUNKY_LEVELS = [f"{place} from the top" for place in ("1st", "2nd", "3rd", "4th", "5th", "6th")]
# A few to start with. The game has far more, and any name can be typed.
# Every line: the mod in the game, then its songs.
FUNKY_LIST = """\
Bikini Horrors: Abuela|Aloha-Aloha|Ayuda Por Favor|Barnacles|Bibibi Jibabi Ku|BubbleTwister|Carmaland|Carmaland (Old)|Catch and Fish|Chromosome|Corre Corre Que Te Pillo|Daddatel|El Trigal|F is for Fevil|Finister Finds|Flintstone|For You, Someday|Fortnite 4|Fruitful|Go to Eat|Guater Game|Guater Game (Lefa Mix)|I Am Back|Infinete|Kekkan Draiton|La Odisea De Cobalea|La Playa|Mega Mortal Madness|Miles De Likes|No Phone Zone|Online.bob|Paracetamol|Perdizone|Pool Parti|Pop-A-Corn|Powerscaling|RealBobb|RedKiller|Rempalago|Rent-Due|Rumbeling|Silicosis|So Retro|Sorry, Missclick!|SpongeFunkin'|Spotting|SteamUnlocked|Sunderwater|Those 2 Know|Those Who Know|Trick or Trouble|Tu Linda Madre|Unheard|Ups, Me Caigo!|Vash a Morir|Who|Wordle|Wordle (Lefa Mix)
Wii Funkin B-Sides: ACP|Ballin (B-Sides)|Boxing Match (B-Sides)|Cleverness|Hax|Hitstun|Light It Up (B-Sides)|Mingle|Punchout|Ruckus (B-Sides)|Sporting (B-Sides)|Sporting (Old) (B-Sides)|Synergy|Target Practice (B-Sides)
VS Matt B-Sides Legacy: Boxing Match (Legacy B-Sides)|Deathmatch (Legacy B-Sides)|Fisticuffs (Legacy B-Sides)|King Hit (Legacy B-Sides)|King Hit Fefe|Light It Up (Legacy B-Sides)|Revenging|Ruckus (Legacy B-Sides)|Sporting (Legacy B-Sides)|Sporting (Old) (Legacy B-Sides)|Target Practice (Legacy B-Sides)|TKO (Legacy B-Sides)|Wind Up
Nyaw Wrecked: Nyaw Wrecked
15Lukas: 15Lucas|Armageddon|Bodriotastico|Diesisiete|iPhone|Mama|N-4-P|P1Nk
Animation VS.: An Baker|Beesticks|Chickened|Chosen|Dud|Fallen|Guitar Wars|Ignition|Mastermind|Repeater|Rock Blocks|Stickin' To It|Stick Symphony|Unwelcomed|Vengeance
Anjer: Accelerant|Crossed|Endless|Expurgation|Gospel|Megalovania|Monochrome (Metal Cover by Anjer)
Antipathy: Accelerant|Battered|Blood Rage|Lockjaw|Madness|Overdrive|Trainwreck
Arcade Date: 1ST MIX: Drift|Drift (Instrumental)|Dynamism|Dynamism (Instrumental)|Revolution|Revolution (Instrumental)
B-Side: Bopeebo (B-Side Redux)|Fresh (B-Side Redux)|Dad Battle (B-Side Redux)|South (B-Side Redux)|Spookeez (B-Side Redux)|Pico (B-Side Redux)|Philly (B-Side Redux)|Blammed (B-Side Redux)|Satin-Panties (B-Side Redux)|High (B-Side Redux)|Mother (B-Side Redux)|Cocoa (B-Side Redux)|Eggnog (B-Side Redux)|Senpai (B-Side Redux)|Roses (B-Side Redux)|Thorns (B-Side Redux)|Ugh (B-Side Redux)|Guns (B-Side Redux)|Stress (B-Side Redux)|Shiver (B-Side Redux)
Baby Blue Brother: Nap Time|Kidz|Baby Blue|Temper Tantrum|Baby's Revenge|Un Aideu|Trackstar|Just Like You|Insignificance|Kitty
Baldi's Basics in Funkin' (2026 Demo): Basics|Expulsion|Firewall|Lesson (Bad Math)|Lesson (Good Math)
Basics in Funkin' (Demo): Basics|Lesson|Expulsion|Piracy
Below The Depths: Sink
BFDI 26: Average Experience Watching BFDI Creepypastas|Blue Golfball|Blue Golfball (BF Mix)|Bossy|Bossy (Lunchbox Mix)|Cyan's New Groove|Dotted Line|Evil Song|Funny Fellow|Hard Bargain|Hello Operator!|Help Me!|Hey Four! (Hey Two! GF Mix)|Hey Two!|Himshey's|Himshey's (ITRD Mix)|IDFB 2: Bozobrain|Invitational|Invitational (Dearest Mix)|Kill|New Friendly|Newfoundland|Oneshot|Oneshot (Pico Mix)|Syskill|Syskill (Pico Mix)|Time|Track26|Underway|Vocal Chords|Web-Crasher|Web-Crasher (GF Mix)|Well Rounded|Who's There?|Wholesome ! Song Funny Fellow (Spooky Mix)|Wrong Finger|Yoylecone|Yoylefake
Bloxxin'XFunkin': Not a Noob|Concerning Control|Ro-Bond|Funky Shedsky
Bob Zeaked: Decayal|Entirely|Go|Idon|Vibrant
Burning Brawl: Burnt Out|Rebel's Flare|Reignited|Scorched|Warm Presence
Byte Funkin': Boxbanned|Outlets|Rally Tally|Rocky Road|Roundhouse Knockout|Skater Skirmish|Topspin Tussle
Carol: Boogie|Body|Carol Roll
Carol Expanded: BFF|Cinnamon|Encourage|Harmony|Jammin|Pico is Jammin|Rhythmic|Showdown|Sky High
Chaos Nightmare: Phantasm
Cirno's Funky Rappin': Chirumiru|Perfect Math
CN Takeover: Brothers In Arms|My Brother|Quiet|Quiet (Beta)
Computerized Conflict (VS TCO): Adobe|Adobe (Old)|Alan|Conflict|Diva (TCO Cover)|End Process|Victim
Cosmo Calamity: Bad-Gateway|Not-Found|Service-Unavailable
Creative Burnout (VS Sulayre): Dear Friend|Hobbies|Looperman (Remastered)|Rage Music|Your Creator
Cyber Sensation: Open System|Mask|Last Hope|Virus
D'lowing: Blackout|D'lowing|Lemon Lime|Monsters (Erasure Remix)|Yarlow
Deimos: Slaughter Speedway
Dimensional Funkin': Aquarium Park|Bless|Blossom|Blue Blur|Blue Finale|Chaos Control|Dashin Genesis|Diamond|Endless|Endless (Synthio Remix)|Game Breaker|Green Hill|Haste Test|Hedgehog Rumble|Ice|Infoverzero|Lighteddream|Reach|Ring'd Up|Speeddemon|Spin Ball|Starfall|Tropical Resort|True Blue|Ultimated|Unilluminated|Wind|World
Doki Doki Takeover!: High School Conflict|Bara no Yume|Your Demise|Rain Clouds|My Confession|My Sweets|Baka|Deep Breaths|Obsession|Reconciliation|Crossed (Yuri Mix)|Beathoven (Natsuki Mix)|It's Complicated (Sayori Mix)|Glitcher (Monika Mix)|Poems n' Thorns|Dual Demise|Epiphany
Doki Doki Takeover! - BAD ENDING: HOME|Markov|Stagnant
Dusttale: Anthropophobia|D.I.E|Drowning|Hallucinations|Last Hope|Psychotic Breakdown|Red Megalovania|The Murder
Entity: Godrays|Parasite|Promenade|Shotgun-Shell
Exparagon: Paragon|Petal|Planetary|Trapped
Fangirl Frenzy: Fandemonium|Fandemonium (Beta)|Frenzy|Nightfall
Fire In The Hole: Breezy Plains|Burning Landscapes|Burning Landscapes Legacy|Confirmation|Dash|Detection|Ditekter|Entwined Fate|Firing Holes|Flaming Pits|Flaming Pits Legacy|Full Stop Punctuation|Gravy Shadows|Greetings|Moist Hills|Revenge|Rocky Grounds|The Best Song Ever
Fizzy: Checkpoint|Runaway|Short Deadline
FL: Eferu|FL Slayer|Fruity Reeverb 2
FNF Lullaby: Safety Lullaby|Left Unchecked|Monochrome|Missingno|Mount Silver Over Lost Silver
FNF Rev-Mixed: Ballin' (Rev-Mixed)|Boxing Paradise|Disadvantage|Fight It Up|Final Destination (God Mode) (Rev-Mixed)|Final Destination (Rev-Mixed)|Fisticuffs (Rev-Mixed)|King Hit (Rev-Mixed)|Knockout (Rev-Mixed)|Light It Up (Rev-Mixed)|Matt Bounce (Rev-Mixed)|Night Of Nights (Rev-Mixed)|Power Link (Rev-Mixed)|Purgatory (Rev-Mixed)|Rejected (Rev-Mixed)|Revenge (Rev-Mixed)|Ruckus (Rev-Mixed)|Sporting (Rev-Mixed)|Tread Lightly
FNF: 8R MIX: Bopeebo (Eighter Mix)|Cocoa (Eighter Mix)|Darnell (Eighter Mix)|Guns (Eighter Mix)|Lit-Up (Eighter Mix)|Philly-Nice (Eighter Mix)|Pico (Eighter Mix)|Tutorial (Eighter Mix)|Ugh (Eighter Mix)
Friday Night At The Club!: Billionaire-Brawl|Bloodsucker|Cheer|Clowntown|Ego|Egoistic|Forgor|Frenzy|Goodfellas|Hallucinate|Mad|Mainframe|Meeyano|Neoteric|Odyssey|Orbit|Ouch|Phantom|Rebound|Ricochet|Rocker|Sad|Scarlet|Vampiric|Vast|Vibe
Friday Night Fever: Bad Nun|Bazinga|C354r|Chicken Sandwich|Crossed|Down|Farmed|Funky|Girl|Hallow|Hardships|Honey|Last Meow|Makomelon|Metamorphosis|Mild|Milk Tea|Party Crasher|Player|Portrait|Retribution|Run|Soul|Space Demons|Spice|Star Baby|Throw|Void
Friday Night Foundation: Captivated|Decaying|Me|My World|Terminated|Vivicetion
Friday Night Madness: Magnified: Agency|Champion|Consternation
Friday Night Mashup: Ardyssey|Autumn|Breakdown|Contemplating Space|Corruption|Corruption (B-Side)|Dread|Fear|Leaf Decay
Friday Night Trepidation: Dreams|Sweet Dreams Are Made Of Screams|Sleeping Tragedies|Endless Sleep|Endless Nightmare|Tall Figure|Slender|Sight|Champion Battle|Uncertain Demise|Lost Soul|Dream This Guy|Epic Rap Battle|Trespasser|No Head Red|Lullaby|Beyond Death
Funk! Miss Nagatoro: Toyboy
Funkdela Catalogue: Grace|Think|Scary Night|Distraught|Gift|Th0nk
Funkin' At Freddy's: Celebrate|Follow Me|Midnight|You Can't|Nightmare|Just a Theory|Umbra|Fourth Wall|Fazbear
Funkin' Is Magic: Babs Sneed|BLOCKHEAD|Cupcakes|Discord|Fun|Guerrilla Girl|Looking Glass|Push|Smile|Smile HD
Funkin' Physics - VS Trollge: Trolling|Mistake|The-Incident|Absurde
Funkin' Triathlon: Ackshally|Add It Up|Superior Intellect|Who-Asked
Funky Friday Celebratory Mod: Chamoy|Chartering|Chartering (Anzo Remix)|Cheese Rush|Dancing|Interjection|Maintain|Maintain (Old)|One on One|Program|Sussus Situation|Sussy Wussy|Vote Out
Funky Friday OST: Beatbox Cactus|Chaoz Fantasy Remix|Cheese Rush (Anzo Remix)|Locked In|Project 03: The Hunt|Quarrel|The Big Cheese|The Hunt (Remixed)|Tutorial
Hank High Effort (Demo): Assassination|Mercenary|Murderface
Hazy River: Headache|Nerves|Release|Fading|Good Enough|Lover|Tug of War|Take a Swig of This!|Animal|Dilemma|DROWNING|Tone It Down
Hex: Dunk|R.A.M|Hello-World|Glitcher|Cooling|Detected|Encore|Glitcher (Remix)|Java|LCD
High Effort Ritz: Cheeses|Ritz|Rolling
HoloFunk: Tutorial (Mio)|Tutorial (Nene)|Live Again|RIP|Callie Battle|Sharkventure|Mythbuster|HAACHAMA|Botan|LaLion|Poi|Lioness' Pride|Lioness' Pride (Camellia)|Friday Night|Cinderella|Gangimari|Hands|Hinotori|Fry Fry Party|Red and Black|Lively Boppin'|HAACHAMA EX|Weather Hackers|Killer Scream
Hotline 024: Broadcasting|Mirror Magic|Fandomania|Killer Queen|HyperFunk|Sugarcrush|SmokeBomb|Overdrive|Expurgated|Soda Disco Funk|Armageddon|Thunderstorm|CG Megamix|Promenade|Deathmatch|Night Land|Uncanny Valley|Close Chuckle|Extraterrestrial|Deep Poems|Satellite Picnic|Fun is Infinite|Astral Projection
Impostor FAKEOUT!: Frightawning|Slayride
Incident 1: Bloggy (Hank Mix)|Conquest|Conquest (Boy Mix)|Conquest (Pico Mix)|Crash Course|Hubris|I'm Huggy! (Hank Mix)|Mulched|Playtime (Hank Mix)
Indie Cross: Snake Eyes|Technicolor Tussle|Knockout|Whoopee|Sansational|Final Stretch|Burning in Hell|Imminent Demise|Terrible Sin|Last Reel|Nightmare Run|Hellish Funkin|Bonedoggle|Bad To The Bone|Ritual|Freaky Machine|Devils Gambit|Bad Time|Despair|Saness|Gose|Gose Classic
Keoni's Corner: Fire Through the Flames (NES Remix)|Left Unchecked (Keoni Cover)|Senpai Polkka|Riggy Mortis
Kreadian Funk: Bloodbath|Blue Sphere|Cybered Feelings|Dragonsnaps|Error 404|Error 404 (Minus Remix)|Eyeball|Goners|Gouged|HDMI|Kreadian Knockoff|MUTILATION|Mystery|Oli Clot|Orb|Output|Overcharged|Power On|Power On (Minus Remix)|Rave 404|Retina|Robot's Command|Scan|Scan (Minus Remix)|Shepherd|Shepherd (Legacy)|Solder|Spherical|Tentacles
Lasagna Melody: The VHS: Dancy Writer|Sleepy Kitty|Wacky Doggy
Lofi Funkin': Better Times|Dial It Back|Dial It Back Remix|Forever Changing|Heartbroken|Imaginations|Lofi Funkin'|Purity|Reflections|Reflections (Remix)|Reflections 2|Serenity|Slow Jam|Sober|Stargazing|Sunset|Twilight Serenade|Twilight Serenade Remix
Loggo's Halloween: Boo|Boo 2: The Other One|Christmas|Christmas (HARD)|Halloween
Lullaby (Legacy): Amusia|Bygone Purpose|Death Toll|Dissension|Frostbite|Lost Cause|Purin|Safety Lullaby
MADNESS Incident: 0201A: Assassination|Expurgation (2024 Remix)
Mario's Madness: It's a me|Golden Land|I HATE YOU|Alone|Apparition|Powerdown
Matt VS. The World: Bunboxxin 2|Cassandra|Cheek|Cuts|Foodfight|High End|Imitation|Limiter|Miipostor|Nunny Bunny|Oran|Reflex|Scareez|Stereophonic|Tarnished|Tetanus
Matt's Redemption: 2FACE (Humble)|2FACE (Spite)|Abstrakt|Astro|Ballin' (Redemption Mix)|Blame|Bruiiser|Champiion|Cosmic|Final Fist (Redemption Mix)|Juice|Low Blow|Lunar|Mastery (Redemption Mix)|Nebula|Redemptiion|Riice|Sketch|Unfortunate (Redemption Mix)|Wii Space (Redemption Mix)
Matt26: Backmatt|Power Duo|Riled-Up|Ruck
Meatcanyon's Mutation: Disgusting|Massacre|Wooden Boy
Medical Euphoria: Arrhythmia|Bradycardia|Code Blue|Code Blue (CT)|ICU|Medical Malpractice|Medical Malpractice (CT)|Tachycardia|VHF|VHF (CT)
Mid-Fight Masses: Parish|Worship|Zavodila|Gospel|Casanova
Miku Mod: Loid|Endurance|Voca
Mind Games: Psychic|Wilter|Uproar
Mistful Crimson Morning: Cannibalism|Dead Hope|Dehydrated|Doomsday|Dumped|Humiliation|Mist|Plagerize|Sanguilacrimae|Satisfaction|Served|Tortured
Mistful Crimson Morning (Reboot): Dehydrated|Delivery|Dripward|Humiliation|Paradise|Propaganda|Surrogate
Monotono: Accelerant (Monotono Cover)|Chaos (Monotono Cover)|Defeat (Monotono Cover)|Foolhardy (Monotono Cover)|Glitched Gen (Monotono Cover)|Left Unchecked (Monotono Cover)|Monochrome (Monotono Cover)|No Villains (Monotono Cover)|Reactor (Monotono Cover)|Roses (Monotono Cover)|Skater Skirmish (Monotono Cover)|TALLADEGA (Monotono Cover)
Monstercat: Crab Rave|Drifters|Epic|Glide|Hold On|Moshi|New Horizons|Play|Shiawase
Neon: Highrise|Ordinance|Transgression
Neonight Mashups: Chaos but Everyone Sings it|Ejected but Everyone Sings it|Termination but Everyone Sings it (Neonight)|Unknown Suffering but Everyone Sings it
NuSky: Blue|Buffer|Chainlock|Dandelion|Friend Whenever|NuSky|Sky Forever|Star
Omnipresent: Omnipresent|Quadruple Quarrel|Souls
Online VS Challenges: Accelerant|Challeng-Edd|Challeng-Edd (End Mix)|Unloaded
Orenji Music: High|Roses|R.A.M|Zavodila|Casanova|Release|Genocide|Parasite|SPACE BOY (Electro House Remix)
Pac'n Funkin': Cornered|Dig|FB|Ghostly|Mania|Midway|Mood Shift|Pakku
Peculiar Colours: Antagonized|Consequential|Dyspeptic|Ill Lit|Non Compos Mentis|Trample
Perdition: 8F|Curse|Homicide|Malfunction|Prologue|Strangled|Strangled (Mario Mix)|Tarnished
Pibby Corrupted: Corrupted Hero|Brotherly Bond|Gummy Substance|Elastic Destruction|Glitched Duo|Together Forever|Glitched Gem|My Friends|Over Worked|No Hero|No Hero Remastered|Blu|Gunshot|I'll Be Fine|Save The Day|The Chance|You Can't Save Them
Pico Vs Matt: 3hot
Pico Vs Tankman: Familiar Encounters|Pico Files his Taxes
Plants VS Rappers: Bloom n Brains|Bad Bush
Playable Final Escape: Final Escape
Pumpkin Pie: Agony|Bloodlust|Deformation|Highway|North|Pay|Splatter|Sweet Tooth
Pure Furies: Pure Furies|The Sea
QT: Carefree|Carefree (Classic)|Careless|Careless (Classic)|Censory Overload|Censory Overload (Classic)|Cessation|Cessation (Classic)|Termination|Termination (Classic)
QT Rewired: Blissful|Blissful (Pico)|Obliterated
Retaken Sanity: Inharmony|Wake Up|Unwind|Happy End|Silent Hill|Grey
Robotic Wisp Remixes: Your Contract Has Expired|Blammed (Robotic Wisp)|Dad Battle (Robotic Wisp)|Roses (Robotic Wisp)|Thorns (Robotic Wisp)
RoFNF Funkin': 2FAR|:3|Camp|Covitous|Dlemon|Mmm|Pibbys|Rhythm Feud
Ron Jr: RON JR
Ruvente-Night Masses: Archvente|Clandestine Ditty|Cool Matis|Dominance|Harmony|Matins|Rosebass|Serafim|Together|Vibe Check
Salty's Sunday Night: Best Girl|Father's Daughter|Daughter Complex|Salty Love|Sweet N' Spooky|Sour & Scary|Opheebop|Protect|Defend|Safeguard|Indie Star|Rising Star|Superstar|Order-Up!|Rush-Hour!|Freedom!|Buckets|Logarithms|Terminal
SanoBoy: Gospel (VS Whitty)|Zavodila (VS Whitty)
SantiOkuu: Expurgiosys|Caramelldansen (SantiOkuu Remix)|Rockefeller (SantiOkuu Remix)|Super Funky Idol
Saturday Morning Skirmish: Rhythm Rally|Versus
Secret Histories: Best Friends|Confrontation|Dark Secrets|Deadly Obsession|Red Flag
Seek's Cool Deltarune Mod: All Stars|Astra Perumbulis|Chip Ahoyeth|Goner|HYPERLINK|In My Way|Ragdoll Chaos|Showstopping|Smile Award
Shaggy x Matt: Power Link|Revenge|Final Destination
Sharv Mashups: Copycat but Everyone Sings it|Nerves but Everyone Sings it|Release but Everyone Sings it
Skalloween Spectracle: All Saints Scramble|Eleventh Hour|Superduperstitious
Sky Remanifested: Forever|Sky|Manifest|Forever HIGH|Sky HIGH|Manifest HIGH|Phantasm|ExUrggAtion|Sunshine|Light Blue|Sez|Overfilled|Crack
Soupsilon: Fallen Symphony|Freedom Dive|AZUMAKA GAMMA SQUAD|GHOST|Rude Babaage
Stardust Tunes: Fang Remix|Gospel Remix|K.O.U. - Cosmic Remix|Nerves (Stardust Remix)|Rain Clouds|Ugh|Guns|Stress
Starlight Mayhem: Rebooted: Inverted-Ascension|Inverted-Ascension (Old)|Echoes|Echoes (Old)|Artificial|Parallax|Starstorm|Coda|It's Complicated
Starving Artist: Hunger|Aspirer|Crybaby|Empty
Step Right Up: Deep Dream|Evilkaru|Face Me|Godkiller (Act 1: Void to Flame)|Mind's Eye|Mortis|Nasu|No More|The Escapade (Act 1: Hush, Hush, Behind the Door)
SV Music: Body F10ating in the Zero Gravity Space|Distorted Space|Lunar Abyss|Obby Soda|Polyriddim|Racemization|Wizards
The Golden One: Carnitas|Isolation|Isolation (Fanon)|Night-Sky
The Holiday Mod: Deck|Holiday|Holiday Classic|J.A.W.A|Plum|Santa|Demolition|Feliz|Hark|You|Zanta
The Nefarious Mr. Barnacle: NEFARIOUS
The R3take Collection: Hes Red!|I'm Wing Gaster!|Thats Not Red!?|Unemployed
The Trollge Files: Philophobia|Sadness|Rage|Incident|Redemption|Pteromerhanophobia|Technophobia|Glossophobia|Dystychiphobia|My Dear|Athazagoraphobia|Your Mom|Daisuki
The X Event: Overwrite|Inking Mistake|Relighted
Touhou: Lunar Clock|Night of Nights|Bad Apple|Reisen's Theme|Koishi's Theme|Rumia's Theme|Shinmyoumaru's Theme|Cirno's Theme|Marisa's Theme|Miko's Theme|Mokou's Theme|Nitori's Theme|Aya's Theme|Aya's Theme - Wind God Girl (SWR Version)|Flandre's Theme|Nue's Theme|Dream Battle|Remilia's Theme|Suwako's Theme|Yoshika's Theme|Utsuho Reiuji's Theme|Yukari's Theme|Youmu's Theme|Okina's Theme|Odoru Mizushibuki|The Sea Where One's Home Planet Reflects|Junko's Theme|Suika's Theme
Tricky (Legacy): Improbable Outset|Madness|Hell Clown|Expurgation
Tux Trouble: Chuck'z|Chuck'z (Duet)|Daemon|Daemon (Duet)|Exorcism|F.L.O.S.S|Fangs|Flame War|S.T.Y.L.E|Troublemakers|Troublemakers (Duet)|True Trolling
Twinsomnia: Boogieman|Power Hour|Roughhouse|Sleeptalk
Undertale: Megalo Strike Back|Megalovania (Camellia Remix)|Rude Buster (Camellia Remix)
Viernes Noche Chile: Tesoro Nacional: Chuncho|Chupeteao|Condoriku|Consentida|Fonda Fight|Golazo|La Gran Apuesta|Megamix Anti-18|Mouske Choque|Noche de Fonda|No More Cueca|Piantes|Puro Metal Po'|Your Fonda My Anticuchos
Vitor0502 Mashups: Astral Calamity but Everyone Sings it|Bushwhack but Everyone Sings it|Casanova but Everyone Sings it|Expurgation but Everyone Sings it|Final Destination but Everyone Sings it|Missingno but Everyone Sings it|Termination but Everyone Sings it (Vitor0502)|You Can't Run but Everyone Sings it
VS .EXE: Too Slow|You Can't Run|Triple Trouble|Endless|Cycles|Execution|Too Fest|Chaos|Sunshine|Faker|Black Sun|Milk|Personel|Fatality|Fight or Flight|Gotta Go|Malediction|Manual Blast|Perdition|Prey|Round-A-Bout|Substantial|Too Slow Encore
VS Ace: Concrete Jungle|Noreaster|Sub-Zero|Frostbite|Cold Front|Cold Hearted|Cryogenic|Groundhog Day|North|Ectospasm (Ace Version)
VS Aflac: Loaf|Loaf (Classic)|Blazeborn|Blazeborn (Classic)|The End|The End (Classic)|Chorus|Chorus (Classic)|Pillars|Chaos|Crisis|Destruction|Trance|Copy Cat
VS AGOTI: Screenplay|Parasite|A.G.O.T.I
VS Alfie: Cryptic|Debt|Forest Fire|Goat|Spectral Sonnet|The Bell|VS Ralsei
VS Alfie - Megamix!: All Saints Scramble|Candlelit Clash|Forest Fire|Goat Remake|Goated|Heart Attack|Interrupted|Jelly Jamboree|Mansion Match|Minimize|Pasta Night|Spectral Sonnet|Spectral Sonnet Beta|Spooks
VS Alfie - Moonlight Serenade: Anemoia|Channel Surfers|Convicted Love|Dreamcatcher|Eye of the Beholder|Forest Fire|Jammed Cartridge|Menu Theme|Punch Buggy!!!|Rooftop Talkshop
VS Annie: Good Enough|Lover|Tug of War|Animal
VS Auditor: Encavmaphobia|Captivity|Damnation|Dissension|Gateway|Monochrome|Supremacy|Unhinged
VS Beegie: Popsicle Sticks|Swingin|Teehee
VS Blackjack: Ambush|Busted|Daemonophobia|Deal With The Devil|Elimination|Epic|Gamble|Place Your Bet
VS Bob: Sunshine|Withered|Run|Ron|Trouble|Onslaught|Little Man|Ron (B-Side)|Ron (Wreach Remix)
VS Botfriend: Screw Loose
VS Brick: Brick|Dripping|Him|Kill Issue|Spit It Again
VS Bum Kicker: Bum|Kicker
VS Bunny: Musical Memory
VS Camellia: First Town of This Journey|Liquated|Why Do You Hate Me?|Quaoar|Crystallized|Nacreous Snowmelt|GHOST|GHOUL|GHOST (VIP)|Dance with Silence|Burning Aquamarine|TremENDouS|Tomato Town|TOAST
VS Cloud: Cloud|Hurricane|Rain|Silver Lining
VS Coco: Calm|Calm-Paster|Joyful
VS Cyclops - Speed.GIF: Control (Loaded)|Control|Instigation|Manipulation
VS Cyrix: Assembly|Voltage|Integer Overflow|System Crash|Mosfet|OVERCLOCK|Reboot|Wattage|Boolhardy|Frostbyte|Nosignal
VS Damn Daniel: Heartache|SANS.|Spamton
VS Dave & Bambi - Volume 1: Adventure|Backseat|Blocked|Bonus Song|Bot Trot|Corn Theft|Glitch|House|Insanity|Kabunga|Master|Maze|Overdrive|Polygonized|Roofs|Splitathon|Supernovae|Vs Dave Rap 2|Warmup
VS Dave and Bambi: Warmup|House|Insanity|Polygonized|Blocked|Corn Theft|Maze|Splitathon|Shredder|Greetings|Interdimensional|Rano|Supernovae|Glitch|Master|Kabunga|Roofs|Furiocity|Recursed|Bonus Song|Bot Trot|Escape from California|Adventure|Overdrive|Mealie|Indignancy|Memory|Cheating|Unfairness|Exploitation
VS Documic.txt: BP (Encore)|Format Fight|Minor Inconvenience|New Document|PC Takeover|System Captured|The Awesome (Encore)
VS Door Stuck!: Alliance|Can't Make It|Door Freeman|Door Madness|Door Stuck|Genuine Sucker|Spheres Stuck
VS Eteled: Dream of Peace|Diagraphephobia|Post Mortal|Plaything|System Failure
VS Ethernet: Else If|Jammed|Right Now|Scientist fix a Printer
VS Filip: BIG CHANCE!!|Countertop|Say My Name, Elyse
VS Fireboy & Watergirl: Crystal|Expurgation|Flash Games|Friv|Last Game|Temple
VS Flippy: Flippin Roll|Happy|Massacre|Flippin Out|UnFlipped Out
VS Flippy: Flipped Out! (Demo): Triggered|Slaughter|Assault
VS FNaF 1: The Fazbear|Inside the Shell|Broken Inside|First to Go|Terrorizing|Shut the Door|Midnight Snack|Rummager|One More Bite|Pirate Adventure|Walk the Plank|Lost at Sea|The Happiest Day|Freddy Snailbear|Power Outage|Backroom|Beatbox|Dead Inside|Let Us In
VS Garcello: Headache|Nerves|Release|Fading
VS Gingerboy: Brave|Ink|Moon|Pastry|Sugar Rush|Supreme
VS Herobrine Reborn / Reborn Tales: Bedrock|Bloodlust|Crashlog|Creepypasta Clash|Cutoff|Danger|Danger (Classic)|Deathwish|Deletion|Desolation|Diverge|Fallen|Final Warning|Final Warning EMIX|Final Warning SMOKEMIX|Nevermore|No Escape|No Escape EMIX|No Escape HELLMIX|Petrify|Roasted Beef|Shootout|Sighting|Summon
VS Huggy: Playtime
VS Impostor (Legacy): 49|Armed|Ashes|Blackout|Boiling Point|Chewmate|Chippin'|Chipping|Chlorophyll|Crew Homicide|D'low|Danger|Defeat|Delusion|Don't Lied|Double Kill|Double Trouble|Drippypop|Ejected|Esculent|Finale|Greatest Plan|Heartbeat|Identity Crisis|IDK|Inflorescence|Insane Streamer|Lemon Lime|Lights Down|Magmatic|Mando|Meltdown|Monotone Attack|Neurotic|O2|Oversight|Ow|Pinkwave|Pretender|Reactor|Reinforcements|Rivals|Room Code|Sabotage|Sauces Moogus|Stargazer|Suspect|Sussus Moogus|Sussus Nuzzus|Sussus Toogus|Sussy Wussy|Titular|Tomongus Tuesday|Top 10|Torture|Triple Threat|Trot Away|Turbulence|Victory|Voting Time|Who
VS Impostor (UPDOG): Meltdown|Sabotage|Sussus Moogus
VS Impostor: Black Betrayal: Betrayal|Betrayal (Blackout Remix)|Deceived|Defeat (B-Sides)|Double Trouble (Blackout Remix)|Double Trouble (Remix)|Overboard|Overboard (Blackout Remix)|Reactor (B-Side)|Report-Edd|Skinwalker|Sussus Pibbis|Top Ten Sus|Top Ten Sus 2|Unhinged
VS Impostor: Black Betrayal DX: Altercation|Betrayal DX Remastered|Blazing Duo|Conductor|Deceived|Malfunction|Prevail|Reactor|Report Red|Terror|Unhinged
VS Isaac: Acceptance|Avarice|Decide|Delirious|Innermost Apocalypse|Misperception|Sacrificial
VS JARED: Get Real|Mullin
VS Jimmy: Abstract|Dead End|New York Slide|Palette|Rough Draft|Unwell
VS K.O.U.: Space-Boy|Cosmic|K.O.U.|Lockdown|Quasar|Twinkle
VS KadeDev: Cough|Jumpin'|Banger|Finale|Happy
VS Kapi - Arcade Showdown: Meowgun|Scratch Post|Catnip|Pyoro|Sanctuary|Wocky|Beathoven|Hairball|Nyaw
VS Kirby Dave: Absurd|Apprehended|Bars|Chippy|Dead Hope|Funhouse|Green Screen|Heavy Metal|Kirbstomped|Kirby Dave.png|My Baldi|Quirk|Radiation|Realization|Shut Up|Skunktank|Spiked Up|Squabble|Squirkle Warp|Stars|Stunk Up|Torment
VS Lav: Dream Natura|Nature|Tempting
VS LongestSoloEver: Amplified|DAW Wars|DAW Wars (Mania Mix)|Gain Stage|Gain Stage (Mania Mix)|Limiter|Means of Destruction
VS Lucky Boy: Lucky Boy|Luckylife|Nightlight|Nightmare
VS Mami: Connect|Reminisce|Salvation|Mamigation
VS Mann Co: Atomic Punch|Maggots|Inferno|Iron Curtain|Frontier Justice|Clinical Trial|Infiltrator|Property Damage|Monochrome|Honorbound|Eyelander|You Can't Run|Strongermann|Dispenser|Trolling|Skill Issue|Sniper
VS Masterz: Blimey|Bruv|Innit|Terminus (Tsuraran Remix)
VS Matt: Light It Up|Light It Up (Old)|Ruckus|Ruckus (Old)|Target Practice|Target Practice (Old)|Sporting|Boxing Match
VS Matt WIIK 3: Fisticuffs|Wind-Up|Deathmatch|King-Hit|Light It Up|Ruckus|Target Practice|Sporting|Boxing Match|Fishycuffs|Incursion|TKO|Uppercut
VS Matt Wiik 4 (Fanmade): War of Honor|Opponent|Combat|Endless Battle|Champion|Purgatory
VS Max: Boarding|Dripstanation|Maxochrome|Miscalculated|Power Down|Stop Signs|Sweet Scoops|Takeover|Tom Foolery|Y.H.A.A.Y.D
VS Minds: Abysm|Aurora|Constellation|Goofy Ahh Bear
VS NekoFreak: The Date|Red Flag|GTHO|Left Swipe|Tripping|Datura Dynamo|Smol|Frontin|Hubris
VS Nonsense (v1.5): Baffled|Common Sense Reoccurance|Contextual|Get Out|Gibberish
VS Ohagi: Ebullient|Floor Vanquisher|Night Sky|Night Walker|Promenade|Reverberation|Shooting Star|Skyscraper
VS Pac-Man: Judger|La-Grasa|Power-Ups|Professional
VS Pompom: Sugar Cookie|Key Lime|Stomachache|Biscuit|Gateau|Pom Pomeranian
VS Rainbow Friends: Friends to Your End
VS RetroSpecter: Satisfracture|Spectral|Retro|Ectospasm|Ectospasm (Apocalypse)|Fuzzy Feeling|Acidiron|Acidiron (Hell)|Brownstorm|Corruptro|Ectotastic|Fuzziest Feeling|Heartmelter|Icebreaker|Mompoms|Overtime|Postgame|Preppy|Preseason|Satisflatter|Satisfracture (Remix)|Scaly Feeling|Sigma
VS Ron: Ayo|Bloodshed|Trojan Virus|File Manipulation|Atelophobia|Factory Reset|Trouble|Bijuu|Ayo (B-Side)|Bloodshed (B-Side)|Trojan Virus (B-Side)|Atelophobia (B-Side)|Factory Reset (B-Side)|Dave FNF|Pretty Wacky|Wasted
VS RON: Memes Forgotten: Bloodwrath|Internal Bleeding|Lost Files|Pretend
VS Sasn: Snas
VS Scrape (Demo): Mistake
VS Shaggy: Astral Calamity|Big Shot|Blast|Disassembler|Eater|Eruption|Kakyoin|Soothing Power|Super Swag|Talladega|Thunderstorm
VS Shaggy: Mystery Inc Remixes: Astral Calamity (Mystery Inc Mix)|Big Shot (Matt Mix)|Blast (Mystery Inc Mix)|Dissasembler (Mystery Inc Mix)|Eruption (Mystery Inc Mix)|Final Destination (Mystery Inc Mix)|God Eater (Mystery Inc Mix)|Kaio-Ken (Mystery Inc Mix)|Power Link (Mystery Inc Mix)|Revenge (Mystery Inc Mix)|Soothing Power (Mystery Inc Mix)|Super Saiyan (Mystery Inc Mix)|Talladega (Mystery Inc Mix)|Thunderstorm (Mystery Inc Mix)|Where Are You (Mystery Inc Mix)
VS Sketchy: Line Art|Sketched Out|Rip And Tear
VS Slenderman: Access Denied|Engage|Play With Me|Static|Thanatophobia|Unstable
VS Sly: Busted|Demise|Dumb|Expire|Hoodie|Minus Rematch Remix|Nightmare|Quake|Quake Remix|Rampage|Reality|Rematch|Resonance|Roger|Sly|Slyception|Sly Reel|Torment|Untitled|Wow
VS Soup: Overflow|Souped Up
VS Static: Buzz|Funk|Genesis|Midnight Channel|Primetime
VS Steve: Bonk|Bos|Copper|Craft Away|Craft Away (Old)|Entity|Espionage|Fast Travel|Gapple|Iron Picks|Iron Picks (Old)|Kick|Mine|Overseen|Overseen (Old)|Retired|Suit Up|Suit Up (Old)|Tick Tock|Tick Tock (Old)|Underrated|Underrated (Old)|UOH|UOH (Old)
VS Stickman: Sticking|Fight|Serious|Boombox|Wrath Soul|Atomixx
VS Sunday: Valentine|Bi-Nb|Mark|Madness (Sunday Cover)
VS Tabi: My Battle|Last Chance|Song #3
VS Tord: Norway|Tordbot
VS Tord Red Fury: Aerodynoskix (Tord Cover)|Aftermath|Crusade|Enemy|Final Faceoff|Foe|Friendamy|Grenade|Leader|Lollipops|Necromancy|Norway|Paradox|Ruined|Shot Memory|Sliter|Target|The Army|The End|Tordbot|Warface|Yawron
VS Tree: Trunk|Warning|Revolution|Quack|Goosh|Synergy|Prom
VS Tricky: Clowned Out: Assault|Expurgation|Hellclown|Improbable Outset|Madness|Tiky
VS UniqueGeese: Ascend|B-Sides Fresh|Cooked|Epic|Flightless|Flock|Flock BETADCIU|GeeseTune|Homage|Little Bird|Mason Moment|Monochrome (UniqueGeese)|Neobattle
VS Vamp: Vamp|Vamp (Pico Mix)|Vamp (Wrecked)|Violent|Violent (Pico Mix)|Violent (Wrecked)|Vivacious|Vivacious (Pico Mix)|Vivacious (Wrecked)
VS Whitty: Definitive Edition: Lo-Fight|Overhead|Ballistic|Underground|Low-Rise|Faucet|Lo-Fight (HQ)|Overhead (HQ)|Ballistic (HQ)|Underground (HQ)|Lowrise (HQ)|Hungry (HQ)|Faucet (HQ)|Ballistic (Beta Mix)|Ballistic (Remix)
VS Zardy: Foolhardy|Bushwhack
VS. Matt: wiik100: Banger|Banger (Classic)|Banger (st4r Mix)|Edgy (Classic)|Mat|Mat (Classic)|Sabre|Slices
Wednesday's Disloyalty: Accelerant|Battered|Carnival in Toyland|Clubhouse|Corpse|Cravings|Dejection|Hellhole|Hunger Pangs|Last Day|Needle Mouse|Phantasm|Spring March|Sunsets|Unknown Defeat|Unknown Suffering|Untold Loneliness|Versiculus Iratus|Vesania|Wistfulness
Week's End Witchcraft: Ipomoea|Silent Garden|Chromablitz
Whitty: Lo-Fight|Overhead|Ballistic|Ballistic (Remastered)|Ballistic (RetroSpecter Remix)
Whitty and Carol's Night Out: Whitroll|Perfume|Heartbass
Wii Funkin' Corruption: REBORN: Alarmiing|Aniihilation|Ballin' (Corruption Mix)|Calamiity|Catalyst|Deciimation|Epilepsii|Eterniity|Final Timeout|Genesis|Hatarii|Hatarii Vip|Haxchi|Hohohomebrew|Homebrew|Hotwiire|Katana|Last Resort|Matt Bounce (Corruption Mix)|Nostalgia|Ones (Corruption Mix)|Overkiill|Paradox|Purgatorii|Rapture|Reborn|Reliic|Terminus|Thriiman|Tiramisu|Unbound|Wretched|Yabuse|Your Personal Hell (Corruption Mix)
Wii Funkin' Resort: Acoustic|Advantage|Beefed Up|Blacklight|Boxing Match (Resort Mix)|D3FECT|Daito|Decked|Doodle|Empty Fade|Everlyst|Fault Line|Final Fist|Footwork|GameBoy|GBA|Genz|Get Real|Glove Check|Goat|Gr00ve|Haymaker|Intensity|Kendo|Left Hook (Resort Mix)|Light It Up (Resort Mix)|Mobility|Ones|Ones (Legacy)|Overtime|Parasitic|Prizefight|Proto|Resort|Ringside|Ruckus (Resort Mix)|Skilled|Sporting (Resort Mix)|Sword Up|Target Practice (Resort Mix)|Tommy|True Edge|Twos
Wii Funkin' Wiik 4 (Fanmade): Dodging|Engarde|Showdown|Warmup
Yoylecake Central: Ah-A-Ah|Arachnid|Batter|Beefy Die|Blocked Off|Bowling With Explosions|Bug Intolerance|Deeky Boogy Doog|Disturbing Footage|Equations|Evil Look|Existent|Fatslob|Large BBQ|Lunacy|Luxury|Melody|Newbie Alliance|Pixelated Pipe|Pluswified|Puppetry|Replay|Robotic Acceptance|Self Titled|Shooting|Stupid Murder|Teapot|Veganism|Yeah I Know|Yoyleberries|Zeeky Boogy Doog
"""
FUNKY_SONGS = {}  # song: the mods that have it
for _line in FUNKY_LIST.splitlines():
    _first, *_songs = _line.split("|")
    _mod, _first = _first.rsplit(": ", 1)  # some mods and songs have ": " in their name
    for _song in (_first, *_songs):
        FUNKY_SONGS.setdefault(_song, []).append(_mod)
BUILT_IN = (FISCH, GPO, FRUIT, FUNKY)  # games with their own page instead of typed steps


class Picture:
    """Part of the game, read by position on the game picture instead of by pixel."""

    def __init__(self, area, left, top, right, bottom):
        x, y, w, h = area
        self.x, self.y = x + round(left), y + round(top)
        wide, tall = max(2, round(right - left)), max(2, round(bottom - top))
        self.data, self.width, self.height, self.row = grab(self.x, self.y, wide, tall)
        self.scale = self.width / wide
        self.left, self.top = round(left), round(top)

    def at(self, x, y):
        """Red, green, blue."""
        column = min(max(int((x - self.left) * self.scale), 0), self.width - 1)
        line = min(max(int((y - self.top) * self.scale), 0), self.height - 1)
        spot = line * self.row + column * 4
        blue, green, red = self.data[spot:spot + 3]
        return red, green, blue


class FruitMacro:
    """Press Play in the lobby, walk out of the safe zone, use every move that's ready. Repeat."""
    unit = "moves used"
    AIM = (0.583, 0.43)  # where moves are aimed. In the lobby there's no button here.
    MAX_LEVEL = 300
    # The game's digits, 6 wide and 8 high, 9 = fully white. For reading levels.
    DIGITS = {
        "0": "048730599993996896992497992497894696499993047730",
        "1": "799999699999007999007999007999007999006999004999",
        "2": "268761899995362697001796016982179920699998799998",
        "3": "679884899994007971039971029996110697798994689850",
        "4": "007940029810079300198340797894999999444895000790",
        "5": "499994499994496210599993477897220598899995578741",
        "6": "026874299993697231898972898797694398398796037751",
        "7": "777787798996760893001981004960007930029700038300",
        "8": "168861698895795597399993697795992298697796168761",
        "9": "168740798895993398896799289899111697387993478620"}

    # The same for the thin digits in the top left corner, 8 wide and 12 high.
    LEVEL_DIGITS = {
        "0": "027997201830038155000055730000278100001891000009"
             "910000099100001982000027550000462830038202799720",
        "1": "000014770036968948841089220000890000008900000089"
             "000000890000008900000089000000890000008900000078",
        "2": "578997303211149200000065000000550000008400000570"
             "000048100004810000481000048100004811111188888888",
        "3": "478998402210028300000056000000560000028203777930"
             "012224830000004800000019000000383210028567899850",
        "4": "000620000028000000550000008100000370011007300450"
             "190004505500045085444674555557750000045000000440",
        "5": "477777735533333163000000630000007223430078755782"
             "210000570000002900000029000000472100039367889730",
        "6": "005899830762111147000000730000008213320098755781"
             "920000568200001973000019460000381841028401699730",
        "7": "888888882222223900000056000001920000056000001920"
             "000066000001920000056000001920000056000000820000",
        "8": "037997403831138474000037730000374700007404866840"
             "184225827400003791000019920000285820027504899840",
        "9": "027996102841158074000074920000479200002865000029"
             "187568890034312900000037000000651100158138998610"}

    def __init__(self, settings):
        self.moves = [int(key) for key in dict.fromkeys(re.sub(r"[\s,]", "", settings["moves"]))
                      if key in "123456789"]
        if not self.moves or re.search(r"[^1-9\s,]", settings["moves"]):
            raise ValueError("Moves must be the numbers of your moves, like 1234.")
        self.deaths, self.playing = 0, False
        self.turn = 0  # which move to try next
        self.rest = {}  # move -> don't try before this time
        self.misses = {}
        self.switch = settings.get("switch") == "yes"
        self.checked = None  # when the stored fruits were last looked through
        self.slot, self.full = None, set()  # the slot in use, and slots that reached the highest level
        self.switched, self.next_respawn = 0, 0
        self.finished = False  # every fruit is at the highest level
        self.at_top, self.next_level = 0, 0  # times in a row the level read as the highest
        self.exp, self.same = None, 0  # EXP text, and moves used since it last changed
        self.lost = None  # since when it's been somewhere unknown after the fruit menu

    # ---- looking
    @classmethod
    def play_button(cls, area):
        """Middle of the lobby's Play button, or None. Never any other button."""
        found = cls.menu(area)
        return found and found[0]

    @staticmethod
    def menu(area):
        """The lobby's Play and Spin Fruit buttons, or None."""
        _, _, w, h = area
        view = Picture(area, w / 2 - 0.13 * h, 0.4 * h, w / 2 + 0.13 * h, h)
        for beside in (0.095, 0.075, 0.055):  # buttons can be smaller in other window shapes
            runs = []
            for step in range(int(0.4 * h), int(h)):
                r, g, b = view.at(w / 2 - beside * h, step)
                if b > 85 and b - r > 40 and b - g > 50 and r > g and g < 80:
                    if runs and step - runs[-1][1] <= 3:
                        runs[-1][1] = step
                    else:
                        runs.append([step, step])
            middles = [(top + bottom) / 2 for top, bottom in runs if bottom - top > 0.02 * h]
            if len(middles) < 4:
                continue
            gaps = [low - high for high, low in zip(middles, middles[1:])]
            gap = sorted(gaps)[len(gaps) // 2]
            if any(abs(one - gap) > 0.12 * gap for one in gaps):
                continue
            # "PLAY" is much shorter than every other button's text.
            for middle in middles:
                bright = [x for x in range(int(w / 2 - beside * h), int(w / 2 + beside * h))
                          if any(min(view.at(x, middle + up * gap)) > 180 for up in (-0.08, -0.04, 0, 0.04, 0.08))]
                if bright and 0.5 < (bright[-1] - bright[0]) / gap < 1.2 and middle == middles[0]:
                    return (w / 2, middle), (w / 2, middles[1])
        return None

    @classmethod
    def read_number(cls, view, left, top, right, bottom):
        """The white number at the right end of a line of text, or None if it isn't clear."""
        step = 1 / view.scale
        wide, high = int((right - left) / step), int((bottom - top) / step)
        light = [[min(view.at(left + x * step, top + y * step)) for x in range(wide)] for y in range(high)]

        def match(start, end, upper, tall, limit, most=3):
            """(how badly it fits, the digits) for one shape. Cuts it up where digits touch."""
            while start < end and not any(line[start] > limit for line in light):
                start += 1
            size, best = end - start, None
            if 0.25 * tall < size <= 1.15 * tall:
                cells = [sum(light[int(upper + tall * (row + (b + 0.5) / 4) / 8)][
                    int(start + size * (column + (a + 0.5) / 4) / 6)] > limit
                    for a in range(4) for b in range(4)) * 9 / 16 for row in range(8) for column in range(6)]
                scores = sorted((sum(abs(cell - int(want)) for cell, want in zip(cells, shape)) / 48, digit)
                                for digit, shape in cls.DIGITS.items() if (digit == "1") == (size < 0.62 * tall))
                if scores[0][0] <= 1.9 and (len(scores) == 1 or scores[1][0] - scores[0][0] >= 0.35):
                    best = scores[0]
            if size > 1.15 * tall and most > 1:
                for cut in range(int(end - 1.15 * tall), int(end - 0.3 * tall)):
                    last = match(cut, end, upper, tall, limit, 1)
                    first = last and match(start, cut, upper, tall, limit, most - 1)
                    if first and (best is None or max(first[0], last[0]) < best[0]):
                        best = max(first[0], last[0]), first[1] + last[1]
            return best
        for limit in (200, 180, 215, 150):
            shapes, start = [], None
            for x in range(wide + 1):
                filled = x < wide and any(line[x] > limit for line in light)
                if filled and start is None:
                    start = x
                elif not filled and start is not None:
                    rows = [y for y in range(high) if max(light[y][start:x]) > limit]
                    if rows[-1] - rows[0] > 0.4 * high:
                        shapes.append((start, x, rows[0], rows[-1] + 1))
                    start = None
            number, after = "", None
            for start, end, upper, lower in reversed(shapes):
                tall = lower - upper
                if after is not None and after - end > 0.42 * tall:
                    break  # the space before the word
                digits = match(start, end, upper, tall, limit)
                if not digits:
                    number = ""
                    break
                number, after = digits[1] + number, start
            if number and len(number) <= 3:
                return int(number) if number[0] != "0" and int(number) <= cls.MAX_LEVEL else None
        return None

    @classmethod
    def shelf(cls, area):
        """The stored fruit being shown: (level, equipped, is there one before, one after), or None."""
        _, _, w, h = area
        middle = w / 2
        view = Picture(area, middle - 0.1 * h, 0.62 * h, middle + 0.42 * h, 0.75 * h)

        def white(left, right, upper=0.695, lower=0.725):
            spots = [min(view.at(middle + (left + (right - left) * x / 30) * h, (upper + (lower - upper) * y / 12) * h))
                     for x in range(30) for y in range(12)]
            return sum(light > 190 for light in spots) / len(spots)
        if not 0.15 < white(0.121, 0.193) < 0.8 or not 0.1 < white(-0.065, 0.10, 0.625, 0.65) < 0.8:  # Equip, Spin Chance
            return None
        level = cls.read_number(view, middle + 0.2 * h, 0.654 * h, middle + 0.332 * h, 0.682 * h)
        return level, white(0.098, 0.115) > 0.08, white(-0.03, -0.005) > 0.05, white(0.325, 0.35) > 0.05

    @classmethod
    def level(cls, area):
        """Your fruit's level from the top left corner, or None if it isn't clear."""
        _, _, w, h = area
        view = Picture(area, 0.046 * h, 0.074 * h, 0.114 * h, 0.112 * h)
        data, row = view.data, view.row
        # Grey only: Roblox's own white statistics text can overlap the first digit.
        light = [[104 < min(data[y * row + x * 4:y * row + x * 4 + 3]) < 190 for x in range(view.width)]
                 for y in range(view.height)]
        shapes, start = [], None
        for x in range(view.width + 1):
            filled = x < view.width and any(line[x] for line in light)
            if filled and start is None:
                start = x
            elif not filled and start is not None:
                rows = [y for y in range(view.height) if any(light[y][start:x])]
                if rows[-1] - rows[0] > 0.5 * view.height:
                    shapes.append([start, x, rows[0], rows[-1] + 1])
                start = None
        if not 1 <= len(shapes) <= 3:
            return None
        upper, lower = shapes[-1][2:]
        tall, number = lower - upper, ""
        for start, end, top, bottom in reversed(shapes):
            if len(number) == 2:
                start = max(start, end - round(0.6 * tall))  # leave out what sticks to the first digit
            elif abs(top - upper) > 0.12 * tall or abs(bottom - lower) > 0.12 * tall:
                return None
            wide = end - start
            cells = [sum(light[min(view.height - 1, int(upper + tall * (line + (b + 0.5) / 4) / 12))][
                int(start + wide * (column + (a + 0.5) / 4) / 8)]
                for a in range(4) for b in range(4)) * 9 / 16 for line in range(12) for column in range(8)]
            scores = sorted((sum(abs(cell - int(want)) for cell, want in zip(cells, shape)) / 96, digit)
                            for digit, shape in cls.LEVEL_DIGITS.items()
                            if (digit == "1") == (wide < 0.4 * tall))
            if scores[0][0] > 3 or (len(scores) > 1 and scores[1][0] - scores[0][0] < 0.25):
                return None
            number = scores[0][1] + number
        return int(number)

    @staticmethod
    def exp_text(area):
        """The shape of the EXP percentage under your level."""
        _, _, w, h = area
        view = Picture(area, 0.045 * h, 0.112 * h, 0.116 * h, 0.132 * h)
        step = 1 / view.scale
        return [min(view.at(view.left + x * step, view.top + y * step)) > 185
                for y in range(int(0.02 * h / step)) for x in range(int(0.07 * h / step))]

    @staticmethod
    def in_combat(area):
        """The white IN COMBAT text with its black outline is showing."""
        _, _, w, h = area
        view = Picture(area, w / 2 - 0.09 * h, 0.79 * h, w / 2 + 0.09 * h, 0.825 * h)
        spots = [view.at(view.left + x, view.top + y) for x in range(0, int(0.18 * h), 2)
                 for y in range(0, int(0.035 * h), 2)]
        return (sum(min(spot) > 200 for spot in spots) > 0.01 * len(spots)
                and sum(max(spot) < 40 for spot in spots) > 0.02 * len(spots))

    @staticmethod
    def in_safe_zone(area):
        """The green IN SAFEZONE text is showing."""
        _, _, w, h = area
        view = Picture(area, w / 2 - 0.09 * h, 0.785 * h, w / 2 + 0.09 * h, 0.835 * h)
        green = total = 0
        for y in range(view.top, view.top + int(0.05 * h), 2):
            for x in range(view.left, view.left + int(0.18 * h), 2):
                r, g, b = view.at(x, y)
                total += 1
                green += g > 190 and g - r > 60 and g - b > 40
        return green > 0.04 * total

    def bar(self, area):
        """The move bar: [(cooling down, brightness)] for each move, or None if it isn't showing."""
        _, _, w, h = area
        view = Picture(area, w / 2 - 0.36 * h, 0.85 * h, w / 2 + 0.36 * h, h)
        for size in dict.fromkeys((round(0.0755 * h, 2), round(0.0473 * w, 2))):
            top, pitch = h * 0.994 - size, size * 1.034

            def marked(left):  # the white key number with its black shadow
                spots = [view.at(left + size * x / 100, top + size * y / 100)
                         for x in range(8, 36, 2) for y in range(10, 38, 2)]
                return any(min(s) > 190 for s in spots) and any(max(s) < 45 for s in spots)
            for count in range(9, 1, -1):
                lefts = [w / 2 + (index - count / 2) * pitch + (pitch - size) / 2 for index in range(count)]
                if lefts[0] < w / 2 - 0.36 * h or not all(map(marked, lefts)):
                    continue
                return [(self.cooling(view, left, top, size),
                         sum(sum(view.at(left + size * x / 100, top + size * y / 100))
                             for x in range(45, 90, 5) for y in range(13, 24, 3)) / 108) for left in lefts]
        return None

    @staticmethod
    def cooling(view, left, top, size):
        """A move that isn't ready has a yellow line around it, which shrinks as it cools down."""
        yellow = 0
        for step in range(8, 93, 3):
            for sides in (((x, step) for x in range(4, 11)), ((x, step) for x in range(89, 97)),
                          ((step, y) for y in range(3, 11)), ((step, y) for y in range(89, 97))):
                yellow += any(r > 150 and g > 135 and 0 <= r - g < 45 and g - b > 32 for r, g, b in (
                    view.at(left + size * x / 100, top + size * y / 100) for x, y in sides))
        return yellow > 2

    @staticmethod
    def selected(bar, move):
        lights = sorted(light for _, light in bar)
        return bar[move - 1][1] > lights[(len(lights) - 1) // 2] + 22

    @staticmethod
    def scenery(area):
        """A few pixels from both sides, to tell if walking still changes the view."""
        _, _, w, h = area
        spots = []
        for left in (0.12, 0.66):
            view = Picture(area, left * w, 0.25 * h, (left + 0.22) * w, 0.7 * h)
            spots += [view.at((left + 0.011 * x) * w, (0.25 + 0.03 * y) * h)
                      for x in range(20) for y in range(15)]
        return spots

    # ---- doing
    @staticmethod
    def tap(key, hold=0.06):
        key_event(key, True)
        try:
            time.sleep(hold)
        finally:
            key_event(key, False)

    def walk_out(self, run, area):
        """Hold W. Jump and turn when a wall is in the way."""
        run.say("walking out of the safe zone")
        gone, turned, stuck, before = None, time.monotonic(), 0, self.scenery(area)
        key_event("w", True)
        try:
            while run._active():
                run._sleep(0.4)
                now = time.monotonic()
                if self.in_safe_zone(area):
                    gone = None
                elif not self.bar(area):
                    return  # died, or back in the lobby
                elif gone is None:
                    gone = now
                elif now - gone > 2.5:  # a bit further, so it isn't at the edge
                    return
                after = self.scenery(area)
                change = sum(abs(a - b) for one, two in zip(before, after)
                             for a, b in zip(one, two)) / (3 * len(after))
                before = after
                stuck = stuck + 1 if change < 4 else 0
                if stuck == 1:
                    self.tap("space")
                elif stuck >= 3 or (gone is None and now - turned > 12):
                    self.tap("right", random.uniform(0.3, 0.9))
                    turned, stuck, before = time.monotonic(), 0, self.scenery(area)
        finally:
            key_event("w", False)

    def check_level(self, area):
        """Read the level in the top left corner, about once a second."""
        now = time.monotonic()
        if now < self.next_level:
            return
        self.next_level = now + 1
        level = self.level(area)
        if level == self.MAX_LEVEL:
            self.at_top += 1
        elif level:
            self.at_top = self.same = 0

    def count_exp(self, area):
        """Notice when moves stop giving EXP. Backup for when the level is covered or unclear."""
        now = self.exp_text(area)
        lit = sum(now)
        if not lit:
            return
        if self.exp and sum(a != b for a, b in zip(now, self.exp)) < 0.35 * lit:
            self.same += 1
        else:
            self.exp, self.same = now, 0

    def respawn(self, run, area):
        """Back to the lobby to change fruit. Waits until you're out of combat, which saves bounty."""
        run.say("highest level, waiting until you're out of combat")
        calm = give_up = time.monotonic()
        while run._active() and time.monotonic() - calm < 6:
            if not self.bar(area):
                return  # already died
            if self.in_combat(area):
                calm = time.monotonic()
            if time.monotonic() - give_up > 180:
                self.same = self.at_top = 0  # try again later
                return
            run._sleep(0.3)
        if not run._active():
            return
        run.say("respawning to change fruit")
        self.tap("esc")
        run._sleep(1)
        self.tap("r")
        run._sleep(1)
        _, _, w, h = area
        view = Picture(area, w / 2 - 0.25 * h, 0.4 * h, w / 2, 0.5 * h)
        asked = all(20 <= r < 60 and 80 < b < 170 and b > g + 40 for r, g, b in (
            view.at(w / 2 + x * h, y * h) for x, y in ((-0.216, 0.44), (-0.18, 0.43), (-0.147, 0.461))))
        if not asked or not run._active():  # not the question it expected, so close the menu
            self.tap("esc")
            self.same = self.at_top = 0
            run._sleep(1)
            return
        self.tap("enter")
        self.playing = False  # not a real death
        self.checked = None
        self.full.add(self.slot)
        self.next_respawn = time.monotonic() + 3600  # in case it was wrong about the level
        run._sleep(6)

    def settle(self, run, area):
        """The fruit on the shelf, once two looks agree."""
        before = None
        for _ in range(12):
            run._sleep(0.3)
            now = self.shelf(area)
            if now and now == before:
                return now
            before = now
        return None

    def change_fruit(self, run, area, spin_menu):
        """Go through the stored fruits from slot 1 and use the first one below the highest level.
        Only uses the shelf. The chest that spins is on the other side of the room."""
        run.say("checking your fruits")
        x, y, w, h = area
        self.checked, self.lost = time.monotonic(), time.monotonic()
        self.exp, self.same, self.at_top = None, 0, 0

        def click(across, down):  # from the middle of the picture
            if run._active():
                click_at(x + round(w / 2 + across * h), y + round(down * h))
                time.sleep(0.15)  # then out of the way: the game's white cursor can cover the text
                mouse_move(x + round(w / 2 - 0.3 * h), y + round(0.93 * h))
        click_at(x + round(spin_menu[0]), y + round(spin_menu[1]))
        run._sleep(9)
        for _ in range(3):
            if self.menu(area) or not run._active():
                return
            click(-0.16, 0.466)  # the shelf
            now = self.settle(run, area)
            if now:
                break
        else:
            return
        for _ in range(20):
            if not now or not now[2]:
                break
            click(-0.016, 0.711)
            run._sleep(1.2)
            now = self.settle(run, area)
        for slot in range(1, 21):  # the first slot that isn't at the highest level
            if now and now[0] is None:  # look again, the fruit's glow can cover the level
                run._sleep(1)
                now = self.settle(run, area)
            if not now or not run._active():
                return
            level, equipped, _, more = now
            # If it can't read the level here, it uses the fruit and reads the level in the game.
            if slot not in self.full if level is None else level < self.MAX_LEVEL:
                self.finished, self.slot = False, slot
                if equipped:  # its turn, and it's already in use
                    run.say(f"keeping slot {slot}, level {level or 'unclear'}")
                    return
                run.say(f"switching to slot {slot}, level {level or 'unclear'}")
                click(0.157, 0.711)
                run._sleep(2)
                now = self.settle(run, area)
                if now and now[1]:
                    self.switched, self.next_respawn = self.switched + 1, 0
                return
            if not more:
                break
            click(0.340, 0.711)
            run._sleep(1.2)
            now = self.settle(run, area)
        self.finished = True

    def cycle(self, run):
        """One step. True if a move was used."""
        area = roblox_area()
        if not area:
            run._sleep(0.5)
            return False
        bar = self.bar(area)
        if not bar:
            return self.lobby(run, area)
        self.playing, self.lost = True, None
        self.check_level(area)
        if self.switch and (self.at_top >= 4 or self.same >= 10) and not self.finished and \
                time.monotonic() > self.next_respawn:
            self.respawn(run, area)
            return False
        if self.in_safe_zone(area):
            self.walk_out(run, area)
            return False
        now = time.monotonic()
        for index in range(len(self.moves)):
            move = self.moves[(self.turn + index) % len(self.moves)]
            if move <= len(bar) and not bar[move - 1][0] and self.rest.get(move, 0) <= now:
                self.turn = (self.turn + index + 1) % len(self.moves)
                return self.use(run, area, bar, move)
        if min(self.moves) > len(bar):
            raise RuntimeError(f"your fruit only has {len(bar)} moves in its bar")
        run.say(f"waiting for a move, died {self.deaths}x")
        run._sleep(0.2)
        return False

    def lobby(self, run, area):
        button = self.play_button(area)
        if not button:
            if self.lost and time.monotonic() - self.lost > 4:  # leave the fruit menu
                run.say("going back to the lobby")
                click_at(area[0] + round(0.0708 * area[3]), area[1] + round(0.0585 * area[3]))
                self.lost = time.monotonic() + 3
            run.say("waiting for the game")
            run._sleep(0.4)
            return False
        run._sleep(0.6)  # the buttons slide in, so wait until they stay put
        again = self.play_button(area)
        if not again or abs(again[1] - button[1]) > 2 or not run._active():
            return False
        if self.playing:
            self.deaths += 1
            self.playing = False
        self.rest, self.misses = {}, {}
        self.lost = None
        if self.switch and (not self.checked or time.monotonic() - self.checked > 1800):
            found = self.menu(area)
            if found:
                self.change_fruit(run, area, found[1])
            return False
        run.say(f"clicking Play, died {self.deaths}x")
        click_at(area[0] + round(again[0]), area[1] + round(again[1]))
        run._sleep(4)
        return False

    def use(self, run, area, bar, move):
        """Select a move and click. It worked if its yellow line shows up."""
        run.say(f"using move {move}, died {self.deaths}x")
        if not self.selected(bar, move):
            self.tap(str(move))
            run._sleep(0.3)
            bar = self.bar(area)
            if not bar or not self.selected(bar, move):
                run._sleep(0.3)  # still busy with the last move
                return False
        if not run._active():
            return False
        click_at(area[0] + round(area[2] * self.AIM[0]), area[1] + round(area[3] * self.AIM[1]))
        end = time.monotonic() + 8
        while run._active() and time.monotonic() < end:
            run._sleep(0.2)
            bar = self.bar(area)
            if bar and move <= len(bar) and bar[move - 1][0]:
                self.misses[move] = 0
                self.count_exp(area)
                return True
            if not bar and self.play_button(area):
                return False
        # Some moves only work with an enemy close by. Try those less often.
        self.misses[move] = self.misses.get(move, 0) + 1
        self.rest[move] = time.monotonic() + min(120, 20 * self.misses[move])
        return False


class FunkyMacro:
    """Funky Friday, solo only: presses each arrow when it reaches its target, song after song."""
    unit = "songs played"
    KEYS = "aswd"
    LANES = (-0.0831, -0.0277, 0.0277, 0.0831)  # from the middle, as a part of the height
    TARGET, SIZE = 0.8398, 0.0215  # height of the targets, and half their size
    TOP = 0.36
    # The words "Play Solo", 30 wide and 8 high. Another player nearby changes the button's words.
    SOLO = ("000000000000000000000000000000000022000000000003200000000000"
            "000178220020230285312030022000000668430381660274176160274000"
            "000741610664710016514430514000000500654443500173466464465000"
            "000000000000000000000000000000000000000000000000000000000000")

    # The handwritten characters of the stats: width in 1/1000, then 18 rows of 17 dots as numbers.
    MARKER = {
        "-": (609, [0, 0, 0, 0, 0, 0, 0, 0, 0, 8064, 32736, 32704, 0, 0, 0, 0, 0, 0]),
        "0": (687, [0, 192, 960, 2016, 4064, 8160, 8160, 15472, 30832, 30776, 28728, 61560, 61944, 65520,
                 32736, 16256, 0, 0]),
        "1": (322, [0, 8192, 12288, 14336, 14336, 14336, 14336, 14336, 14336, 14336, 30720, 30720, 28672,
                 28672, 28672, 24576, 0, 0]),
        "2": (650, [0, 1536, 16320, 32736, 16368, 4336, 496, 2016, 4032, 7936, 15872, 15384, 32764, 32764,
                 32760, 16128, 0, 0]),
        "3": (562, [0, 0, 16320, 65504, 65504, 65472, 8064, 16128, 16256, 8128, 1984, 448, 32704, 32704, 32512,
                 31744, 0, 0]),
        "4": (582, [0, 384, 384, 25024, 25024, 29056, 29152, 32736, 16352, 16320, 3840, 1792, 1792, 1536, 1792,
                 1792, 512, 0]),
        "5": (580, [0, 0, 3584, 8184, 16376, 32760, 32640, 31744, 16128, 8064, 1920, 448, 32704, 32704, 16256,
                 7680, 0, 0]),
        "6": (501, [0, 0, 3584, 7936, 7936, 15360, 14336, 30720, 28672, 30592, 61312, 65408, 65408, 65408,
                 65280, 31744, 0, 0]),
        "7": (576, [0, 0, 32512, 65408, 65472, 960, 448, 448, 4080, 16368, 32736, 16128, 3584, 3584, 7168,
                 3072, 0, 0]),
        "8": (537, [0, 1024, 8032, 16224, 32624, 29680, 29152, 16320, 16256, 15872, 16128, 14080, 13056, 16128,
                 16128, 7680, 0, 0]),
        "9": (529, [0, 512, 3968, 8064, 16320, 31168, 32736, 32736, 32704, 384, 896, 896, 896, 768, 768, 768, 0, 0]),
        ".": (229, [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 57344, 57344, 57344, 0, 0]),
        " ": (370, [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]),
    }

    def __init__(self, settings):
        try:
            self.early = float(settings["early"]) / 1000
        except ValueError:
            raise ValueError("Timing must be a number, like 25.") from None
        self.song = "" if settings["song"] == ANY_SONG else settings["song"]
        self.level = FUNKY_LEVELS.index(settings["level"]) if settings["level"] in FUNKY_LEVELS else 0
        self.auto, self.tuned = settings["auto"] == "yes", None  # a corrected timing, for the window to show
        self.picked, self.tries, self.searches = not self.song, 0, 0
        self.speed, self.next_ready = None, 0
        self.notes = 0
        self.solo = 0  # when this macro last saw a song that it started with Play Solo

    @classmethod
    def button(cls, area):
        """'solo' for the green Play Solo button, 'choose' when a difficulty is needed, else None."""
        _, _, w, h = area
        view = Picture(area, w / 2 + 0.2 * h, 0.8 * h, w / 2 + 0.54 * h, 0.86 * h)
        edges = [view.at(w / 2 + x * h, y * h) for x in (0.222, 0.235, 0.507, 0.52) for y in (0.818, 0.843)]
        if all(max(e) - min(e) < 12 and 70 < e[0] < 150 for e in edges):
            return "choose"
        # Green, and a darker green while the mouse is on it.
        if not all(g > 130 and 40 < r < 170 and 50 < b < 180 and g - max(r, b) > 45 for r, g, b in edges):
            return None
        off = 0
        for line in range(8):
            for column in range(30):
                lit = sum(min(view.at(w / 2 + (244 + 150 * (column + (a + 0.5) / 4) / 30) * h / 861,
                                      (698 + 35 * (line + (b + 0.5) / 4) / 8) * h / 861)) > 200
                          for a in range(4) for b in range(4))
                off += abs(lit * 9 / 16 - int(cls.SOLO[line * 30 + column]))
        return "solo" if off / 240 < 2 else "other"

    @classmethod
    def read_mean(cls, area):
        """The Mean MS in the stats after a song. Below 0 is too late. None if it isn't clear."""
        _, _, w, h = area
        em, left, base = 0.029172 * h, w / 2 + 0.16301 * h, 0.4666 * h
        view = Picture(area, left - 0.4 * em, base - 1.1 * em, left + 5.3 * em, base + 0.5 * em)
        # The text can sit a few pixels off, so try it around the expected place.
        found = sorted(filter(None, (cls.read_line(view, left + across * em, base + down * em, em)
                                     for down in (0, -0.04, 0.04, -0.08, 0.08, -0.12, 0.12)
                                     for across in (0, -0.04, 0.04, -0.08, 0.08, -0.12, 0.12, -0.16, 0.16))))[:3]
        if not found:
            return None
        best = float(found[0][1])
        agree = len(found) == 3 and all(abs(float(text) - best) < 1 for _, text in found)
        return best if found[0][0] < (1.42 if agree else 1.1) else None

    @classmethod
    def read_line(cls, view, left, base, em):
        """(how badly it fits, the number) for handwritten text that starts there, or None."""
        image = [[min(1.0, max(0.0, (min(view.at(left + (x + 0.5) / 20 * em, base + (y - 15.5) / 20 * em)) - 100) / 110))
                  for x in range(-1, 100)] for y in range(18)]
        costs = {}

        def cost(char, start):  # how badly this character fits there
            if (char, start) not in costs:
                wide, rows = cls.MARKER[char]
                costs[char, start] = sum(abs((rows[y] >> (15 - x) & 1) - image[y][start + x + 1])
                                         for y in range(18) for x in range(round(wide * 0.02)))
            return costs[char, start]
        states, done = [(0.0, 0, "")], []
        for _ in range(8):
            following = []
            for bad, place, text in states:
                for char, (wide, _) in cls.MARKER.items():
                    whole = text + char
                    if not re.fullmatch(r"-?(\d{0,3}|\d{1,3}\.\d{0,2}|\d{1,3}(\.\d{1,2})? )", whole) or place > 4300:
                        continue
                    state = bad + cost(char, round(place * 0.02)), place + wide, whole
                    (done if char == " " else following).append(state)
            states = sorted(following, key=lambda state: state[0] / state[1])[:12]
        if not done:
            return None
        done.sort(key=lambda state: state[0] / state[1])
        bad, place, text = done[0]
        return bad / (place * 0.02), text.strip()

    @staticmethod
    def stats_open(area):
        """The red close button of the stats that show after a song."""
        _, _, w, h = area
        view = Picture(area, w / 2 + 0.38 * h, 0.3 * h, w / 2 + 0.44 * h, 0.345 * h)
        # Between the arms of the white cross: left, right, above and below its middle.
        spots = [view.at(w / 2 + (0.4205 + x) * h, (0.3249 + y) * h)
                 for x, y in ((-0.0078, 0), (0.0078, 0), (0, -0.0078), (0, 0.0078))]
        dark = view.at(w / 2 + 0.392 * h, 0.324 * h)
        return all(r > 190 and g < 140 and b < 140 for r, g, b in spots) and max(dark) < 70

    def picture(self, area):
        """The brightness of a thin line down the middle of each lane, and when it was seen."""
        x, y, w, h = area
        left, top = w / 2 - 0.09 * h, self.TOP * h
        now = time.perf_counter()
        data, wide, high, row = grab(x + round(left), y + round(top), round(0.18 * h), round(0.52 * h))
        scale = wide / round(0.18 * h)
        step = max(1, round(scale))
        lanes = []
        for lane in self.LANES:
            spot = int((w / 2 + lane * h - round(left)) * scale) * 4
            lanes.append([max(three) for three in zip(data[spot::row * step], data[spot + 1::row * step],
                                                      data[spot + 2::row * step])])
        return now, lanes, step / scale

    @staticmethod
    def runs(line, limit):
        """[start, end) of every stretch brighter than the limit."""
        found, start = [], None
        for index, light in enumerate(line):
            if light > limit:
                if start is None:
                    start = index
            elif start is not None:
                found.append((start, index))
                start = None
        if start is not None:
            found.append((start, len(line)))
        return found

    def board(self, area):
        """The four empty targets of a song."""
        _, lanes, unit = self.picture(area)
        h = area[3]
        for line in lanes:
            def lit(place):
                middle = int((place - self.TOP) * h / unit)
                return max(line[max(0, middle - 5):middle + 6], default=0) > 120
            inside = int((self.TARGET - self.TOP) * h / unit)
            if not (lit(self.TARGET - self.SIZE) and lit(self.TARGET + self.SIZE)
                    and max(line[inside - 6:inside + 6], default=255) < 110):
                return False
        return True

    # ---- playing
    def press(self, stop):
        """Runs next to the watching, so keys go down at the right moment."""
        down = [None] * 4  # the note being held in each lane
        try:
            while not stop.is_set():
                now = time.perf_counter() + self.early
                for lane in range(4):
                    note = down[lane]
                    if note and note["up"] is not None and now >= note["up"]:
                        key_event(self.KEYS[lane], False)
                        note["done"], down[lane] = True, None
                    waiting = self.tracks[lane]
                    for note in waiting:
                        if note["down"] or note["due"] is None or now < note["due"]:
                            continue
                        note["down"] = True
                        if now - note["due"] > 0.15:
                            note["done"] = True
                            continue
                        if down[lane]:
                            key_event(self.KEYS[lane], False)
                            down[lane]["done"] = True
                            time.sleep(0.004)
                        key_event(self.KEYS[lane], True)
                        self.notes += 1
                        if not note["hold"]:
                            note["up"] = now + 0.045
                        down[lane] = note
                time.sleep(0.001)
        finally:
            for key in self.KEYS:
                key_event(key, False)

    def watch(self, seen, line, lane, unit, h):
        """Follow every note in a lane, and work out when it reaches the target."""
        target, half = (self.TARGET - self.TOP) * h / unit, self.SIZE * h / unit
        tracks = self.tracks[lane]
        bright, whole = self.runs(line, 195), self.runs(line, 105)
        guess = self.speed or 1.0 * h / unit
        free = list(tracks)  # a note can stay visible for a moment after it was pressed
        heads = [(start, start + half) for start, end in reversed(bright)
                 if start >= 3 and end - start >= 1.2 * half and start + half <= target - 0.4 * half]
        found = {}
        # First the notes that are where they should be, then ones that lag behind after a freeze.
        for reach in ((1.2 * half + 0.018 * guess if self.speed else 5 * half), 0.13 * guess):
            for start, middle in heads:
                if start in found:
                    continue
                near = [(abs(middle - track["seen"][-1][1] - guess * (seen - track["seen"][-1][0])), number)
                        for number, track in enumerate(free) if middle > track["seen"][-1][1] - 2]
                if near and min(near)[0] < reach:
                    found[start] = free.pop(min(near)[1])
        for start, middle in heads:
            track = found.get(start)
            if not track:
                track = {"seen": [], "tail": [], "due": None, "up": None, "hold": False,
                         "down": False, "done": False, "measured": False}
                tracks.append(track)
            track["seen"].append((seen, middle))
            first_seen, first = track["seen"][0]
            if middle - first > 0.12 * h / unit and seen > first_seen:
                points = track["seen"]  # best straight line through everything seen of it
                when = sum(point[0] for point in points) / len(points)
                where = sum(point[1] for point in points) / len(points)
                pace = (sum((a - when) * (b - where) for a, b in points)
                        / sum((a - when) ** 2 for a, _ in points))
                if middle - first > 0.25 * h / unit:
                    if not track["measured"]:
                        track["measured"] = True
                        self.paces.append(pace)
                    elif track is self.newest:
                        self.paces[-1] = pace
                    self.newest = track
                    recent = sorted(self.paces[-25:])
                    self.speed = recent[len(recent) // 2]
                pace = self.speed or pace
            else:
                pace = self.speed
            if pace:
                dues = sorted(when + (target - place) / pace for when, place in track["seen"][-9:])
                track["due"] = dues[len(dues) // 2]
            body = next((run for run in whole if run[0] <= start < run[1]), None)
            if body and body[0] < start - 0.5 * half:
                track["hold"] = True
                self.tail(track, seen, body[0], target, half)
        for track in tracks:  # holds whose head has already passed
            if track["down"] and track["hold"] and not track["done"]:
                body = next((run for run in whole if run[1] > target - 1.6 * half and run[0] < target - half
                             and run[1] - run[0] > 0.4 * half), None)
                if body:
                    self.tail(track, seen, body[0], target, half)
        for track in list(tracks):
            if seen - track["seen"][-1][0] > 0.6 and (track["done"] or not track["down"]):
                tracks.remove(track)

    def tail(self, track, seen, start, target, half):
        if start < 3 or not self.speed:
            return  # the end isn't on screen yet
        track["tail"].append(seen + (target - start - 0.5 * half) / self.speed)
        last = sorted(track["tail"][-7:])
        track["up"] = last[len(last) // 2]

    def play(self, run, area):
        self.tracks, self.paces = [[], [], [], []], []
        self.newest = None
        self.speed = None  # every song can scroll at its own speed
        stop = threading.Event()
        presser = threading.Thread(target=self.press, args=(stop,), daemon=True)
        before = sys.getswitchinterval()
        sys.setswitchinterval(0.0005)
        presser.start()
        h, alive, last = area[3], time.monotonic(), None
        try:
            while run._active():
                seen, lanes, unit = self.picture(area)
                # The song is over when the targets are gone, or the dark lanes behind them.
                spots = [int((self.TARGET + side * self.SIZE - self.TOP) * h / unit) for side in (-1, 1)]
                under = int((self.TARGET + 1.45 * self.SIZE - self.TOP) * h / unit)
                if sum(any(max(line[spot - 5:spot + 6], default=0) > 120 for spot in spots) for line in lanes) >= 3 \
                        and sum(max(line[under - 3:under + 3], default=255) < 105 for line in lanes) >= 2:
                    alive = time.monotonic()
                    if lanes != last:  # the same picture again says nothing about where the notes are now
                        for lane, line in enumerate(lanes):
                            self.watch(seen, line, lane, unit, h)
                elif time.monotonic() - alive > 0.1:  # keys would make the character walk off the stage
                    for tracks in self.tracks:
                        tracks[:] = [track for track in tracks if track["down"]]
                    if time.monotonic() - alive > 1.5:
                        return True
                last = lanes
                run.say(f"playing, {self.notes} notes")
                time.sleep(0.001)
        finally:
            stop.set()
            presser.join(1)
            sys.setswitchinterval(before)
        return False

    @staticmethod
    def search_words(name, tries=0):
        """What to type in the game's search: the name, up to the first character that can't be typed."""
        name = name.lower().replace("\u2019", "'")
        if tries >= 2:  # nothing found twice, so leave out an ending like "(Old)"
            name = name.split(" (")[0]
        parts = [part.strip() for part in re.split(r"[^a-z0-9 ()'!?&:.,#-]+", name)]
        return parts[0] if len(parts[0]) >= 3 or len(parts) == 1 else max(parts, key=len)

    @staticmethod
    def found_song(area):
        """The game's list has at least one song, so its first card is there."""
        _, _, w, h = area
        view = Picture(area, w / 2 + 0.01 * h, 0.35 * h, w / 2 + 0.1 * h, 0.37 * h)
        return all(min(view.at(w / 2 + x * h, 0.366 * h)) > 32 for x in (0.02, 0.05, 0.09))

    def pick_song(self, run, click, area):
        """Search for the song in the game and click the first one found: the best match."""
        words = self.search_words(self.song, self.searches)
        run.say(f"finding {self.song}" if self.searches < 2 else f"not found, so trying {words}")

        def press(key, count=1, pause=0.012):
            for _ in range(count):
                if run._active():
                    key_event(key, True)
                    time.sleep(0.006 if count > 1 else 0.07)
                    key_event(key, False)
                    time.sleep(pause)
        for _ in range(2):  # empty the search box, starting from its end
            click(0.158, 0.2834)
            run._sleep(0.4)
            press("backspace", 45)
        run._sleep(1.5)  # the game lags while it filters songs, and drops letters typed too fast
        pause = 0.12 + 0.08 * min(self.searches, 3)
        self.searches += 1
        for char in words:
            if not run._active():
                return
            if char.isalnum() or char == " ":
                press("space" if char == " " else char, pause=pause)
            else:
                tap_char(char)
                run._sleep(0.5)  # the game changes symbols, which leaves the cursor in the wrong place
                click(0.158, 0.2834)
                run._sleep(0.3)
        press("enter")  # leaves the search box, or the next click would only do that
        run._sleep(2)
        if not self.found_song(area):
            if self.searches >= 4:
                raise RuntimeError(f"can't find the song {self.song} in the game")
            return
        click(-0.0418, 0.345)
        run._sleep(1.5)
        self.picked = True

    def tune(self, area):
        """Correct the timing with what the game measured in the last song. True if that could be read."""
        mean = self.read_mean(area)
        if mean is not None and self.notes > 20 and 3 <= abs(mean) < 90:
            self.early = min(0.15, max(-0.05, self.early - 0.9 * mean / 1000))
            self.tuned = round(self.early * 1000)
        return mean is not None

    def wait_for_player(self, run, area, button):
        """The song is picked by hand in the game, so touch nothing until it starts."""
        if button == "solo":
            self.solo = time.monotonic() + 30  # it may start any time now
            run.say("ready, press Play Solo")
        elif button == "choose":
            self.solo = 0
            run.say("pick a song and a difficulty")
        elif button == "other":
            self.solo = 0
            run.say("another player joined. It only plays solo")
        elif self.solo and time.monotonic() - self.solo < 12:
            run.say("waiting for the song")
        else:
            self.solo = 0
            run.say("waiting for you to close the stats" if self.stats_open(area) else
                    "waiting: get on a stage, hold E and pick a song")
        run._sleep(0.05)

    def cycle(self, run):
        """One step. True if a song was played."""
        area = roblox_area()
        if not area:
            run._sleep(0.5)
            return False
        x, y, w, h = area

        def click(across, down):
            click_at(x + round(w / 2 + across * h), y + round(down * h))
            time.sleep(0.1)
            mouse_move(x + round(w / 2), y + round(0.96 * h))  # don't cover any button
        if self.solo and self.board(area):
            # The board can flicker when a song starts, so this can happen more than once per song.
            self.play(run, area)
            self.solo = time.monotonic()
            return False
        button = self.button(area)
        if self.solo and (button or self.stats_open(area)):
            if self.auto and not button:
                for _ in range(4):
                    run._sleep(0.8)  # the numbers fade in
                    if self.tune(area) or not run._active():
                        break
            played, self.notes = self.notes > 0, 0
            if button != "solo":
                self.solo = 0
            if played:
                return True
        if not self.song:
            self.wait_for_player(run, area, button)
        elif button in ("choose", "solo") and not self.picked:
            self.pick_song(run, click, area)
        elif button == "choose":
            run.say("choosing the difficulty")
            place = max(0, self.level - self.tries)  # the song may have fewer of them
            click(0.3705, 0.4518 + 0.0596 * place)  # fits with and without a line of tags above
            run._sleep(1.5)
            self.tries += 1
            if self.song and self.tries > self.level + 2:
                if self.tries > 2 * self.level + 6:
                    raise RuntimeError(f"can't find the song {self.song} in the game")
                self.picked = False
        elif button == "solo":
            run.say("starting the song")
            self.tries = 0
            click(0.3705, 0.8304)
            self.solo = time.monotonic() + 12  # loading can take a while
            run._sleep(1.5)
        elif button == "other":
            run.say("another player joined, so waiting. It only plays solo")
            run._sleep(1)
        elif self.stats_open(area):
            click(0.4204, 0.324)
            run._sleep(1.5)
        elif self.solo and time.monotonic() - self.solo < 12:
            run._sleep(0.1)  # the song is starting, or the stats are about to show
        elif time.monotonic() > self.next_ready:
            self.solo = 0
            run.say("waiting until you're on a stage")
            key_event("e", True)
            try:
                run._sleep(1)
            finally:
                key_event("e", False)
            self.next_ready = time.monotonic() + 6
        else:
            run._sleep(0.3)
        return False


class FischMacro:
    """Cast, shake, reel, repeat. Only looks at the screen and presses keys and the mouse."""
    # Where the reel bar sits, as fractions of the game picture.
    unit = "reels done"
    LEFT, RIGHT, MIDDLE = 0.3016, 0.6985, 0.851
    FISH = (0x43, 0x4B, 0x5B)  # the thin fish marker
    BITE_LIMIT = 25            # seconds before casting again

    def __init__(self, settings):
        def number(key, low, high, label):
            try:
                value = float(settings[key])
                if low <= value <= high:
                    return value
            except ValueError:
                pass
            raise ValueError(f"{label} must be a number, like {FISCH_DEFAULTS[key]}.")
        control = number("control", -1, 1, "Control")
        resilience = number("resilience", -1e10, 1e4, "Resilience")
        self.cast_time = number("cast", 0.05, 5, "Cast hold")
        self.nav = settings["nav"].strip().lower()
        if len(self.nav) != 1:
            raise ValueError("UI Navigation key must be one character, like \\ or #.")
        first = ENCHANTS.get(settings["enchant"]) or SOVEREIGN.get(settings["enchant"]) or (0, 0)
        second = SECOND.get(settings["second"], (0, 0))
        # A rod with 0 Control has a bar 30% as wide as the reel.
        self.width = min(0.95, max(0.05, 0.3 + control + first[0] + second[0]))
        resilience += first[1] + second[1]
        # Low Resilience means a jumpier fish, so aim further ahead of it.
        self.lead = min(0.12, max(0.02, 0.09 - resilience * 0.001))
        self.press_nav = True
        self.fast = False  # this rod reels without needing any shaking
        self.misses = 0    # casts in a row without a bite
        self.design = None  # which reel design is showing

    def look(self, area):
        """Fish and bar position, 0..1 along the reel, for whichever reel design is showing."""
        if self.design:
            return self.design(area)
        for design in (self.look_plain, self.look_guitar):
            found = design(area)
            if None not in found:
                self.design = design  # keep to this one until the reel is over
                return found
        return None, None

    def look_guitar(self, area):
        """The Black Fairy Rod's guitar: a see-through bar with a thin border, and a dagger."""
        x, y, w, h = area
        top = y + h * 0.8393 - 8
        data, width, height, row = grab(x + round(w * self.LEFT), round(top),
                                        round(w * (self.RIGHT - self.LEFT)), round(h * 0.9 - (top - y)))
        scale = height / round(h * 0.9 - (top - y))
        step = max(1, round(scale))

        def green(line):
            start = int(line) * row
            return data[start + 1: start + width * 4: 4 * step]
        # The bar's top border is a light line with darkness on both sides of it.
        border = [62 <= value <= 150 for value in map(max, *(
            green(line) for line in range(int(4 * scale), int(12 * scale))))]
        count, size = len(border), round(len(border) * self.width)
        total, sums = 0, [0]
        for lit in border:
            total += lit
            sums.append(total)
        best = max(range(count - size + 1), key=lambda at: 2 * (sums[at + size] - sums[at]) - total)
        # Middle of equally good positions.
        score = sums[best + size] - sums[best]
        last = best
        while last + 1 <= count - size and sums[last + 1 + size] - sums[last + 1] == score:
            last += 1
        outside = (total - score) / max(1, count - size)
        if score < size * 0.75 or outside > 0.45:
            return None, None
        bar = ((best + last) / 2 + size / 2) / count
        # Below the bar only the dagger's bright, slightly tilted blade is this narrow.
        reach = max(3, round(7 * scale / step))
        scores = [0] * count
        lines = [line for line in range(int(43 * scale), int(62 * scale), max(1, round(2 * scale))) if line < height]
        for line in lines:
            values = green(line)
            shift = round((line / scale - 52) * 0.2 * scale / step)
            for at in range(reach + 4, count - reach - 4):
                spot = at + shift
                edge = max(values[spot - reach], values[spot + reach])
                if values[spot] > edge + 25:
                    scores[at] += min(90, values[spot] - edge)
        # Add neighbours together, since the blade is a few pixels wide.
        smooth = [scores[at - 1] + scores[at] + scores[at + 1] if 0 < at < count - 1 else 0 for at in range(count)]
        fish = max(range(count), key=smooth.__getitem__)
        if smooth[fish] < 55 * len(lines):
            return None, bar
        return fish / count, bar

    def look_plain(self, area):
        """The normal white bar. Find the fish marker and the white bar, as 0..1 along the reel. None if not seen."""
        x, y, w, h = area
        left = x + round(w * self.LEFT)
        data, width, height, row = grab(left, y + round(h * self.MIDDLE) - 4,
                                        round(w * (self.RIGHT - self.LEFT)), 9)
        rows = [row * line for line in (0, height // 2, height - 1)]
        fish_r, fish_g, fish_b = self.FISH
        fish, white = [], []
        for column in range(0, width):
            dark = bright = 0
            for start in rows:
                b, g, r = data[start + column * 4: start + column * 4 + 3]
                if b > 234 and g > 234 and r > 234:
                    bright += 1
                elif abs(r - fish_r) < 9 and abs(g - fish_g) < 9 and abs(b - fish_b) < 9:
                    dark += 1
            if dark >= 2:
                fish.append(column)
            elif bright >= 2:
                white.append(column)
        fish = self.biggest_group(fish, width * 0.01)
        white = self.biggest_group(white, width * 0.06)
        marker = (fish[0] + fish[-1]) / 2 / width if 1 <= len(fish) <= width * 0.06 else None
        bar = (white[0] + white[-1]) / 2 / width if len(white) >= width * 0.04 else None
        return marker, bar

    @staticmethod
    def biggest_group(columns, gap):
        groups = []
        for column in columns:
            if groups and column - groups[-1][-1] <= gap:
                groups[-1].append(column)
            else:
                groups.append([column])
        return max(groups, key=len, default=[])

    def cycle(self, run):
        """One fish. True once a reel has been played."""
        area = roblox_area()
        if not area:
            run._sleep(0.5)
            return False
        if None not in self.look(area):  # already reeling, for example after a pause
            return self.reel(run, area)
        run.say("casting")
        x, y, w, h = area
        mouse_move(x + w // 2, y + int(h * 0.45))
        run._sleep(0.15)
        if not run._active():
            return False
        mouse_button(True)
        try:
            run._sleep(self.cast_time)
        finally:
            mouse_button(False)
        run._sleep(1.2)
        if not run._active():
            return False
        run.say("waiting for a bite")
        soon = time.monotonic() + 3  # fast rods go straight to the reel
        while run._active() and time.monotonic() < soon:
            if None not in self.look(area):
                self.fast = True
                return self.reel(run, area)
            time.sleep(0.05)
        self.misses += 1
        # Usually the cast itself didn't register, so cast again before trying to shake:
        # the navigation key opens Roblox's own menu when there is nothing to shake.
        if self.misses <= (4 if self.fast else 1):
            return False
        run.say("shaking")
        if self.press_nav:
            tap_char(self.nav)
        self.press_nav = True
        end = time.monotonic() + self.BITE_LIMIT
        while run._active() and time.monotonic() < end:
            if None not in self.look(area):
                return self.reel(run, area)
            key_event("enter", True)
            time.sleep(0.03)
            key_event("enter", False)
            time.sleep(0.07)
        # Navigation may still be on, so don't toggle it off on the next cast.
        self.press_nav = False
        return False

    def reel(self, run, area):
        run.say("reeling")
        self.misses = 0 if self.fast else 1  # slow rods go straight to shaking next time
        holding = False
        seen = before = time.monotonic()
        started = seen
        bar = fish = 0.5
        bar_speed = fish_speed = 0.0
        try:
            while run._active() and time.monotonic() - started < 180:
                new_fish, new_bar = self.look(area)
                now = time.monotonic()
                step, before = max(now - before, 0.001), now
                if new_fish is None and new_bar is None:
                    if now - seen > 0.8:
                        break
                    time.sleep(0.01)
                    continue
                seen = now
                if new_bar is not None:
                    bar_speed += 0.5 * ((new_bar - bar) / step - bar_speed)
                    bar = new_bar
                if new_fish is not None:
                    fish_speed += 0.3 * ((new_fish - fish) / step - fish_speed)
                    fish = new_fish
                # The bar can't be centred on a fish near the ends of the reel.
                half = self.width / 2
                target = min(1 - half, max(half, fish + fish_speed * self.lead))
                want = target - bar - bar_speed * 0.2 > 0
                if want != holding:
                    mouse_button(want)
                    holding = want
                time.sleep(0.006)
        finally:
            self.design = None
            if holding:
                mouse_button(False)
        run._sleep(2)
        return True


def save_picture(path):
    """Save what the macro sees, to check it's looking at the right place."""
    area = roblox_area()
    data, width, height, row = grab(*area)
    lines = []
    for line in range(height):
        pixels = data[line * row: line * row + width * 4]
        rgb = bytearray(width * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = pixels[2::4], pixels[1::4], pixels[0::4]
        lines.append(b"\0" + rgb)

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    with open(path, "wb") as file:
        file.write(b"\x89PNG\r\n\x1a\n"
                   + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                   + chunk(b"IDAT", zlib.compress(b"".join(lines), 6)) + chunk(b"IEND", b""))


class Runner:
    """Repeats the steps in the background. Pauses when Roblox isn't in front."""

    def __init__(self, watcher):
        self.watcher = watcher
        self.stop_event = threading.Event()
        self.thread = None
        self.last_input = 0.0
        self.status = "Stopped"

    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, job, hours):
        if self.running:
            return
        self.stop_event.clear()
        self.end = time.monotonic() + hours * 3600 if hours else None
        self.checked, self.front = 0, False
        self.thread = threading.Thread(target=self._run, args=(job,), daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()

    def _active(self):
        if self.end and time.monotonic() >= self.end:
            self.stop_event.set()
        if time.monotonic() - self.checked > 1:
            self.front = roblox_in_front()
            self.checked = time.monotonic()
        return self.front and not self.watcher.left and not self.stop_event.is_set()

    def _sleep(self, duration):
        """Wait, but end early if stopped or Roblox loses focus."""
        end = time.monotonic() + duration
        while self._active():
            left = end - time.monotonic()
            if left <= 0:
                return
            self.stop_event.wait(min(left, 0.1))

    def say(self, doing):
        self.status = f"Running: {doing} ({self.loops} {self.unit})"

    def _run(self, job):
        self.loops, reason = 0, "Stopped"
        self.unit = getattr(job, "unit", "loops done")
        try:
            while not self.stop_event.is_set():
                if hasattr(job, "cycle"):
                    if self._wait_until_active():
                        self.loops += bool(job.cycle(self))
                        self.last_input = time.monotonic()
                    continue
                for step in job:
                    if not self._wait_until_active():
                        break
                    self.say(" ".join(map(str, step)))
                    self._do(step)
                    if step[0] != "wait":
                        self.last_input = time.monotonic()
                    self._sleep(0.1)
                else:
                    self.loops += 1
        except Exception as error:
            reason = f"Stopped by an error: {error}"
        finally:
            self.status = f"{reason} ({self.loops} {self.unit})"

    def _wait_until_active(self):
        while not self._active() and not self.stop_event.is_set():
            why = "not in a game" if self.watcher.left else "click into Roblox"
            self.status = f"Paused: {why} ({self.loops} {self.unit})"
            self.stop_event.wait(0.2)
        return not self.stop_event.is_set()

    def _do(self, step):
        kind = step[0]
        if kind == "wait":
            self._sleep(step[1])
        elif kind == "click":
            click_at(step[1], step[2])
        else:
            key_event(step[1], True)
            try:
                self._sleep(0.08 if kind == "press" else step[2])
            finally:
                key_event(step[1], False)


# -------------------------------------------------------------------- GUI
BACK, CARD, FIELD, LINE, HOVER = "#0e1a24", "#162633", "#0f1f2b", "#24394a", "#31506a"
TEXT, MUTED, FAINT, ACCENT = "#e8f0f2", "#94adbb", "#5a7384", "#ff8a5c"


class App(tk.Tk):
    def __init__(self, server, hidden=False):
        super().__init__()
        if hidden:
            self.withdraw()
        self.server = server
        self.closing = self.restart = False
        self.request = None
        self.seen = None
        self.title("Roblox Macro Hub")
        self.geometry("520x740")
        self.minsize(460, 660)
        self.set_style()
        self.watcher = GameWatcher()
        self.updater = Updater()
        self.runner = Runner(self.watcher)
        self.pressed = {"F6": False, "F7": False}
        self.games = self.load()
        self.current = next(iter(self.games))

        body = ttk.Frame(self, padding=(20, 16, 20, 14))
        body.pack(fill="both", expand=True)

        head = ttk.Frame(body)
        head.pack(fill="x", pady=(0, 12))
        ttk.Label(head, text="Roblox Macro Hub", style="Title.TLabel").pack(side="left")
        self.version_label = ttk.Label(head, style="Muted.TLabel")
        self.version_label.pack(side="right")

        game = ttk.Frame(body, style="Card.TFrame", padding=12)
        game.pack(fill="x")
        game.columnconfigure(0, weight=1)
        self.picker = ttk.Button(game, text="\u2039 Games", width=9, command=self.open_home)
        self.picker.grid(row=0, column=1, sticky="ns")
        self.game_label = ttk.Label(game, style="Game.TLabel", padding=(4, 5))
        self.game_label.grid(row=0, column=0, sticky="w")
        self.delete_button = ttk.Button(game, text="Delete", width=7, command=self.delete_game)
        self.delete_button.grid(row=0, column=2, padx=(6, 0), sticky="ns")

        # Packed from the bottom up, so these never get squeezed out.
        footer = ttk.Frame(body)
        footer.pack(side="bottom", fill="x", pady=(12, 0))
        self.auto = tk.BooleanVar(value=self.autostart)
        ttk.Checkbutton(footer, text="Open when I join a game", variable=self.auto,
                        command=self.change_autostart).pack(side="left")
        ttk.Button(footer, text="Quit", width=5, command=self.close).pack(side="right")
        self.update_button = ttk.Button(footer, command=self.update_clicked)
        self.update_button.pack(side="right", padx=(0, 6))

        self.start_button = ttk.Button(body, style="Start.TButton", command=self.toggle)
        self.start_button.pack(side="bottom", fill="x")
        timing = ttk.Frame(body)
        timing.pack(side="bottom", fill="x", pady=12)
        ttk.Label(timing, text="Stop after").pack(side="left")
        self.hours = ttk.Entry(timing, width=5, justify="center")
        self.hours.insert(0, "8")
        self.hours.pack(side="left", padx=8)
        ttk.Label(timing, text="hours (0 = never)", style="Muted.TLabel").pack(side="left")
        self.status = ttk.Label(body, style="Status.TLabel", anchor="w", padding=(12, 9))
        self.status.pack(side="bottom", fill="x")

        middle = ttk.Frame(body)
        middle.pack(fill="both", expand=True, pady=12)
        self.steps_panel = ttk.Frame(middle, style="Card.TFrame", padding=14)
        ttk.Label(self.steps_panel, justify="left", style="CardMuted.TLabel", text=(
            "One step per line, repeated until you stop it:\n"
            "press e   |   hold w 5   |   click 500 300   |   wait 2\n"
            "F7 adds a click step where your mouse is.")).pack(anchor="w")
        self.steps = tk.Text(self.steps_panel, height=8, width=20, undo=True, relief="flat",
                             bg=FIELD, fg=TEXT, insertbackground=TEXT, selectbackground=LINE,
                             highlightthickness=0, padx=10, pady=8, font=("Courier", self.base))
        self.steps.pack(fill="both", expand=True, pady=(10, 0))
        self.build_fisch(middle)
        self.build_gpo(middle)
        self.build_fruit(middle)
        self.build_funky(middle)
        self.build_home()
        self.build_chooser()

        self.show()
        self.open_home()
        # Closing the window keeps the watcher going. Quit really quits.
        self.protocol("WM_DELETE_WINDOW", self.hide)
        if sys.platform == "darwin":
            self.createcommand("::tk::mac::ReopenApplication", self.reopen)
            self.createcommand("::tk::mac::Quit", self.close)
        self.listener = threading.Thread(target=self.listen, daemon=True)
        self.listener.start()
        self.watcher.start()
        self.updater.start()
        self.change_autostart()
        self.after(50, self.tick)

    def load(self):
        self.fisch = dict(FISCH_DEFAULTS)
        self.gpo = dict(GPO_DEFAULTS)
        self.fruit = dict(FRUIT_DEFAULTS)
        self.funky = dict(FUNKY_DEFAULTS)
        self.job = None
        self.stay_active = True
        self.links, self.autostart = {}, True  # links: Roblox game id -> name in the list
        try:
            with open(SAVE_FILE, encoding="utf-8") as file:
                data = json.load(file)
            games = data.get("games")
            if isinstance(games, dict):
                self.links = dict(data.get("links", {}))
                self.autostart = bool(data.get("autostart", True))
                self.stay_active = bool(data.get("stay_active", True))
                self.fisch.update({key: str(value) for key, value in data.get("fisch", {}).items()
                                   if key in FISCH_DEFAULTS})
                self.gpo.update({key: str(value) for key, value in data.get("gpo", {}).items()
                                 if key in GPO_DEFAULTS})
                self.fruit.update({key: str(value) for key, value in data.get("fruit", {}).items()
                                   if key in FRUIT_DEFAULTS})
                self.funky.update({key: str(value) for key, value in data.get("funky", {}).items()
                                   if key in FUNKY_DEFAULTS and str(value) not in ("8", "25")})
            else:
                games = data  # file from the first version
            # Older versions added every game that was played. Remove those, unless steps were written.
            added = [name for name in self.links.values() if name not in BUILT_IN
                     and str(games.get(name, "")).strip() in ("", BLANK.strip())]
            games = {name: text for name, text in games.items() if name not in added}
            self.links = {key: name for key, name in self.links.items() if name not in added}
            if games:
                return {**dict.fromkeys(BUILT_IN, ""), **{str(name): str(text) for name, text in games.items()}}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError, TypeError):
            try:
                os.replace(SAVE_FILE, SAVE_FILE + ".broken")  # keep it, don't overwrite it
            except OSError:
                pass
        return {**dict.fromkeys(BUILT_IN, ""), "Example game": EXAMPLE}

    def save(self):
        self.games[self.current] = self.steps.get("1.0", "end-1c")
        try:
            with open(SAVE_FILE, "w", encoding="utf-8") as file:
                json.dump({"games": self.games, "links": self.links,
                           "fisch": self.fisch_settings(), "gpo": self.gpo_settings(),
                           "fruit": self.fruit_settings(),
                           "funky": self.funky_settings(),
                           "stay_active": self.active_box.get(),
                           "autostart": self.auto.get()}, file, indent=2)
        except OSError as error:
            messagebox.showerror("Couldn't save", str(error))

    def change_autostart(self):
        try:
            set_autostart(self.auto.get())
        except OSError as error:
            messagebox.showerror("Couldn't change this setting", str(error))
        self.save()

    def listen(self):
        """A second launch, or the uninstaller, talks to this copy."""
        self.server.settimeout(0.3)
        while not self.closing:
            try:
                connection, _ = self.server.accept()
                with connection:
                    connection.settimeout(1)
                    message = connection.recv(16)
                    if not self.closing:
                        self.request = message
                        connection.sendall(b"ok")
            except TimeoutError:
                pass
            except OSError:
                time.sleep(0.2)

    def update_clicked(self):
        if self.updater.ready:
            self.restart = True
            self.close()
        else:
            self.updater.wake.set()

    def reopen(self):
        """The person opened the app themselves: start from the list of games."""
        if self.closing:  # macOS can still call a window that has been closed
            return
        if self.state() == "withdrawn" and not self.runner.running:
            self.open_home()
        self.open_window()

    def open_window(self):
        if self.closing:
            return
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(500, lambda: self.attributes("-topmost", False))

    def hide(self):
        self.save()
        self.withdraw()

    def joined(self, game):
        """Select the game that was just opened, if it's in the list. Other games are left alone."""
        game_id, name = game
        if re.search(r"\bfisch\b", name, re.IGNORECASE):
            self.links[game_id] = FISCH
        elif re.search(r"grand piece online|\bgpo\b", name, re.IGNORECASE):
            self.links[game_id] = GPO
        elif re.search(r"fruit battlegrounds", name, re.IGNORECASE):
            self.links[game_id] = FRUIT
        elif re.search(r"funky friday", name, re.IGNORECASE):
            self.links[game_id] = FUNKY
        elif name in self.games:
            self.links[game_id] = name
        known = self.links.get(game_id)
        if known not in self.games:
            if self.runner.running and self.current in BUILT_IN:
                self.runner.stop()  # that macro is for another game
            if self.game_list.winfo_viewable():
                self.open_home()  # update which one says "Playing now"
            return
        if self.runner.running:
            if known == self.current:
                return  # rejoined or teleported inside the same game: carry on
            self.runner.stop()
            self.runner.thread.join(2)
        self.save()
        self.current = known
        self.show()
        self.save()
        if self.auto.get():
            self.open_window()

    def set_style(self):
        self.base = base = 13 if sys.platform == "darwin" else 10
        family = tkfont.nametofont("TkDefaultFont").actual("family")
        self.configure(bg=BACK)
        style = ttk.Style(self)
        style.theme_use("clam")  # the one built-in theme that takes colours on both systems
        style.configure(".", background=BACK, foreground=TEXT, font=(family, base), bordercolor=LINE,
                        lightcolor=BACK, darkcolor=BACK, troughcolor=BACK, focuscolor=ACCENT)
        style.configure("Card.TFrame", background=CARD)
        style.configure("Card.TLabel", background=CARD)
        style.configure("Muted.TLabel", foreground=MUTED, font=(family, base - 1))
        style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED, font=(family, base - 1))
        style.configure("Title.TLabel", font=(family, base + 7, "bold"))
        style.configure("Status.TLabel", background=CARD, foreground=MUTED)
        style.configure("Running.Status.TLabel", background=CARD, foreground=ACCENT)

        def button(name, back, hover, front, **options):
            style.configure(name, background=back, foreground=front, borderwidth=0, relief="flat",
                            lightcolor=back, darkcolor=back, bordercolor=back, **options)
            style.map(name, background=[("disabled", back), ("active", hover)],
                      lightcolor=[("active", hover)], darkcolor=[("active", hover)],
                      foreground=[("disabled", FAINT)], relief=[("pressed", "flat")])
        button("TButton", LINE, HOVER, TEXT, padding=(8, 6))
        button("Pick.TButton", FIELD, LINE, TEXT, padding=(10, 7), anchor="w")
        style.configure("Game.TLabel", background=CARD, font=(family, base + 4, "bold"))
        button("Link.TButton", CARD, CARD, ACCENT, padding=0, anchor="w")
        button("Start.TButton", ACCENT, "#ffa27c", BACK, padding=11, font=(family, base + 2, "bold"))
        button("Stop.TButton", LINE, HOVER, TEXT, padding=11, font=(family, base + 2, "bold"))
        style.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, insertcolor=TEXT, padding=6,
                        bordercolor=FIELD, lightcolor=FIELD, darkcolor=FIELD, selectbackground=HOVER,
                        selectforeground=TEXT)
        style.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", FIELD)],
                  darkcolor=[("focus", FIELD)], foreground=[("disabled", FAINT)],
                  fieldbackground=[("disabled", FIELD)])
        style.configure("TCheckbutton", indicatorbackground=FIELD, indicatorforeground=ACCENT,
                        upperbordercolor=HOVER, lowerbordercolor=HOVER)
        style.configure("Card.TCheckbutton", background=CARD)
        style.map("Card.TCheckbutton", background=[("active", CARD)],
                  indicatorbackground=[("active", LINE)])
        style.map("TCheckbutton", background=[("active", BACK)],
                  indicatorbackground=[("active", LINE)])
        style.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT, borderwidth=0,
                        bordercolor=CARD, lightcolor=CARD, darkcolor=CARD, rowheight=base * 2 + 6)
        style.configure("Home.Treeview", rowheight=base * 4, font=(family, base + 2))
        style.map("Treeview", background=[("selected", HOVER)], foreground=[("selected", TEXT)])
        style.configure("Vertical.TScrollbar", background=LINE, troughcolor=CARD, bordercolor=CARD,
                        lightcolor=LINE, darkcolor=LINE, arrowcolor=MUTED)
        style.map("Vertical.TScrollbar", background=[("disabled", CARD), ("active", HOVER)])

    # The first screen: every game, one click to open.
    def build_home(self):
        self.at_home = False
        self.home = panel = ttk.Frame(self, padding=(20, 16, 20, 14))
        head = ttk.Frame(panel)
        head.pack(fill="x", pady=(0, 4))
        ttk.Label(head, text="Roblox Macro Hub", style="Title.TLabel").pack(side="left")
        self.home_version = ttk.Label(head, style="Muted.TLabel")
        self.home_version.pack(side="right")
        self.home_note = ttk.Label(panel, style="Muted.TLabel")
        self.home_note.pack(anchor="w", pady=(0, 12))
        footer = ttk.Frame(panel)
        footer.pack(side="bottom", fill="x", pady=(12, 0))
        self.new_button = ttk.Button(footer, text="Add a game", command=self.new_game)
        self.new_button.pack(side="left")
        ttk.Button(footer, text="Quit", width=5, command=self.close).pack(side="right")
        self.home_update = ttk.Button(footer, command=self.update_clicked)
        self.home_update.pack(side="right", padx=(0, 6))
        self.active_box = tk.BooleanVar(value=self.stay_active)
        self.awake, self.next_nudge = False, 0.0
        ttk.Checkbutton(panel, text="Don't let Roblox disconnect me for idling", variable=self.active_box,
                        command=self.change_active).pack(side="bottom", anchor="w", pady=(12, 0))
        area = ttk.Frame(panel, style="Card.TFrame", padding=6)
        area.pack(fill="both", expand=True)
        self.game_list = ttk.Treeview(area, columns=("detail",), show="tree", selectmode="browse",
                                      style="Home.Treeview")
        self.game_list.column("#0", width=250)
        self.game_list.column("detail", width=170, anchor="e")
        bar = ttk.Scrollbar(area, command=self.game_list.yview)
        self.game_list.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.game_list.pack(side="left", fill="both", expand=True)
        self.game_list.tag_configure("playing", foreground=ACCENT)
        self.game_list.bind("<ButtonRelease-1>", lambda event: self.open_game(
            self.game_list.identify_row(event.y)))
        self.game_list.bind("<Motion>", lambda event: self.game_list.selection_set(
            self.game_list.identify_row(event.y) or ()))

    def change_active(self):
        self.save()
        if self.active_box.get() and not has_permission():
            messagebox.showwarning("Permission needed", (
                "In System Settings > Privacy & Security > Accessibility, turn on "
                "Roblox Macro Hub. Then quit and reopen this app."))

    def prevent_idling(self):
        """Jump once if nothing has been pressed for a while. Roblox has to be in front."""
        now = time.monotonic()
        wanted = self.active_box.get()
        awake = self.runner.running or (wanted and self.watcher.game is not None)
        if awake != self.awake:
            self.awake = awake
            keep_awake(awake)
        if not wanted or now < self.next_nudge:
            return
        self.next_nudge = now + 5
        if (now - self.runner.last_input < IDLE_AFTER and self.runner.last_input) or seconds_idle() < IDLE_AFTER:
            return
        if self.watcher.left or not roblox_in_front():
            return
        key_event("space", True)
        self.after(80, lambda: key_event("space", False))
        self.next_nudge = now + IDLE_AFTER
        if not self.runner.running:
            self.runner.status = f"Stopped. Jumped at {time.strftime('%H:%M')} so you stay connected"

    def open_home(self):
        self.save()
        self.close_chooser()
        self.home_note["text"] = "Click a game to open its macro."
        playing = self.links.get(self.watcher.game[0]) if self.watcher.game else None
        self.game_list.delete(*self.game_list.get_children())
        for index, name in enumerate(self.games):
            detail = ("Playing now" if name == playing else "Auto-moves" if name == FRUIT else
                      "Auto-play (solo)" if name == FUNKY else
                      "Auto-fishing" if name in BUILT_IN else "Your own steps")
            self.game_list.insert("", "end", iid=str(index), text=name, values=(detail,),
                                  tags=("playing",) if name == playing else ())
        self.at_home = True
        self.home.place(x=0, y=0, relwidth=1, relheight=1)
        self.home.lift()

    def open_game(self, row):
        if row:
            self.switch(self.game_list.item(row, "text"))

    # A searchable list that covers the window. Used for rods and enchantments.
    def build_chooser(self):
        self.chooser = panel = ttk.Frame(self, padding=(20, 16, 20, 14))
        top = ttk.Frame(panel)
        top.pack(fill="x", pady=(0, 10))
        self.chooser_title = ttk.Label(top, style="Title.TLabel")
        self.chooser_title.pack(side="left")
        ttk.Button(top, text="Back", width=6, command=self.close_chooser).pack(side="right")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self.fill_chooser())
        self.search_box = ttk.Entry(panel, textvariable=self.search)
        self.search_box.pack(fill="x")
        self.chooser_note = ttk.Label(panel, style="Muted.TLabel")
        self.chooser_note.pack(anchor="w", pady=8)
        area = ttk.Frame(panel, style="Card.TFrame", padding=6)
        area.pack(fill="both", expand=True)
        self.choices = ttk.Treeview(area, columns=("detail",), show="tree", selectmode="browse")
        self.choices.column("#0", width=230)
        self.choices.column("detail", width=190, anchor="e")
        bar = ttk.Scrollbar(area, command=self.choices.yview)
        self.choices.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.choices.pack(side="left", fill="both", expand=True)
        self.choices.tag_configure("current", foreground=ACCENT)
        self.choices.bind("<ButtonRelease-1>", lambda event: self.choose(self.choices.identify_row(event.y)))
        self.search_box.bind("<Return>", lambda _: self.choose(next(iter(self.choices.get_children()), "")))
        self.search_box.bind("<Escape>", lambda _: self.close_chooser())

    def open_chooser(self, title, items, current, done, free=False):
        """items: (name, detail) pairs. done(name) is called with the one picked. free: any name can be typed."""
        self.chooser_free = free
        self.chooser_items, self.chooser_current, self.chooser_done = items, current, done
        self.chooser_title["text"] = title
        self.search.set("")
        self.chooser.place(x=0, y=0, relwidth=1, relheight=1)
        self.chooser.lift()
        self.search_box.focus_set()

    def close_chooser(self):
        self.chooser.place_forget()

    def fill_chooser(self):
        words = self.search.get().lower().split()
        # A third part of an item is more text to search in, such as a song's mods.
        found = [item[:2] for item in self.chooser_items
                 if all(word in " ".join((item[0], *item[2:])).lower() for word in words)]
        typed = " ".join(self.search.get().split())
        if self.chooser_free and typed and typed.lower() not in [name.lower() for name, _ in found]:
            found.append((typed, "Search in the game"))
        self.choices.delete(*self.choices.get_children())
        for index, (name, detail) in enumerate(found):
            self.choices.insert("", "end", iid=str(index), text=name, values=(detail,),
                                tags=("current",) if name == self.chooser_current else ())
        self.chooser_note["text"] = ("Type a song or a mod to search." if self.chooser_free else
                                     f"{len(found)} shown. Type above to search." if found
                                     else "No match. Clear the search and pick \"Other\" if it's missing.")

    def choose(self, row):
        if row:
            name = self.choices.item(row, "text")
            self.close_chooser()
            self.chooser_done(name)

    def pick_fisch(self, key):
        def change(stats):
            parts = []
            if stats[0]:
                parts.append(f"Control {stats[0]:+g}")
            if stats[1]:
                parts.append(f"Resilience {stats[1]:+g}%")
            return ", ".join(parts)
        if key == "rod":
            title = "Choose your rod"
            items = [(name, f"Control {stats[0]:g}") for name, stats in RODS.items()]
        elif key == "enchant":
            title = "Enchantment"
            items = [(NONE, "")] + [(name, change(ENCHANTS[name])) for name in sorted(ENCHANTS)] + [
                (name, ", ".join(filter(None, (change(stats), "both slots"))))
                for name, stats in SOVEREIGN.items()]
        else:
            title = "Secondary enchantment"
            items = [(NONE, "")] + [(name, change(SECOND[name])) for name in sorted(SECOND)]

        def done(name):
            self.fields[key].set(name)
            self.fisch_changed(key)
        self.open_chooser(title, items + [(OTHER, "")], self.fields[key].get(), done)

    def show(self):
        self.close_chooser()
        self.home.place_forget()
        self.at_home = False
        self.game_label["text"] = self.current
        self.steps["state"] = "normal"
        self.steps.delete("1.0", "end")
        self.steps.insert("1.0", self.games[self.current])
        for panel in (self.steps_panel, self.fisch_panel, self.gpo_panel, self.fruit_panel,
                      self.funky_panel):
            panel.pack_forget()
        {FISCH: self.fisch_panel, GPO: self.gpo_panel, FRUIT: self.fruit_panel,
         FUNKY: self.funky_panel}.get(
            self.current, self.steps_panel).pack(fill="both", expand=True)

    def build_funky(self, parent):
        self.funky_panel = panel = ttk.Frame(parent, style="Card.TFrame", padding=14)
        panel.columnconfigure(1, weight=1)
        self.funky_buttons = {}
        for row, (key, label) in enumerate((("song", "Song"), ("level", "Difficulty"))):
            ttk.Label(panel, text=label, style="Card.TLabel").grid(row=row, column=0, sticky="w", padx=(0, 14))
            button = ttk.Button(panel, style="Pick.TButton", command=lambda key=key: self.pick_funky(key),
                                text=f"{self.funky[key]}  \u25be")
            button.grid(row=row, column=1, sticky="ew", pady=3)
            self.funky_buttons[key] = button
        self.funky_early = tk.StringVar(value=self.funky["early"])
        ttk.Label(panel, text="Press early (ms)", style="Card.TLabel").grid(row=2, column=0, sticky="w", padx=(0, 14))
        self.funky_entry = ttk.Entry(panel, width=8, justify="center", textvariable=self.funky_early)
        self.funky_entry.grid(row=2, column=1, sticky="w", pady=3)
        self.funky_auto = tk.StringVar(value=self.funky["auto"])
        ttk.Checkbutton(panel, text="Fix the timing by itself after every song", variable=self.funky_auto,
                        onvalue="yes", offvalue="no", style="Card.TCheckbutton").grid(
                            row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(panel, style="CardMuted.TLabel", justify="left", wraplength=420, text=(
            "\"The one I pick in the game\": start a solo song on a stage, on any difficulty, "
            "and it plays it, then waits for the next one.\n\n"
            "Any other song: it picks and repeats that song by itself.\n\n"
            "Solo mode and 4 key songs only, with SV charts and Modcharts off.\n\n"
            "Uses the keys A S W D, and arrows coming down in the middle of the screen.")).grid(
                row=4, column=0, columnspan=2, sticky="w", pady=(14, 0))

    def funky_settings(self):
        return {**self.funky, "early": self.funky_early.get(), "auto": self.funky_auto.get()}

    def pick_funky(self, key):
        def done(name):
            self.funky[key] = name
            self.funky_buttons[key]["text"] = f"{name}  \u25be"
            if key == "song" and name != ANY_SONG and name not in FUNKY_SONGS:
                recent = [song for song in self.funky["recent"].split("|") if song and song != name]
                self.funky["recent"] = "|".join([name.replace("|", " "), *recent][:15])
            self.save()
        if key == "level":
            self.open_chooser("Choose the difficulty", [(name, "") for name in FUNKY_LEVELS], self.funky[key], done)
            return
        items = [(ANY_SONG, ""), *((song, "Yours") for song in self.funky["recent"].split("|") if song),
                 *((song, mods[0] + (f" +{len(mods) - 1}" if mods[1:] else ""), " ".join(mods))
                   for song, mods in FUNKY_SONGS.items())]
        self.open_chooser("Choose a song", items, self.funky[key], done, free=True)

    def fruit_settings(self):
        return {"moves": self.fruit_moves.get(), "switch": self.fruit_switch.get()}

    def build_fruit(self, parent):
        self.fruit_panel = panel = ttk.Frame(parent, style="Card.TFrame", padding=14)
        panel.columnconfigure(1, weight=1)
        self.fruit_moves = tk.StringVar(value=self.fruit["moves"])
        ttk.Label(panel, text="Moves to use", style="Card.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 14))
        self.fruit_entry = ttk.Entry(panel, width=10, justify="center", textvariable=self.fruit_moves)
        self.fruit_entry.grid(row=0, column=1, sticky="w", pady=3)
        self.fruit_switch = tk.StringVar(value=self.fruit["switch"])
        ttk.Checkbutton(panel, text="Level all my fruits to 300", variable=self.fruit_switch,
                        onvalue="yes", offvalue="no", style="Card.TCheckbutton").grid(
                            row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(panel, style="CardMuted.TLabel", justify="left", wraplength=420, text=(
            "Works with any fruit. It reads each move's cooldown from the screen.\n\n"
            "\u2022  Clicks Play in the lobby\n"
            "\u2022  Walks out of the safe zone\n"
            "\u2022  Uses every move that's ready\n"
            "\u2022  Clicks Play again when you die\n"
            "\u2022  Levels your fruits to 300 in slot order, from slot 1\n\n"
            "Type the numbers of the moves you want. Leave out moves you haven't unlocked, or that "
            "carry you far away. Your moves can hit other players, and dying in a fight costs "
            "bounty, so a private server is safest.")).grid(row=2, column=0, columnspan=2, sticky="w", pady=(14, 0))

    def build_gpo(self, parent):
        self.gpo_panel = panel = ttk.Frame(parent, style="Card.TFrame", padding=14)
        panel.columnconfigure(1, weight=1)
        self.gpo_buttons = {}
        for row, (key, label) in enumerate((("rod", "Rod"), ("bait", "Bait"))):
            ttk.Label(panel, text=label, style="Card.TLabel").grid(row=row, column=0, sticky="w", padx=(0, 14))
            button = ttk.Button(panel, style="Pick.TButton", command=lambda key=key: self.pick_gpo(key),
                                text=f"{self.gpo[key]}  \u25be")
            button.grid(row=row, column=1, sticky="ew", pady=3)
            self.gpo_buttons[key] = button
        self.gpo_vars = {key: tk.StringVar(value=self.gpo[key]) for key in ("slot", "buy", "amount")}
        ttk.Label(panel, text="Rod slot", style="Card.TLabel").grid(row=2, column=0, sticky="w")
        slot = ttk.Entry(panel, width=5, justify="center", textvariable=self.gpo_vars["slot"])
        slot.grid(row=2, column=1, sticky="w", pady=3)
        ttk.Checkbutton(panel, text="Buy Common bait when I run out", variable=self.gpo_vars["buy"],
                        onvalue="yes", offvalue="no", style="Card.TCheckbutton").grid(
                            row=3, column=0, columnspan=2, sticky="w", pady=(12, 3))
        ttk.Label(panel, text="How many", style="Card.TLabel").grid(row=4, column=0, sticky="w")
        amount = ttk.Entry(panel, width=5, justify="center", textvariable=self.gpo_vars["amount"])
        amount.grid(row=4, column=1, sticky="w", pady=3)
        self.gpo_entries = [slot, amount]
        ttk.Label(panel, style="CardMuted.TLabel", justify="left", wraplength=420, text=(
            "Stand so the \"E  Common Fish Bait\" prompt shows and water fills the upper middle of the "
            "screen. Don't move the camera while it runs. Pick the bait you want to use in the game.")).grid(
                row=5, column=0, columnspan=2, sticky="w", pady=(14, 0))

    def gpo_settings(self):
        return {**self.gpo, **{key: value.get() for key, value in self.gpo_vars.items()}}

    def pick_gpo(self, key):
        def done(name):
            self.gpo[key] = name
            self.gpo_buttons[key]["text"] = f"{name}  \u25be"
            self.save()
        title, items = ("Choose your rod", GPO_RODS) if key == "rod" else ("Choose your bait", GPO_BAITS)
        self.open_chooser(title, [*items.items(), (OTHER, "")], self.gpo[key], done)

    def build_fisch(self, parent):
        self.fisch_panel = panel = ttk.Frame(parent, style="Card.TFrame", padding=14)
        panel.columnconfigure(1, weight=1)
        self.fields = {key: tk.StringVar(value=value) for key, value in self.fisch.items()}
        self.pick_buttons, self.fisch_entries = {}, []
        for row, (key, label) in enumerate((("rod", "Rod"), ("enchant", "Enchantment"),
                                            ("second", "Secondary"))):
            ttk.Label(panel, text=label, style="Card.TLabel").grid(row=row, column=0, sticky="w", padx=(0, 14))
            button = ttk.Button(panel, style="Pick.TButton", command=lambda key=key: self.pick_fisch(key))
            button.grid(row=row, column=1, sticky="ew", pady=3)
            self.pick_buttons[key] = button

        numbers = ttk.Frame(panel, style="Card.TFrame")
        numbers.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        for column, (key, label) in enumerate((("control", "Control"), ("resilience", "Resilience %"),
                                               ("cast", "Cast hold (s)"), ("nav", "UI Nav key"))):
            numbers.columnconfigure(column, weight=1, uniform="numbers")
            ttk.Label(numbers, text=label, style="CardMuted.TLabel").grid(row=0, column=column, sticky="w")
            entry = ttk.Entry(numbers, width=6, textvariable=self.fields[key])
            entry.grid(row=1, column=column, sticky="ew", padx=(0, 0 if column == 3 else 8), pady=(3, 0))
            self.fields[key].trace_add("write", lambda *_: self.show_bar_size())
            self.fisch_entries.append(entry)

        self.bar_label = ttk.Label(panel, style="CardMuted.TLabel")
        self.bar_label.grid(row=4, column=0, columnspan=2, sticky="w", pady=(14, 4))
        self.bar_picture = tk.Canvas(panel, height=20, bg=FIELD, highlightthickness=0)
        self.bar_picture.grid(row=5, column=0, columnspan=2, sticky="ew")
        self.bar_picture.bind("<Configure>", lambda _: self.show_bar_size())
        ttk.Button(panel, text="How to set up Fisch", style="Link.TButton",
                   command=self.fisch_help).grid(row=6, column=0, columnspan=2, sticky="w", pady=(12, 0))
        self.fisch_changed(None)

    def fisch_help(self):
        messagebox.showinfo("How to set up Fisch", (
            "1. In Roblox's settings, turn on UI Navigation Toggle. Use the same key here.\n"
            "2. Pick the rod and enchantments you really have. This doesn't change them in the game.\n"
            "3. If the game shows different Control or Resilience, type the game's numbers.\n"
            "4. Hold your rod and face open water.\n"
            "5. Press F6 (fn + F6 on most Macs), then click into Roblox.\n\n"
            "Reeling badly? Press F7 during a reel to save a test picture."))

    def fisch_settings(self):
        return {key: value.get() for key, value in self.fields.items()}

    def fisch_changed(self, key):
        rod = self.fields["rod"].get()
        if key == "rod" and rod in RODS:
            self.fields["control"].set(f"{RODS[rod][0]:g}")
            self.fields["resilience"].set(f"{RODS[rod][1]:.12g}")
        if self.fields["enchant"].get() in SOVEREIGN:
            self.fields["second"].set(NONE)  # sovereign enchantments use both slots
        for name, button in self.pick_buttons.items():
            button["text"] = f"{self.fields[name].get()}  \u25be"
        self.show_bar_size()

    def show_bar_size(self):
        """Draw the reel with the bar size to expect in the game."""
        if not hasattr(self, "bar_picture"):
            return
        picture = self.bar_picture
        picture.delete("all")
        try:
            size = FischMacro(self.fisch_settings()).width
        except (ValueError, KeyError) as error:
            self.bar_label["text"] = str(error)
            return
        self.bar_label["text"] = f"Reel bar size: about {size:.0%} of the reel"
        width, height = picture.winfo_width(), 20
        middle, half = width / 2, width * size / 2
        picture.create_rectangle(middle - half, 3, middle + half, height - 3, fill=TEXT, outline="")
        picture.create_rectangle(middle - 2, 0, middle + 2, height, fill=ACCENT, outline="")

    def test_picture(self):
        path = os.path.join(os.path.expanduser("~"), "RobloxMacroHub-test.png")
        try:
            if not roblox_in_front() or not roblox_area():
                self.runner.status = "Click into Roblox first, then press F7"
                return
            save_picture(path)
            self.runner.status = f"Saved {path}"
        except (OSError, AttributeError) as error:
            self.runner.status = f"Couldn't take the picture: {error}"

    def switch(self, name):
        self.save()
        self.current = name
        self.show()

    def new_game(self):
        name = (simpledialog.askstring("New game", "Game name:", parent=self) or "").strip()
        if not name:
            return
        self.save()
        self.games.setdefault(name, "")
        self.current = name
        self.show()

    def delete_game(self):
        name = self.current
        if name in BUILT_IN:
            messagebox.showinfo(name, f"{name} is built in, so it can't be deleted.")
            return
        if not messagebox.askyesno("Delete", f"Delete the steps for {name}?") or name not in self.games:
            return
        del self.games[name]
        self.links = {key: value for key, value in self.links.items() if value != name}
        self.current = next(iter(self.games))
        self.show()
        self.open_home()

    def toggle(self):
        if self.runner.running:
            self.runner.stop()
            return
        if self.at_home:
            self.home_note["text"] = "Click a game first, then press Start."
            return
        try:
            if self.current == GPO:
                job = GpoMacro(self.gpo_settings())
            elif self.current == FRUIT:
                job = FruitMacro(self.fruit_settings())
            elif self.current == FUNKY:
                job = FunkyMacro(self.funky_settings())
            elif self.current == FISCH:
                job = FischMacro(self.fisch_settings())
            else:
                job = parse_steps(self.steps.get("1.0", "end"))
            try:
                hours = float(self.hours.get())
                if not 0 <= hours <= 1000:
                    raise ValueError
            except ValueError:
                raise ValueError("Hours must be a number, like 8.") from None
        except ValueError as error:
            messagebox.showerror("Can't start", str(error))
            return
        if not has_permission():
            messagebox.showwarning("Permission needed", (
                "In System Settings > Privacy & Security > Accessibility, turn on "
                "Roblox Macro Hub. Then quit and reopen this app."))
            return
        if self.current in BUILT_IN and not can_see_screen():
            messagebox.showwarning("Permission needed", (
                "In System Settings > Privacy & Security > Screen Recording, turn on "
                "Roblox Macro Hub. Then quit and reopen this app."))
            return
        self.close_chooser()
        self.save()
        self.job = job
        self.runner.start(job, hours)

    def tick(self):
        try:
            self.update_all()
        finally:  # F6 must keep working whatever happens
            if not self.closing:
                self.after(50, self.tick)

    def update_all(self):
        request, self.request = self.request, None
        if request == b"quit":
            self.close()
            return
        if request:
            self.reopen()
        game = self.watcher.game
        if game != self.seen:
            self.seen = game
            if game:
                self.joined(game)
        for name, action in (("F6", self.toggle), ("F7", self.add_click)):
            down = hotkey_down(name)
            fresh = down and not self.pressed[name]
            self.pressed[name] = down
            if fresh:
                action()
        self.prevent_idling()
        tuned = getattr(self.job, "tuned", None)
        if tuned is not None:  # Funky Friday corrected its own timing
            self.job.tuned = None
            self.funky_early.set(str(tuned))
            self.save()
        running = self.runner.running
        if self.updater.ready and not running and self.state() == "withdrawn":
            self.restart = True  # nobody is using it, so update now
            self.close()
            return
        self.version_label["text"] = f"Version {VERSION}" + (
            f", {self.updater.message}" if self.updater.message else "")
        self.update_button["text"] = "Restart to update" if self.updater.ready else "Check for updates"
        self.home_version["text"] = self.version_label["text"]
        self.home_update["text"] = self.update_button["text"]
        usual = "disabled" if running else "normal"
        self.update_button["state"] = usual if self.updater.ready else "normal"
        self.status["text"] = self.runner.status
        self.status["style"] = "Running.Status.TLabel" if running else "Status.TLabel"
        self.start_button["text"] = "Stop  (F6)" if running else "Start  (F6)"
        self.start_button["style"] = "Stop.TButton" if running else "Start.TButton"
        self.steps["state"] = usual
        second = "disabled" if self.fields["enchant"].get() in SOVEREIGN else usual
        for widget in (self.picker, self.delete_button, *self.pick_buttons.values(),
                       *self.gpo_buttons.values(), *self.funky_buttons.values(), *self.gpo_entries, self.fruit_entry, self.funky_entry,
                       *self.fisch_entries):
            widget["state"] = second if widget is self.pick_buttons["second"] else usual
        level = self.funky_buttons["level"]
        if self.funky["song"] == ANY_SONG:  # it plays the arrows it sees, so any difficulty works
            level["text"], level["state"] = "The one I pick in the game", "disabled"
        else:
            level["text"] = f"{self.funky['level']}  \u25be"

    def add_click(self):
        if self.at_home:
            return
        if self.current in BUILT_IN:
            self.test_picture()
            return
        if self.runner.running:
            return
        text = self.steps.get("1.0", "end-1c")
        gap = "\n" if text and not text.endswith("\n") else ""
        self.steps.insert("end-1c", f"{gap}click {self.winfo_pointerx()} {self.winfo_pointery()}\n")
        self.steps.see("end")

    def close(self):
        if self.closing:  # macOS can ask twice
            return
        self.closing = True
        self.hidden = self.state() == "withdrawn"
        self.watcher.closing = self.updater.closing = True
        self.updater.wake.set()
        self.runner.stop()
        if self.runner.thread:
            self.runner.thread.join(1)
        key_event("space", False)
        if self.awake:
            keep_awake(False)
        self.save()
        self.destroy()


def claim_port():
    """Become the one running copy. None if another copy is open and took the message.

    A copy that is just closing doesn't answer, so wait for it and then take over.
    Nothing here may raise: the launcher would take that for a broken update.
    """
    for _ in range(40):
        server = socket.socket()
        try:
            if sys.platform != "win32":  # allow reopening straight after quitting
                server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind(("127.0.0.1", PORT))
            server.listen()
            return server
        except OSError:
            server.close()
        try:
            with socket.create_connection(("127.0.0.1", PORT), 1) as other:
                other.sendall(b"quit" if "--quit" in sys.argv else b"show")
                if other.recv(2) == b"ok":
                    return None
        except OSError:
            pass
        time.sleep(0.25)
    return None


def main():
    """Run the app. True if it should start again with a new version."""
    server = claim_port()
    if server is None:
        return False
    with server:
        if "--quit" in sys.argv:
            return False
        if "/AppTranslocation/" in LAUNCHER:
            tk.Tk().withdraw()
            messagebox.showinfo("Move the app first", (
                "Drag Roblox Macro Hub into your Applications folder, then open it from there."))
            return False
        app = App(server, hidden="--background" in sys.argv)
        # An error here would make the launcher throw this version away, so carry on instead.
        for _ in range(100):
            try:
                app.mainloop()
                break
            except Exception as error:
                if app.closing:
                    break
                if "application has been destroyed" in str(error):
                    continue  # macOS still talks to the window from before an update
                app.runner.status = f"Something went wrong: {error}"
        app.listener.join(5)
        if app.restart:
            sys.argv = sys.argv[:1] + (["--background"] if app.hidden else [])
        return app.restart


if __name__ == "__main__":
    main()
