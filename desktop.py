import ctypes
from ctypes import wintypes
import io
import json
import math
import os
import queue
import socket
import sys
import threading
import time
import urllib.request
import wave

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
import httpx
import pystray
import uvicorn
import webview

try:
    import pyperclip
except ImportError:
    pyperclip = None

try:
    import numpy as np
    import sounddevice as sd
    import vosk

    vosk.SetLogLevel(-1)
except ImportError:
    np = None
    sd = None
    vosk = None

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
        user32.SendMessageTimeoutW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
            wintypes.UINT,
            wintypes.UINT,
            ctypes.POINTER(ctypes.c_ssize_t),
        ]
        user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
        SMTO_ABORTIFHUNG = 0x0002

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
        res_ptr = ctypes.c_ssize_t(0)
        if hicon_small:
            user32.SendMessageTimeoutW(
                hwnd, WM_SETICON, ICON_SMALL, hicon_small, SMTO_ABORTIFHUNG, 250, ctypes.byref(res_ptr)
            )
        if hicon_big:
            user32.SendMessageTimeoutW(
                hwnd, WM_SETICON, ICON_BIG, hicon_big, SMTO_ABORTIFHUNG, 250, ctypes.byref(res_ptr)
            )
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


class ChantAnnulmentController:
    """
    Phase 3: Toggleable hands-free custom wake-word listener using Vosk + sounddevice.
    Listens at the microphone's native default sample rate (~100ms chunks), resamples to 16kHz
    via numpy.interp, and matches custom anime wake phrases with clean mic hand-off to WebView2.
    """

    WAKE_PHRASES = ("great sage", "hey sage", "raphael", "wisdom king")
    GRAMMAR = json.dumps(["great sage", "hey sage", "raphael", "wisdom king", "[unk]"])
    TARGET_RATE = 16000
    COOLDOWN_SECONDS = 3.5

    def __init__(self, on_wake_callback):
        self._on_wake = on_wake_callback
        self._lock = threading.Lock()
        self._listen_lock = threading.Lock()
        self._model = None
        self._enabled = False
        self._mic_busy = False
        self._available = vosk is not None and sd is not None and np is not None
        self._stop_event = threading.Event()
        self._thread = None
        self._last_trigger = 0.0
        self._post_busy_cooldown_until = 0.0

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    @property
    def available(self) -> bool:
        with self._lock:
            return self._available

    def _ensure_model(self) -> bool:
        if self._model is not None:
            return True
        if vosk is None or sd is None or np is None:
            self._available = False
            return False
        try:
            self._model = vosk.Model(lang="en-us")
            self._available = True
            return True
        except Exception as exc:
            print(
                f"[Great Sage] Chant Annulment Vosk model unavailable ({type(exc).__name__}): {exc}"
            )
            self._available = False
            return False

    @staticmethod
    def _resample_to_16k_array(samples: "np.ndarray", src_rate: int) -> "np.ndarray":
        if src_rate == 16000 or len(samples) == 0:
            return samples.astype(np.int16, copy=False)
        out_len = max(1, int(round(len(samples) * 16000 / src_rate)))
        x_old = np.linspace(0.0, 1.0, len(samples), endpoint=False)
        x_new = np.linspace(0.0, 1.0, out_len, endpoint=False)
        resampled = np.interp(x_new, x_old, samples.astype(np.float32))
        return np.clip(resampled, -32768, 32767).astype(np.int16)

    @classmethod
    def _resample_to_16k(cls, samples: "np.ndarray", src_rate: int) -> bytes:
        return cls._resample_to_16k_array(samples, src_rate).tobytes()

    def _get_native_input_rate(self) -> int:
        try:
            dev = sd.query_devices(kind="input")
            rate = int(round(float(dev.get("default_samplerate", 16000))))
            if 8000 <= rate <= 192000:
                return rate
        except Exception:
            pass
        return 16000

    def _match_wake_phrase(self, text: str) -> str | None:
        cleaned = " ".join((text or "").strip().lower().split())
        if not cleaned:
            return None
        if cleaned == "raphael":
            return "raphael"
        for phrase in ("great sage", "hey sage", "wisdom king"):
            if cleaned == phrase or f" {phrase} " in f" {cleaned} ":
                return phrase
        return None

    def _listen_loop(self) -> None:
        if not self._ensure_model():
            with self._lock:
                self._enabled = False
            return

        src_rate = self._get_native_input_rate()
        blocksize = max(512, int(round(src_rate * 0.1)))  # ~100ms chunks
        audio_queue: queue.Queue = queue.Queue(maxsize=24)

        try:
            recognizer = vosk.KaldiRecognizer(self._model, self.TARGET_RATE, self.GRAMMAR)
        except Exception as exc:
            print(
                f"[Great Sage] Vosk recognizer init error ({type(exc).__name__}): {exc}"
            )
            with self._lock:
                self._enabled = False
            return

        def audio_callback(indata, frames, _time_info, _status):
            if self._stop_event.is_set() or frames <= 0:
                return
            try:
                audio_queue.put_nowait(indata[:, 0].copy())
            except queue.Full:
                pass

        triggered = False
        needs_reset_after_cooldown = True
        try:
            with sd.InputStream(
                samplerate=src_rate,
                channels=1,
                dtype="int16",
                blocksize=blocksize,
                callback=audio_callback,
            ):
                while not self._stop_event.is_set():
                    try:
                        raw_chunk = audio_queue.get(timeout=0.15)
                    except queue.Empty:
                        continue

                    now = time.monotonic()
                    if now < self._post_busy_cooldown_until:
                        needs_reset_after_cooldown = True
                        continue
                    if needs_reset_after_cooldown:
                        recognizer.Reset()
                        needs_reset_after_cooldown = False

                    pcm_bytes = self._resample_to_16k(raw_chunk, src_rate)
                    if not recognizer.AcceptWaveform(pcm_bytes):
                        continue

                    heard = json.loads(recognizer.Result()).get("text", "")
                    matched = self._match_wake_phrase(heard)
                    if matched:
                        if (now - self._last_trigger) >= self.COOLDOWN_SECONDS:
                            self._last_trigger = now
                            recognizer.Reset()
                            print(
                                f"[Great Sage] Chant Annulment triggered: '{matched}'"
                            )
                            with self._lock:
                                self._mic_busy = True
                                self._stop_event.set()
                            triggered = True
                            break
        except Exception as exc:
            print(
                f"[Great Sage] Chant Annulment audio stream error ({type(exc).__name__}): {exc}"
            )
            with self._lock:
                self._enabled = False
            return

        # Stream is now closed and mic is completely free for Edge WebView2
        if triggered:
            threading.Thread(target=self._on_wake, daemon=True).start()

    def _spawn_listener_locked(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._listen_loop, daemon=True)
        self._thread.start()

    def _stop_listener_thread(self) -> None:
        with self._lock:
            self._stop_event.set()
            t = self._thread
            self._thread = None
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=1.2)

    def start(self) -> bool:
        with self._lock:
            if vosk is None or sd is None or np is None:
                return False
            self._enabled = True
            if not self._mic_busy:
                self._spawn_listener_locked()
            return True

    def stop(self) -> None:
        with self._lock:
            self._enabled = False
        self._stop_listener_thread()

    def set_mic_busy(self, active: bool) -> None:
        """Pause and close the sounddevice stream while thinking/speaking/recording."""
        if active:
            with self._lock:
                self._mic_busy = True
            self._stop_listener_thread()
        else:
            with self._lock:
                self._mic_busy = False
                self._post_busy_cooldown_until = time.monotonic() + 1.2
                should_resume = self._enabled and (
                    vosk is not None and sd is not None and np is not None
                )
                if should_resume:
                    self._spawn_listener_locked()

    def _encode_wav_bytes(self, pcm_16k_bytes: bytes) -> bytes:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)  # int16
            wf.setframerate(self.TARGET_RATE)
            wf.writeframes(pcm_16k_bytes)
        return buf.getvalue()

    def _transcribe_groq_whisper(self, wav_bytes: bytes) -> str | None:
        groq_key = os.getenv("GROQ_API_KEY", "").strip()
        if not groq_key:
            return None
        try:
            res = httpx.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {groq_key}"},
                files={"file": ("voice.wav", wav_bytes, "audio/wav")},
                data={"model": "whisper-large-v3-turbo", "language": "en"},
                timeout=6.0,
            )
            if res.status_code == 200:
                text = str(res.json().get("text", "")).strip()
                if text:
                    return text
        except Exception as exc:
            print(
                f"[Great Sage] Groq Whisper fallback ({type(exc).__name__}); using offline Vosk."
            )
        return None

    def _transcribe_vosk_offline(self, pcm_16k_bytes: bytes) -> str:
        if not self._ensure_model():
            return ""
        try:
            rec = vosk.KaldiRecognizer(self._model, self.TARGET_RATE)
            step = 4000
            for offset in range(0, len(pcm_16k_bytes), step):
                rec.AcceptWaveform(pcm_16k_bytes[offset : offset + step])
            return str(json.loads(rec.FinalResult()).get("text", "")).strip()
        except Exception as exc:
            print(f"[Great Sage] Offline Vosk transcription error ({type(exc).__name__}): {exc}")
            return ""

    def record_and_transcribe(
        self, max_seconds: float = 15.0, silence_duration: float = 1.25
    ) -> dict[str, str]:
        """
        Record speech from the native microphone with ambient noise calibration and
        auto-stop on silence, then transcribe via Groq Whisper (with offline Vosk fallback).
        """
        if sd is None or np is None:
            return {"text": "", "reason": "audio_unavailable"}
        if not self._listen_lock.acquire(blocking=False):
            return {"text": "", "reason": "busy"}

        try:
            self.set_mic_busy(True)
            time.sleep(0.08)

            src_rate = self._get_native_input_rate()
            blocksize = max(512, int(round(src_rate * 0.1)))  # ~100ms chunks
            rec_queue: queue.Queue = queue.Queue(maxsize=64)

            def rec_callback(indata, frames, _time_info, _status):
                if frames <= 0:
                    return
                try:
                    rec_queue.put_nowait(indata[:, 0].copy())
                except queue.Full:
                    pass

            calib_rms: list[float] = []
            noise_floor = 120.0
            pre_roll: list[bytes] = []
            pcm_chunks: list[bytes] = []
            speech_started = False
            silence_elapsed = 0.0
            total_elapsed = 0.0

            try:
                with sd.InputStream(
                    samplerate=src_rate,
                    channels=1,
                    dtype="int16",
                    blocksize=blocksize,
                    callback=rec_callback,
                ):
                    while total_elapsed < max_seconds:
                        try:
                            raw_chunk = rec_queue.get(timeout=0.3)
                        except queue.Empty:
                            total_elapsed += 0.3
                            if not speech_started and total_elapsed >= 5.0:
                                return {"text": "", "reason": "no_speech"}
                            continue

                        frame_dur = len(raw_chunk) / float(src_rate)
                        total_elapsed += frame_dur

                        arr_16k = self._resample_to_16k_array(raw_chunk, src_rate)
                        chunk_bytes = arr_16k.tobytes()
                        rms = (
                            float(np.sqrt(np.mean(arr_16k.astype(np.float32) ** 2)))
                            if len(arr_16k)
                            else 0.0
                        )

                        if total_elapsed <= 0.25:
                            calib_rms.append(rms)
                            noise_floor = float(np.median(calib_rms))
                            pre_roll.append(chunk_bytes)
                            if len(pre_roll) > 3:
                                pre_roll.pop(0)
                            continue

                        threshold = max(320.0, noise_floor * 2.2)

                        if not speech_started:
                            pre_roll.append(chunk_bytes)
                            if len(pre_roll) > 3:
                                pre_roll.pop(0)
                            if rms > threshold:
                                speech_started = True
                                pcm_chunks.extend(pre_roll)
                                pre_roll.clear()
                                silence_elapsed = 0.0
                            elif total_elapsed >= 5.0:
                                return {"text": "", "reason": "no_speech"}
                        else:
                            pcm_chunks.append(chunk_bytes)
                            if rms <= threshold * 0.85:
                                silence_elapsed += frame_dur
                                if silence_elapsed >= silence_duration:
                                    break
                            else:
                                silence_elapsed = 0.0
            except Exception as exc:
                print(
                    f"[Great Sage] Voice capture error ({type(exc).__name__}): {exc}"
                )
                return {"text": "", "reason": "audio_error"}

            if not speech_started or not pcm_chunks:
                return {"text": "", "reason": "no_speech"}

            pcm_16k_bytes = b"".join(pcm_chunks)
            wav_bytes = self._encode_wav_bytes(pcm_16k_bytes)

            transcript = self._transcribe_groq_whisper(wav_bytes)
            engine = "Groq Whisper"
            if not transcript:
                transcript = self._transcribe_vosk_offline(pcm_16k_bytes)
                engine = "Vosk Offline"

            clean = (transcript or "").strip()
            if clean:
                print(f"[Great Sage] Voice Input ({engine}): {clean}")
                return {"text": clean}
            return {"text": "", "reason": "no_speech"}
        finally:
            self._listen_lock.release()
            self.set_mic_busy(False)

    def set_enabled(self, desired: bool | None = None) -> dict[str, bool]:
        if desired is None:
            desired = not self.enabled
        avail = vosk is not None and sd is not None and np is not None
        if desired:
            ok = self.start()
            return {"enabled": ok, "available": avail}
        self.stop()
        return {"enabled": False, "available": avail}


def main() -> None:
    if not acquire_single_instance_lock():
        wake_existing_instance()
        sys.exit(0)

    if not is_port_listening(HOST, PORT):
        server_thread = threading.Thread(target=start_backend_server, daemon=True)
        server_thread.start()
        wait_for_server(APP_URL, timeout=10.0)

    state_lock = threading.Lock()
    ui_op_lock = threading.Lock()
    state = {"visible": True, "expanded": False, "quitting": False}
    tray_ref: dict[str, object] = {"icon": None, "hotkeys": None}
    window_ref: dict[str, object] = {"window": None}

    def is_window_usable() -> bool:
        with state_lock:
            quitting = state["quitting"]
        return (not quitting) and (window_ref["window"] is not None)

    def safe_evaluate_js(script: str, delay: float = 0.0) -> None:
        """Run window.evaluate_js asynchronously on a daemon thread only when the window is visible and alive."""
        def _runner() -> None:
            if delay > 0:
                time.sleep(delay)
            with state_lock:
                if state["quitting"] or not state["visible"]:
                    return
            win = window_ref["window"]
            if win is None:
                return
            try:
                win.evaluate_js(script)
            except Exception:
                pass

        threading.Thread(target=_runner, daemon=True).start()

    def position_and_show(expanded: bool, sync_js: bool = True) -> None:
        if not is_window_usable():
            return
        win = window_ref["window"]
        if win is None:
            return
        target_w, target_h = (
            (EXPANDED_WIDTH, EXPANDED_HEIGHT) if expanded else (HUD_WIDTH, HUD_HEIGHT)
        )
        x, y, w, h = get_workarea_centered_bounds(target_w, target_h)
        with ui_op_lock:
            if not is_window_usable():
                return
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

        if sync_js:
            label = "Compact" if expanded else "Expand"
            safe_evaluate_js(
                f"const b = document.getElementById('expandToggle'); if (b) b.textContent = '{label}';"
                "if (window.refreshCapturedContext) window.refreshCapturedContext();"
                "const el = document.getElementById('userInput'); if (el) el.focus();"
            )

    def summon_hud() -> None:
        if not is_window_usable():
            return
        with state_lock:
            state["visible"] = True
            state["expanded"] = False
        position_and_show(expanded=False, sync_js=True)

    def summon_hud_async() -> None:
        threading.Thread(target=summon_hud, daemon=True).start()

    def restore_current_hud() -> None:
        if not is_window_usable():
            return
        with state_lock:
            state["visible"] = True
            expanded = state["expanded"]
        position_and_show(expanded=expanded, sync_js=True)

    def hide_window() -> None:
        win = window_ref["window"]
        with state_lock:
            state["visible"] = False
            quitting = state["quitting"]
        if win is not None and not quitting:
            with ui_op_lock:
                try:
                    win.hide()
                except Exception:
                    pass

    def hide_window_async() -> None:
        threading.Thread(target=hide_window, daemon=True).start()

    def toggle_window() -> None:
        if not is_window_usable():
            return
        with state_lock:
            currently_visible = state["visible"]
        if currently_visible:
            hide_window()
        else:
            capture_highlighted_text_to_server()
            summon_hud()

    class DesktopApi:
        def toggle_expand(self) -> dict[str, bool]:
            # Never block or call evaluate_js synchronously inside a pywebview JS API callback
            with state_lock:
                state["expanded"] = not state["expanded"]
                expanded = state["expanded"]
                state["visible"] = True
            threading.Thread(
                target=position_and_show,
                kwargs={"expanded": expanded, "sync_js": False},
                daemon=True,
            ).start()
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
            state["visible"] = False
        hide_window_async()
        return False

    def quit_app(icon=None, item=None) -> None:
        with state_lock:
            state["quitting"] = True
            state["visible"] = False
        window_ref["window"] = None
        chant = tray_ref.get("chant")
        if chant is not None:
            try:
                chant.stop()
            except Exception:
                pass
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

    def send_tray_notification(title: str, message: str) -> None:
        def _notify() -> None:
            ti = tray_ref.get("icon")
            if ti is not None:
                try:
                    ti.notify(message, title)
                except Exception:
                    pass

        threading.Thread(target=_notify, daemon=True).start()

    def on_wake_word_detected() -> None:
        # Only summon if user explicitly enabled Chant Annulment wake-word mode
        if not chant_controller.enabled or not is_window_usable():
            return
        summon_hud()
        safe_evaluate_js(
            "if (window.triggerChantAnnulment) window.triggerChantAnnulment();",
            delay=0.18,
        )

    chant_controller = ChantAnnulmentController(on_wake_word_detected)
    tray_ref["chant"] = chant_controller

    def toggle_chant_from_backend(desired=None):
        res = chant_controller.set_enabled(desired)
        ti = tray_ref.get("icon")
        if ti is not None:
            try:
                ti.update_menu()
            except Exception:
                pass
        return res

    # Wire Live Screen Appraisal, single-instance summon, desktop toast, and Chant Annulment hooks
    server.BEFORE_SCREEN_CAPTURE = hide_window
    server.AFTER_SCREEN_CAPTURE = restore_current_hud
    server.SUMMON_WINDOW_CALLBACK = summon_hud_async
    server.NOTIFY_CALLBACK = send_tray_notification
    server.CHANT_TOGGLE_CALLBACK = toggle_chant_from_backend
    server.CHANT_MIC_STATE_CALLBACK = chant_controller.set_mic_busy
    server.LISTEN_CALLBACK = chant_controller.record_and_transcribe

    # Intercept window close button to minimize quietly to system tray
    window.events.closing += on_closing
    window.events.shown += lambda: threading.Thread(
        target=apply_window_icon, daemon=True
    ).start()

    # Keep background Vosk wake-word listener OFF by default so speaker audio (e.g. YouTube)
    # never triggers false pop-ups or unwanted listening; user can opt in via Tray or /chant on.

    # Start system tray icon in background daemon thread (all callbacks offloaded to daemon threads)
    tray_menu = pystray.Menu(
        pystray.MenuItem(
            "Summon Great Sage (Ctrl+Alt+G)",
            lambda icon, item: summon_hud_async(),
            default=True,
        ),
        pystray.MenuItem(
            "Hide to Tray",
            lambda icon, item: hide_window_async(),
        ),
        pystray.MenuItem(
            lambda item: f"Chant Annulment: {'ON' if chant_controller.enabled else 'OFF'}",
            lambda icon, item: threading.Thread(
                target=toggle_chant_from_backend, args=(None,), daemon=True
            ).start(),
            checked=lambda item: chant_controller.enabled,
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            "Quit Great Sage",
            lambda icon, item: threading.Thread(
                target=quit_app, args=(icon, item), daemon=True
            ).start(),
        ),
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
