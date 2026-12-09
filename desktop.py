import ctypes
from ctypes import wintypes
import math
import os
import socket
import sys
import threading
import time
import urllib.request

# Enable Windows DPI awareness before initializing pywebview so scaling (125%/150%) never shifts the HUD
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)  # PROCESS_SYSTEM_DPI_AWARE
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
os.chdir(BASE_DIR)

from PIL import Image, ImageDraw
from pynput import keyboard
import pystray
import uvicorn
import webview

try:
    import pyperclip
except ImportError:
    pyperclip = None

import server

HOST = "127.0.0.1"
PORT = 8000
APP_URL = f"http://{HOST}:{PORT}/"
SUMMON_URL = f"http://{HOST}:{PORT}/summon"
ICON_PATH = os.path.join(BASE_DIR, "great_sage.ico")
MUTEX_NAME = "Local\\GreatSageDesktopSingleInstanceMutex"
_SINGLE_INSTANCE_MUTEX = None

HUD_WIDTH = 680
HUD_HEIGHT = 460
EXPANDED_WIDTH = 1120
EXPANDED_HEIGHT = 760


def acquire_single_instance_lock() -> bool:
    """Acquire a named Windows mutex. Returns False if another instance is already running."""
    global _SINGLE_INSTANCE_MUTEX
    ERROR_ALREADY_EXISTS = 183
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [
            wintypes.LPVOID,
            wintypes.BOOL,
            wintypes.LPCWSTR,
        ]
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
        last_err = ctypes.get_last_error()
        if handle:
            _SINGLE_INSTANCE_MUTEX = handle
        if last_err == ERROR_ALREADY_EXISTS:
            return False
    except Exception:
        pass
    return True


def wake_existing_instance() -> None:
    """Ask the already-running Great Sage desktop instance to pop to the front."""
    try:
        with urllib.request.urlopen(SUMMON_URL, timeout=1.5):
            pass
    except Exception:
        pass


def is_port_listening(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.4):
            return True
    except OSError:
        return False


def start_backend_server() -> None:
    uvicorn.run(server.app, host=HOST, port=PORT, log_level="warning")


def wait_for_server(url: str, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=0.6) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.15)
    return False


def get_workarea_centered_bounds(
    target_w: int, target_h: int
) -> tuple[int, int, int, int]:
    """Return (x, y, w, h) clamped and centered within the usable desktop work area (excluding taskbar)."""
    SPI_GETWORKAREA = 0x0030
    rect = wintypes.RECT()
    try:
        ok = ctypes.windll.user32.SystemParametersInfoW(
            SPI_GETWORKAREA, 0, ctypes.byref(rect), 0
        )
        if not ok:
            raise OSError("SPI_GETWORKAREA failed")
        work_left, work_top = rect.left, rect.top
        work_w = max(320, rect.right - rect.left)
        work_h = max(320, rect.bottom - rect.top)
    except Exception:
        work_left, work_top, work_w, work_h = 0, 0, 1920, 1040

    w = max(320, min(target_w, work_w - 48))
    h = max(320, min(target_h, work_h - 48))
    x = work_left + (work_w - w) // 2
    y = work_top + (work_h - h) // 2
    return x, y, w, h


def create_tray_icon_image() -> Image.Image:
    """Generate a crisp 64x64 golden Great Sage magic-circle icon in memory."""
    size = 64
    cx = cy = size // 2
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Deep obsidian circular backdrop
    draw.ellipse((1, 1, size - 2, size - 2), fill=(7, 8, 15, 255))

    # Subtle golden core aura rings
    draw.ellipse((12, 12, size - 13, size - 13), fill=(212, 148, 28, 70))
    draw.ellipse((18, 18, size - 19, size - 19), fill=(245, 200, 76, 130))

    # Double golden outer rings
    draw.ellipse((4, 4, size - 5, size - 5), outline=(245, 200, 76, 255), width=3)
    draw.ellipse((10, 10, size - 11, size - 11), outline=(212, 148, 28, 235), width=2)

    # 8 perimeter rune tick marks
    for i in range(8):
        angle = math.radians(i * 45)
        x1 = cx + math.cos(angle) * 20
        y1 = cy + math.sin(angle) * 20
        x2 = cx + math.cos(angle) * 26
        y2 = cy + math.sin(angle) * 26
        draw.line((x1, y1, x2, y2), fill=(245, 200, 76, 255), width=2)

    # Sharp 4-point primary starburst + diagonal 4-point secondary flare
    primary_star = [
        (cx, 12),
        (cx + 3, cy - 3),
        (size - 12, cy),
        (cx + 3, cy + 3),
        (cx, size - 12),
        (cx - 3, cy + 3),
        (12, cy),
        (cx - 3, cy - 3),
    ]
    secondary_star = [
        (20, 20),
        (cx, cy - 3),
        (size - 20, 20),
        (cx + 3, cy),
        (size - 20, size - 20),
        (cx, cy + 3),
        (20, size - 20),
        (cx - 3, cy),
    ]
    draw.polygon(secondary_star, fill=(245, 200, 76, 220))
    draw.polygon(primary_star, fill=(255, 248, 214, 255))
    draw.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill=(255, 255, 255, 255))

    return img


def load_tray_icon_image() -> Image.Image:
    """Load great_sage.ico for the system tray, falling back to the in-memory emblem."""
    if os.path.exists(ICON_PATH):
        try:
            with Image.open(ICON_PATH) as ico_img:
                return ico_img.convert("RGBA").copy()
        except Exception:
            pass
    return create_tray_icon_image()


def apply_window_icon(window_title: str = "Great Sage") -> None:
    """Apply great_sage.ico to the native Windows title bar and taskbar via Win32 WM_SETICON."""
    if not os.path.exists(ICON_PATH):
        return
    try:
        user32 = ctypes.windll.user32
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x0010
        WM_SETICON = 0x0080
        ICON_SMALL = 0
        ICON_BIG = 1

        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.FindWindowW.restype = wintypes.HWND
        user32.LoadImageW.argtypes = [
            wintypes.HINSTANCE,
            wintypes.LPCWSTR,
            wintypes.UINT,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.SendMessageW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.SendMessageW.restype = ctypes.c_ssize_t

        hwnd = None
        for _ in range(15):
            hwnd = user32.FindWindowW(None, window_title)
            if hwnd:
                break
            time.sleep(0.1)
        if not hwnd:
            return

        hicon_small = user32.LoadImageW(
            None, ICON_PATH, IMAGE_ICON, 32, 32, LR_LOADFROMFILE
        )
        hicon_big = user32.LoadImageW(
            None, ICON_PATH, IMAGE_ICON, 64, 64, LR_LOADFROMFILE
        )
        if hicon_small:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, hicon_small)
        if hicon_big:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, hicon_big)
    except Exception:
        pass


def capture_highlighted_text_to_server() -> None:
    """
    Thought Acceleration: briefly send Ctrl+C to the currently focused app before
    summoning the HUD, store newly copied text in server.CAPTURED_CONTEXT (capped at 6000 chars),
    and restore the user's original clipboard content.
    """
    if pyperclip is None:
        return
    try:
        prev_clip = pyperclip.paste()
    except Exception:
        prev_clip = ""

    try:
        user32 = ctypes.windll.user32
        VK_CONTROL = 0x11
        VK_MENU = 0x12  # Alt
        VK_C = 0x43
        VK_G = 0x47
        KEYEVENTF_KEYUP = 0x0002

        # Release Alt + G from the Ctrl+Alt+G hotkey so Ctrl+C registers cleanly
        user32.keybd_event(VK_G, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)

        # Send Ctrl + C
        user32.keybd_event(VK_CONTROL, 0, 0, 0)
        user32.keybd_event(VK_C, 0, 0, 0)
        user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
        user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)

        time.sleep(0.08)
        new_clip = pyperclip.paste()
        if (
            isinstance(new_clip, str)
            and new_clip.strip()
            and new_clip.strip() != (prev_clip or "").strip()
        ):
            server.set_captured_context(new_clip[:6000])
            # Restore user's original clipboard cleanly
            try:
                pyperclip.copy(prev_clip if isinstance(prev_clip, str) else "")
            except Exception:
                pass
    except Exception:
        pass


def main() -> None:
    if not acquire_single_instance_lock():
        wake_existing_instance()
        sys.exit(0)

    if not is_port_listening(HOST, PORT):
        server_thread = threading.Thread(target=start_backend_server, daemon=True)
        server_thread.start()
        wait_for_server(APP_URL, timeout=10.0)

    state_lock = threading.Lock()
    state = {"visible": True, "expanded": False, "quitting": False}
    tray_ref: dict[str, object] = {"icon": None, "hotkeys": None}
    window_ref: dict[str, object] = {"window": None}

    def position_and_show(expanded: bool) -> None:
        win = window_ref["window"]
        if win is None:
            return
        target_w, target_h = (
            (EXPANDED_WIDTH, EXPANDED_HEIGHT) if expanded else (HUD_WIDTH, HUD_HEIGHT)
        )
        x, y, w, h = get_workarea_centered_bounds(target_w, target_h)
        try:
            win.restore()
        except Exception:
            pass
        try:
            win.resize(w, h)
            win.move(x, y)
        except Exception:
            pass
        try:
            win.on_top = not expanded
        except Exception:
            pass
        try:
            win.show()
        except Exception:
            pass
        try:
            label = "Compact" if expanded else "Expand"
            win.evaluate_js(
                f"const b = document.getElementById('expandToggle'); if (b) b.textContent = '{label}';"
                "if (window.refreshCapturedContext) window.refreshCapturedContext();"
                "const el = document.getElementById('userInput'); if (el) el.focus();"
            )
        except Exception:
            pass

    def summon_hud() -> None:
        with state_lock:
            state["visible"] = True
            state["expanded"] = False
        position_and_show(expanded=False)

    def restore_current_hud() -> None:
        with state_lock:
            state["visible"] = True
            expanded = state["expanded"]
        position_and_show(expanded=expanded)

    def hide_window() -> None:
        win = window_ref["window"]
        with state_lock:
            state["visible"] = False
        if win is not None:
            try:
                win.hide()
            except Exception:
                pass

    def toggle_window() -> None:
        with state_lock:
            currently_visible = state["visible"]
        if currently_visible:
            hide_window()
        else:
            capture_highlighted_text_to_server()
            summon_hud()

    class DesktopApi:
        def toggle_expand(self) -> dict[str, bool]:
            with state_lock:
                state["expanded"] = not state["expanded"]
                expanded = state["expanded"]
                state["visible"] = True
            position_and_show(expanded=expanded)
            return {"expanded": expanded}

    init_x, init_y, init_w, init_h = get_workarea_centered_bounds(HUD_WIDTH, HUD_HEIGHT)
    window = webview.create_window(
        "Great Sage",
        APP_URL,
        width=init_w,
        height=init_h,
        x=init_x,
        y=init_y,
        min_size=(540, 400),
        on_top=True,
        background_color="#07080f",
        js_api=DesktopApi(),
    )
    window_ref["window"] = window

    def on_closing() -> bool:
        with state_lock:
            if state["quitting"]:
                return True
        hide_window()
        return False

    def quit_app(icon=None, item=None) -> None:
        with state_lock:
            state["quitting"] = True
        hk = tray_ref.get("hotkeys")
        if hk is not None:
            try:
                hk.stop()
            except Exception:
                pass
        ti = icon or tray_ref.get("icon")
        if ti is not None:
            try:
                ti.stop()
            except Exception:
                pass
        os._exit(0)

    # Wire Live Screen Appraisal & single-instance summon hooks
    server.BEFORE_SCREEN_CAPTURE = hide_window
    server.AFTER_SCREEN_CAPTURE = restore_current_hud
    server.SUMMON_WINDOW_CALLBACK = summon_hud

    # Intercept window close button to minimize quietly to system tray
    window.events.closing += on_closing
    window.events.shown += lambda: threading.Thread(
        target=apply_window_icon, daemon=True
    ).start()

    # Start system tray icon in background daemon thread
    tray_menu = pystray.Menu(
        pystray.MenuItem(
            "Summon Great Sage (Ctrl+Alt+G)",
            lambda icon, item: summon_hud(),
            default=True,
        ),
        pystray.MenuItem(
            "Hide to Tray",
            lambda icon, item: hide_window(),
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit Great Sage", quit_app),
    )
    tray_icon = pystray.Icon(
        "GreatSage",
        load_tray_icon_image(),
        "Great Sage",
        tray_menu,
    )
    tray_ref["icon"] = tray_icon
    threading.Thread(target=tray_icon.run, daemon=True).start()

    # Start global Ctrl + Alt + G summon hotkey listener in background daemon thread
    def run_hotkeys() -> None:
        try:
            hotkeys = keyboard.GlobalHotKeys(
                {
                    "<ctrl>+<alt>+g": lambda: threading.Thread(
                        target=toggle_window, daemon=True
                    ).start()
                }
            )
            tray_ref["hotkeys"] = hotkeys
            hotkeys.start()
        except Exception:
            pass

    threading.Thread(target=run_hotkeys, daemon=True).start()

    webview.start()
    quit_app()


if __name__ == "__main__":
    main()
