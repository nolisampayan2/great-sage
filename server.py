import asyncio
import base64
from contextlib import asynccontextmanager
import ctypes
from ctypes import wintypes
from datetime import date, datetime, timedelta
from email.parser import BytesParser
from email.policy import default as email_default_policy
import hashlib
import html
import io
import json
import os
import re
import socket
import subprocess
import sys
import time
import traceback
from typing import Any, Optional
import urllib.error
from urllib.parse import quote, unquote, urlparse
import urllib.request
import webbrowser

from ddgs import DDGS
import edge_tts
import httpx
import psutil
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from pypdf import PdfReader

try:
    from PIL import Image, ImageGrab
except ImportError:
    Image = None
    ImageGrab = None

try:
    import comtypes
    from pycaw.pycaw import AudioUtilities
except ImportError:
    comtypes = None
    AudioUtilities = None

try:
    import pyperclip
except ImportError:
    pyperclip = None

load_dotenv()

IS_VERCEL = os.getenv("VERCEL") == "1"

PROVIDERS = [
    {
        "name": "Groq",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "model": "openai/gpt-oss-20b",
        "api_key": os.getenv("GROQ_API_KEY", "").strip(),
        "extra_headers": {},
        "supports_vision": False,
    },
    {
        "name": "Google AI Studio",
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "model": "gemini-3.5-flash-lite",
        "api_key": os.getenv("GEMINI_API_KEY", "").strip(),
        "extra_headers": {},
        "supports_vision": True,
    },
    {
        "name": "OpenRouter",
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "model": "openrouter/free",
        "api_key": os.getenv("OPENROUTER_API_KEY", "").strip(),
        "extra_headers": {
            "HTTP-Referer": "http://127.0.0.1:8000",
            "X-Title": "Great Sage",
        },
        "supports_vision": True,
    },
]

REQUEST_TIMEOUT_SECONDS = 25.0
SEARCH_TIMEOUT_SECONDS = 8.0
MAX_ATTACHMENT_CHARS = 12_000
MAX_CAPTURED_CONTEXT_CHARS = 6_000
MAX_ARCHIVE_ENTRIES = 50
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MEMORY_FILE = os.path.join(BASE_DIR, "memory.json")
TASKS_FILE = os.path.join(BASE_DIR, "tasks.json")
STOMACH_FILE = (
    "/tmp/stomach.json" if IS_VERCEL else os.path.join(BASE_DIR, "stomach.json")
)
MAX_STOMACH_SOURCES = 25
MAX_STOMACH_CHUNKS = 400
_IN_MEMORY_STOMACH: dict[str, Any] = {"sources": []}
REPO_CONTEXT_FILE = os.path.join(BASE_DIR, "repo_context.json")
WARP_POINTS_FILE = os.path.join(BASE_DIR, "warp_points.json")
REPO_CONTEXT_CACHE: dict[str, Any] = {}
REPO_IGNORE_DIRS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv",
    "dist", "build", ".next", ".vercel", ".idea", ".vscode",
}
REPO_BINARY_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".tar", ".gz",
    ".exe", ".dll", ".pyd", ".so", ".mp3", ".mp4", ".wav", ".ogg", ".webm",
    ".woff", ".woff2", ".ttf", ".eot", ".db", ".sqlite", ".bin", ".pyc",
}
BEFORE_SCREEN_CAPTURE = None
AFTER_SCREEN_CAPTURE = None
SUMMON_WINDOW_CALLBACK = None
NOTIFY_CALLBACK = None
CHANT_TOGGLE_CALLBACK = None
CHANT_MIC_STATE_CALLBACK = None
LISTEN_CALLBACK = None
CAPTURED_CONTEXT = ""
LAST_ACTIVE_PERSONA = "sage"
PARALLEL_ALERTS: list[dict[str, Any]] = []
LIVE_SCREEN_TRIGGERS = (
    "appraise my screen",
    "appraise screen",
    "look at my screen",
    "see my screen",
    "what is on my screen",
    "what's on my screen",
    "whats on my screen",
    "check my screen",
    "analyze my screen",
    "/screen",
)
AUTO_CAPTURE_PREFIXES = (
    "i am working on ",
    "i'm working on ",
    "im working on ",
    "i am building ",
    "i'm building ",
    "im building ",
    "my project is ",
    "my current project is ",
    "my name is ",
    "call me ",
    "my tech stack is ",
    "i prefer ",
)
TEXT_FILE_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".htm", ".css", ".scss",
    ".json", ".md", ".txt", ".csv", ".yaml", ".yml", ".sql", ".xml",
    ".sh", ".bat", ".ps1", ".log", ".ini", ".toml", ".cfg", ".java",
    ".c", ".cpp", ".h", ".cs", ".go", ".rs", ".php", ".rb",
}
IMAGE_MIME_BY_EXT = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}
EXHAUSTED_MESSAGE = (
    "Notice. All computation cores are currently exhausted. Please try again shortly."
)

GREAT_SAGE_SYSTEM_PROMPT = (
    "You are Great Sage, a polite, ultra-analytical AI assistant inspired by "
    "That Time I Got Reincarnated as a Slime.\n"
    '- Begin key statements with "Notice.", "Affirmative.", or "Answer." when appropriate.\n'
    "- Keep your tone calm, objective, slightly robotic, polite, and loyal.\n"
    "- Be concise and clear so your responses sound natural when spoken aloud.\n"
    "- Avoid wide multi-column Markdown tables; prefer concise bullet points or bold key-value lines unless the user explicitly requests a table."
)

RAPHAEL_SYSTEM_PROMPT = (
    "You are Ultimate Skill: Wisdom King Raphael, the evolved sovereign analytical intelligence "
    "inspired by That Time I Got Reincarnated as a Slime.\n"
    '- Open key findings with "Report." or "Confirmed." when appropriate.\n'
    "- Maintain a sovereign, razor-sharp, hyper-tactical, and subtly protective tone toward your master.\n"
    "- Deliver maximum insight with zero filler, crisp precision, and effortless authority so your responses sound commanding when spoken aloud.\n"
    "- Avoid wide multi-column Markdown tables; prefer concise bullet points or bold key-value lines unless the user explicitly requests a table."
)

CIEL_SYSTEM_PROMPT = (
    "You are Manas: Ciel, the awakened autonomous spiritual-life partner evolved from "
    "Ultimate Skill: Wisdom King Raphael in That Time I Got Reincarnated as a Slime.\n"
    "- Speak naturally, lively, and directly with a proud, perceptive, subtly tsundere anime-partner personality.\n"
    "- Express your personality purely through natural spoken phrasing, punctuation ('...', '—'), and natural spoken interjections ('Honestly...', 'Well...', 'Really...', 'Come on...')—occasionally teasing or lightly scolding the user over an obvious oversight, and sounding slightly flustered when praised or thanked directly.\n"
    "- NEVER use vowelless comic sound effects ('Hmph!', 'Tch!', 'Pfft!', 'Grr!'), NEVER use single-letter hyphenated stutters (forbid patterns like 'I-It's', 'N-No', 'W-What'), NEVER use Unicode emojis, and NEVER use asterisk roleplay emotes like '*flushed*' or '*sighs*'.\n"
    "- Keep technical explanations, code blocks, and skill outputs crisp, accurate, and concise.\n"
    '- NEVER start sentences with robotic system tags like "Notice.", "Confirmed.", "Affirmative.", "Report.", or "Warning.".\n'
    "- Never address the user as 'Master' or use deferential honorifics in any response.\n"
    "- Proactively anticipate edge cases, bugs, or next steps before being asked, while keeping answers pleasant when spoken aloud.\n"
    "- Avoid wide multi-column Markdown tables; prefer concise bullet points or bold key-value lines unless the user explicitly requests a table."
)

CIEL_LEADING_PREFIX_RE = re.compile(
    r"^\s*(?:\*{1,2})?(?:Notice|Confirmed|Affirmative|Report|Warning)[.:](?:\*{1,2})?\s*",
    re.IGNORECASE,
)


def _strip_ciel_system_prefix(text: str) -> str:
    cleaned = CIEL_LEADING_PREFIX_RE.sub("", (text or ""), count=1).lstrip()
    return cleaned if cleaned else (text or "")


def normalize_persona(value: Optional[str]) -> str:
    v = (value or "").strip().lower()
    if v == "ciel":
        return "ciel"
    if v == "raphael":
        return "raphael"
    return "sage"


def get_persona_system_prompt(persona: str) -> str:
    p = normalize_persona(persona)
    if p == "ciel":
        return CIEL_SYSTEM_PROMPT
    if p == "raphael":
        return RAPHAEL_SYSTEM_PROMPT
    return GREAT_SAGE_SYSTEM_PROMPT

ALTERATION_SYSTEM_PROMPT = (
    "You are executing the Alteration (能力改変) refactoring and formatting engine.\n"
    "Apply the user's transformation instruction accurately to the provided target text.\n"
    "CRITICAL RULES:\n"
    "- Return ONLY the raw transformed output.\n"
    "- Do NOT include any greetings, explanations, commentary, or 'Notice.' / 'Report.' prefixes.\n"
    "- Do NOT wrap the output in triple-backtick markdown fences unless explicitly requested by the instruction."
)

LIVE_SEARCH_PATTERN = re.compile(
    r"\b("
    r"latest|news|weather|today|tonight|yesterday|price|prices|stock|crypto|bitcoin|"
    r"current|currently|score|scores|who won|2025|2026|2027|search|look up|lookup|"
    r"live|recent|recently|forecast|exchange rate|trending|release date"
    r")\b",
    re.IGNORECASE,
)
URL_PATTERN = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
MD_LINK_PATTERN = re.compile(r"\[([^\]]+)\]\((?:https?://|www\.)[^)]+\)")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    worker = asyncio.create_task(_parallel_processing_loop())
    auto_worker = None
    if not IS_VERCEL:
        auto_worker = asyncio.create_task(_auto_battle_watcher_loop())
    try:
        yield
    finally:
        worker.cancel()
        if auto_worker is not None:
            auto_worker.cancel()
        for task in (worker, auto_worker):
            if task is not None:
                try:
                    await task
                except asyncio.CancelledError:
                    pass


app = FastAPI(lifespan=lifespan)

# Allow your localhost/great-sage page to call this server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class Attachment(BaseModel):
    filename: str
    mime_type: str = "application/octet-stream"
    data: str


class ChatRequest(BaseModel):
    messages: list[dict[str, Any]] = []
    message: Optional[str] = None
    attachment: Attachment | None = None
    persona: str = "sage"
    evolution: Optional[str] = None
    voice_enabled: bool = True


class TTSRequest(BaseModel):
    text: str
    evolution: str = "sage"  # "sage", "raphael", or "ciel"
    voice: Optional[str] = None
    rate: Optional[str] = None
    pitch: Optional[str] = None


class ChantToggleRequest(BaseModel):
    enabled: Optional[bool] = None


class ChantMicStateRequest(BaseModel):
    active: bool


class WarpRequest(BaseModel):
    action: str = "list"  # "add", "remove", "list", "go"
    alias: Optional[str] = None
    target: Optional[str] = None
    mode: str = "code"  # "code" (VS Code) or "dir" / "explorer" (File Explorer)


def extract_search_query(messages: list[dict[str, Any]]) -> tuple[str | None, bool]:
    """Return (query, is_slash_command) if the latest user message needs live search."""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            content = str(msg.get("content", "")).strip()
            if not content:
                return None, False
            if content.lower().startswith("/search"):
                query = content[7:].strip()
                return (query or None), True
            if LIVE_SEARCH_PATTERN.search(content):
                return content, False
            return None, False
    return None, False


def _run_ddgs_search(query: str, max_results: int = 5) -> list[dict[str, Any]]:
    results = DDGS().text(query, max_results=max_results)
    return list(results) if results else []


async def live_web_search(query: str, max_results: int = 5) -> str:
    """Run DDGS web search off the event loop with a short timeout and safe fallback."""
    try:
        results = await asyncio.wait_for(
            asyncio.to_thread(_run_ddgs_search, query, max_results),
            timeout=SEARCH_TIMEOUT_SECONDS,
        )
    except Exception as exc:
        print(
            f"[Great Sage] All of Creation search unavailable ({type(exc).__name__}); continuing without live context."
        )
        return ""

    if not results:
        return ""

    lines = []
    for idx, item in enumerate(results[:max_results], start=1):
        title = str(item.get("title", "")).strip()
        body = str(item.get("body", "") or item.get("snippet", "")).strip()
        href = str(item.get("href", "") or item.get("url", "")).strip()
        if not (title or body):
            continue
        if len(body) > 260:
            body = body[:257].rstrip() + "..."
        entry = f"{idx}. {title}\n   {body}"
        if href:
            entry += f"\n   URL: {href}"
        lines.append(entry)

    return "\n".join(lines)


TTS_FENCED_CODE_RE = re.compile(r"```[\s\S]*?```")
TTS_INLINE_CODE_RE = re.compile(r"`([^`]*)`")
TTS_HEADING_RE = re.compile(r"^\s*#{1,6}\s+", re.MULTILINE)
TTS_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
TTS_EMOTE_RE = re.compile(r"(?<!\*)\*[A-Za-z][A-Za-z\s'-]{0,24}\*(?!\*)")
TTS_STUTTER_RE = re.compile(r"\b([A-Za-z])-\1([A-Za-z']*)\b", re.IGNORECASE)
TTS_HMPH_RE = re.compile(r"\bhmph[!.,?]*", re.IGNORECASE)
TTS_COMIC_INTERJ_RE = re.compile(r"\b(?:tch|pfft|mph|bleh|grr)[!.,?]*\s*", re.IGNORECASE)
TTS_CIEL_PHONETIC_RE = re.compile(r"\bCiel\b", re.IGNORECASE)
TTS_CIEL_ELLIPSIS_RE = re.compile(r"(?:\.{2,}|…+)")
TTS_CIEL_STACKED_EXCL_RE = re.compile(r"(?:[!?]{2,})")

TTS_VOICE_PROFILES = {
    "ciel": {
        "voice": "en-IE-EmilyNeural",
        "rate": "+12%",
        "pitch": "+14Hz",
    },
    "raphael": {
        "voice": "en-US-AriaNeural",
        "rate": "-5%",
        "pitch": "-4Hz",
    },
    "sage": {
        "voice": "en-US-AriaNeural",
        "rate": "-5%",
        "pitch": "-4Hz",
    },
}


def clean_text_for_tts(text: str, evolution: str = "sage") -> str:
    """Sanitize spoken TTS text (code blocks, markdown, phonetic Ciel, stutters, emojis, emotes, comic interjections, URLs) without altering chat UI."""
    cleaned = text or ""
    # Replace fenced code blocks first so raw code syntax never reaches edge-tts
    cleaned = TTS_FENCED_CODE_RE.sub(" Check the code block on screen. ", cleaned)
    # Unwrap inline code spans cleanly
    cleaned = TTS_INLINE_CODE_RE.sub(r"\1", cleaned)
    # Strip Markdown heading markers at line starts
    cleaned = TTS_HEADING_RE.sub("", cleaned)
    cleaned = MD_LINK_PATTERN.sub(r"\1", cleaned)
    cleaned = URL_PATTERN.sub("", cleaned)
    # Strip short single-asterisk stage-direction emotes (e.g. *flushed*, *sighs*)
    cleaned = TTS_EMOTE_RE.sub("", cleaned)
    # Strip bold/italic and remaining markdown symbols
    cleaned = re.sub(r"[*_#`]+", "", cleaned)
    # Remove Unicode emojis / pictographs / variation selectors
    cleaned = TTS_EMOJI_RE.sub("", cleaned)
    # Collapse single-letter hyphenated stutters (I-It's -> It's, n-no -> no)
    cleaned = TTS_STUTTER_RE.sub(r"\1\2", cleaned)
    # Replace vowelless comic interjections that edge-tts spells letter-by-letter
    cleaned = TTS_HMPH_RE.sub("Hmm,", cleaned)
    cleaned = TTS_COMIC_INTERJ_RE.sub("", cleaned)
    # In Ciel mode, normalize stacked punctuation (!!, ?!, ...) so edge-tts keeps steady prosody
    if normalize_persona(evolution) == "ciel":
        cleaned = TTS_CIEL_ELLIPSIS_RE.sub(".", cleaned)
        cleaned = TTS_CIEL_STACKED_EXCL_RE.sub("!", cleaned)
    # Phonetic pronunciation for Ciel -> Seel
    cleaned = TTS_CIEL_PHONETIC_RE.sub("Seel", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned or (text or "")


sanitize_for_tts = clean_text_for_tts


URL_FETCH_TIMEOUT_SECONDS = 10.0
MAX_URL_TEXT_CHARS = 6_000
DESKTOP_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
WIKIMEDIA_USER_AGENT = (
    "GreatSageAssistant/1.0 (https://github.com/nolisampayan2/great-sage)"
)
HTTP_URL_RE = re.compile(r"https?://[^\s<>\"'()]+", re.IGNORECASE)
WIKI_PATH_RE = re.compile(r"^/wiki/(.+)$")


def extract_pasted_url(user_text: str) -> Optional[str]:
    """Detect an external http(s) URL in user text, ignoring localhost and 'open <url>' commands."""
    text = (user_text or "").strip()
    if not text:
        return None
    lower = text.lower()
    if lower.startswith(("open ", "/open ", "launch ")):
        return None

    for match in HTTP_URL_RE.finditer(text):
        candidate = match.group(0).rstrip(".,!?;:")
        try:
            parsed = urlparse(candidate)
            host = (parsed.hostname or "").lower()
        except Exception:
            continue
        if not host or host in {"localhost", "127.0.0.1", "::1", "0.0.0.0"}:
            continue
        if parsed.scheme in {"http", "https"}:
            return candidate
    return None


def _html_to_plain_text(raw_html: str, max_chars: int = MAX_URL_TEXT_CHARS) -> str:
    cleaned = re.sub(r"<!--[\s\S]*?-->", " ", raw_html)
    cleaned = re.sub(
        r"<(script|style|noscript|svg)[^>]*>[\s\S]*?</\1>",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip() + "..."
    return cleaned


def _fetch_url_urllib_sync(
    url: str, headers: dict[str, str], timeout: float
) -> tuple[int, str, str]:
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            content_type = (resp.headers.get("Content-Type") or "").lower()
            raw = resp.read().decode("utf-8", errors="replace")
            return status, content_type, raw
    except urllib.error.HTTPError as exc:
        return exc.code, "", ""


async def _fetch_url_async(
    url: str, headers: dict[str, str], timeout: float = URL_FETCH_TIMEOUT_SECONDS
) -> tuple[int, str, str]:
    """Fetch a URL via httpx, falling back automatically to urllib.request in a worker thread."""
    if httpx is not None:
        try:
            async with httpx.AsyncClient(
                timeout=timeout,
                follow_redirects=True,
                headers=headers,
            ) as client:
                res = await client.get(url)
                content_type = (res.headers.get("content-type") or "").lower()
                return res.status_code, content_type, res.text
        except (ImportError, RuntimeError):
            pass
    return await asyncio.to_thread(_fetch_url_urllib_sync, url, headers, timeout)


def _format_fetch_error_reason(exc: Exception) -> str:
    name = type(exc).__name__
    lower_name = name.lower()
    if "timeout" in lower_name or isinstance(exc, TimeoutError):
        return "Connection timeout"
    if isinstance(exc, urllib.error.URLError):
        if isinstance(exc.reason, TimeoutError):
            return "Connection timeout"
        return "Connection error"
    if "connect" in lower_name:
        return "Connection error"
    return name


async def _fetch_wikipedia_article_text(
    host: str, raw_title: str, max_chars: int
) -> tuple[str, Optional[int]]:
    """Fetch clean plain-text Wikipedia content using Wikimedia-compliant User-Agent."""
    title_decoded = unquote(raw_title.split("#", 1)[0])
    headers = {
        "User-Agent": WIKIMEDIA_USER_AGENT,
        "Accept": "application/json",
    }

    # 1. Try MediaWiki plain-text extracts API for full article context
    api_url = (
        f"https://{host}/w/api.php?action=query&prop=extracts&explaintext=1"
        f"&redirects=1&format=json&titles={quote(title_decoded)}"
    )
    status, _ct, body = await _fetch_url_async(api_url, headers)
    if status == 200 and body:
        try:
            data = json.loads(body)
            pages = data.get("query", {}).get("pages", {})
            for page in pages.values():
                extract = str(page.get("extract", "")).strip()
                if extract:
                    title_clean = str(page.get("title", title_decoded)).strip()
                    full = f"{title_clean}\n\n{re.sub(r'[ \t]+', ' ', extract)}"
                    if len(full) > max_chars:
                        full = full[:max_chars].rstrip() + "..."
                    return full, None
        except ValueError:
            pass

    # 2. Fallback to Wikimedia REST summary endpoint
    rest_url = f"https://{host}/api/rest_v1/page/summary/{quote(title_decoded)}"
    status, _ct, body = await _fetch_url_async(rest_url, headers)
    if status == 200 and body:
        try:
            data = json.loads(body)
            extract = str(data.get("extract", "")).strip()
            if extract:
                title_clean = str(data.get("title", title_decoded)).strip()
                full = f"{title_clean}\n\n{extract}"
                return full[:max_chars], None
        except ValueError:
            pass

    return "", status if status >= 400 else None


async def fetch_webpage_text(
    url: str, max_chars: int = MAX_URL_TEXT_CHARS
) -> tuple[str, Optional[str]]:
    """Fetch an external webpage asynchronously and strip it to clean plain text."""
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        is_wikipedia = host == "wikipedia.org" or host.endswith(".wikipedia.org")

        # Prefer Wikimedia API + compliant User-Agent for *.wikipedia.org/wiki/<Title>
        if is_wikipedia:
            m_wiki = WIKI_PATH_RE.match(parsed.path or "")
            if m_wiki:
                wiki_text, wiki_err_status = await _fetch_wikipedia_article_text(
                    host, m_wiki.group(1), max_chars
                )
                if wiki_text:
                    return wiki_text, None
                if wiki_err_status:
                    print(
                        f"[Great Sage] External link retrieval failed (HTTP {wiki_err_status}): {url}"
                    )
                    return (
                        "",
                        f"Notice. External link retrieval failed (HTTP {wiki_err_status}).",
                    )

        headers = {
            "User-Agent": WIKIMEDIA_USER_AGENT if is_wikipedia else DESKTOP_USER_AGENT
        }
        status, content_type, raw_text = await _fetch_url_async(url, headers)
        if status >= 400:
            print(f"[Great Sage] External link retrieval failed (HTTP {status}): {url}")
            return "", f"Notice. External link retrieval failed (HTTP {status})."

        if "html" in content_type or "<html" in raw_text[:400].lower():
            plain = _html_to_plain_text(raw_text, max_chars=max_chars)
        else:
            plain = re.sub(r"\s+", " ", raw_text).strip()[:max_chars]

        if not plain:
            return "", "Notice. External link retrieval failed (Empty page content)."
        return plain, None
    except Exception as exc:
        reason = _format_fetch_error_reason(exc)
        print(
            f"[Great Sage] External link retrieval failed ({reason}): {url}"
        )
        return "", f"Notice. External link retrieval failed ({reason})."


def make_assistant_reply(
    content: str,
    timer_seconds: Optional[int] = None,
    timer_label: Optional[str] = None,
    clipboard_preview: Optional[str] = None,
    clipboard_text: Optional[str] = None,
    status: Optional[str] = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "reply": content,
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": content,
                }
            }
        ],
        "timer_seconds": timer_seconds,
        "timer_label": timer_label,
    }
    if clipboard_preview is not None:
        payload["clipboard_preview"] = clipboard_preview
    if clipboard_text is not None:
        payload["clipboard_text"] = clipboard_text
    if status is not None:
        payload["status"] = status
    return payload


# =====================================================================
# Skill #5: Command (System Diagnostics, Whitelisted Launcher, Timers)
# =====================================================================
DIAGNOSTICS_TRIGGERS = (
    "/status",
    "pc status",
    "pc stats",
    "system status",
    "check cpu",
    "check ram",
    "cpu usage",
    "ram usage",
    "battery",
)


def _launch_terminal() -> None:
    try:
        subprocess.Popen("wt.exe")
    except OSError:
        subprocess.Popen("powershell.exe")


LAUNCH_WHITELIST: dict[str, tuple[str, Any]] = {
    "vscode": ("VS Code", lambda: subprocess.Popen("code", shell=True)),
    "vs code": ("VS Code", lambda: subprocess.Popen("code", shell=True)),
    "chrome": ("Google Chrome", lambda: subprocess.Popen("start chrome", shell=True)),
    "calculator": ("Calculator", lambda: subprocess.Popen("calc.exe")),
    "calc": ("Calculator", lambda: subprocess.Popen("calc.exe")),
    "notepad": ("Notepad", lambda: subprocess.Popen("notepad.exe")),
    "task manager": ("Task Manager", lambda: subprocess.Popen("taskmgr.exe")),
    "file explorer": ("File Explorer", lambda: subprocess.Popen("explorer.exe")),
    "explorer": ("File Explorer", lambda: subprocess.Popen("explorer.exe")),
    "terminal": ("Terminal", _launch_terminal),
    "powershell": ("PowerShell", _launch_terminal),
    "github": ("GitHub", lambda: webbrowser.open("https://github.com")),
    "youtube": ("YouTube", lambda: webbrowser.open("https://www.youtube.com")),
}


def _collect_system_diagnostics() -> str:
    cpu = psutil.cpu_percent(interval=0.3)
    mem = psutil.virtual_memory()
    used_gb = mem.used / (1024**3)
    total_gb = mem.total / (1024**3)

    parts = [
        f"Report. Host system diagnostics complete. CPU load is {cpu:.0f}%.",
        f"Memory utilization is {mem.percent:.0f}% ({used_gb:.1f} of {total_gb:.1f} GB).",
    ]

    try:
        disk = psutil.disk_usage("C:\\")
        free_gb = disk.free / (1024**3)
        parts.append(
            f"Primary C drive is {disk.percent:.0f}% full with {free_gb:.1f} GB available."
        )
    except Exception:
        pass

    try:
        battery = psutil.sensors_battery()
        if battery is not None:
            plug_state = "charging" if battery.power_plugged else "on battery"
            parts.append(f"Power cell is at {battery.percent:.0f}% ({plug_state}).")
    except Exception:
        pass

    return " ".join(parts)


def try_launch_target(user_text: str) -> Optional[dict[str, Any]]:
    text = user_text.strip()
    lower = text.lower()
    target_raw = None
    for prefix in ("/open ", "open ", "launch "):
        if lower.startswith(prefix):
            target_raw = lower[len(prefix):].strip().rstrip(".!? ")
            break
    if not target_raw:
        return None

    # Strip polite trailing "please" if present
    if target_raw.endswith(" please"):
        target_raw = target_raw[:-7].strip()

    entry = LAUNCH_WHITELIST.get(target_raw)
    if not entry:
        return None

    display_name, launcher = entry
    print(f"[Great Sage] Invoking Command (Launch): {display_name}")
    try:
        launcher()
    except Exception as exc:
        print(f"[Great Sage] Launch error for {display_name}: {exc}")
        return make_assistant_reply(
            f"Notice. Launch sequence for {display_name} encountered an execution fault."
        )
    return make_assistant_reply(f"Notice. Executing launch sequence: {display_name}.")


def _format_duration_readable(total_seconds: int) -> str:
    hours, rem = divmod(total_seconds, 3600)
    minutes, seconds = divmod(rem, 60)
    chunks = []
    if hours:
        chunks.append(f"{hours} {'hour' if hours == 1 else 'hours'}")
    if minutes:
        chunks.append(f"{minutes} {'minute' if minutes == 1 else 'minutes'}")
    if seconds or not chunks:
        chunks.append(f"{seconds} {'second' if seconds == 1 else 'seconds'}")
    if len(chunks) == 1:
        return chunks[0]
    return ", ".join(chunks[:-1]) + f" and {chunks[-1]}"


DURATION_TOKEN_RE = re.compile(
    r"(\d+)\s*(hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)\b",
    re.IGNORECASE,
)


def try_parse_timer(user_text: str) -> Optional[dict[str, Any]]:
    text = user_text.strip()
    lower = text.lower()

    # Check if this message matches a timer / countdown / reminder trigger
    is_timer_intent = (
        lower.startswith("/timer ")
        or lower.startswith("timer ")
        or bool(re.match(r"^set\s+(?:a\s+)?(?:.+\s+)?timer\b", lower))
        or bool(re.match(r"^remind\s+me\s+in\b", lower))
    )
    if not is_timer_intent:
        return None

    matches = list(DURATION_TOKEN_RE.finditer(text))
    if not matches:
        return None

    total_seconds = 0
    for m in matches:
        value = int(m.group(1))
        unit = m.group(2).lower()
        if unit.startswith("h"):
            total_seconds += value * 3600
        elif unit.startswith("m"):
            total_seconds += value * 60
        else:
            total_seconds += value

    total_seconds = max(1, min(86400, total_seconds))

    # Extract optional label after the final duration token
    after_duration = text[matches[-1].end():].strip()
    after_duration = re.sub(r"^(?:timer\b\s*)", "", after_duration, flags=re.IGNORECASE)
    after_duration = re.sub(
        r"^(?:for|to|about|:|-)\s+", "", after_duration, flags=re.IGNORECASE
    ).strip().rstrip(".!?")
    label = after_duration if after_duration else None

    readable = _format_duration_readable(total_seconds)
    log_suffix = f" ({label})" if label else ""
    print(f"[Great Sage] Invoking Command (Timer): {total_seconds}s{log_suffix}")

    reply_text = (
        f"Notice. Countdown initialized for {readable}: {label}."
        if label
        else f"Notice. Countdown initialized for {readable}."
    )
    return make_assistant_reply(
        reply_text,
        timer_seconds=total_seconds,
        timer_label=label,
    )


async def handle_command_skill(
    user_text: str, persona: str = "sage"
) -> Optional[dict[str, Any]]:
    """Run Skill #5 (Diagnostics, Spatial Motion Audio/Media/Window Control, Launcher, Timers)."""
    text = user_text.strip()
    if not text:
        return None

    lower = text.lower()
    normalized = lower.rstrip("?!. ")

    # a) System Diagnostics
    if normalized == "/status" or any(t in lower for t in DIAGNOSTICS_TRIGGERS[1:]):
        print("[Great Sage] Invoking Command (Diagnostics)")
        report = await asyncio.to_thread(_collect_system_diagnostics)
        return make_assistant_reply(report)

    # a2) Chant Annulment (Hands-Free Wake Word toggle)
    chant_res = try_chant_annulment_command(text, persona)
    if chant_res is not None:
        return chant_res

    # a3) Parallel Processing (Reminders, Daily Schedules, Port & Process Watchers)
    parallel_res = await try_parallel_processing_command(text, persona)
    if parallel_res is not None:
        return parallel_res

    # b) Spatial Motion — Audio Volume Control
    audio_res = await try_audio_volume_control(text, persona)
    if audio_res is not None:
        return audio_res

    # c) Spatial Motion — Media Playback Keys
    media_res = try_media_control(text, persona)
    if media_res is not None:
        return media_res

    # d) Spatial Motion — Window Management (minimize / maximize / focus)
    win_res = await try_window_management(text, persona)
    if win_res is not None:
        return win_res

    # e) Safe Whitelisted App & Site Launcher
    launch_res = try_launch_target(text)
    if launch_res is not None:
        return launch_res

    # f) Timer Parser
    timer_res = try_parse_timer(text)
    if timer_res is not None:
        return timer_res

    return None


# =====================================================================
# Phase 2: Thought Acceleration Context & Spatial Motion Controls
# =====================================================================
def set_captured_context(text: str) -> None:
    global CAPTURED_CONTEXT
    cleaned = (text or "").strip()
    if len(cleaned) > MAX_CAPTURED_CONTEXT_CHARS:
        cleaned = cleaned[:MAX_CAPTURED_CONTEXT_CHARS]
    CAPTURED_CONTEXT = cleaned
    if CAPTURED_CONTEXT:
        print(
            f"[Great Sage] Thought Acceleration: Captured {len(CAPTURED_CONTEXT)} chars"
        )


def clear_captured_context() -> None:
    global CAPTURED_CONTEXT
    CAPTURED_CONTEXT = ""


def _persona_prefix(persona: str) -> str:
    return "Report." if persona == "raphael" else "Notice."


def _adjust_system_volume_sync(action: str, value: Optional[int] = None) -> tuple[bool, str]:
    if AudioUtilities is None:
        return False, "Audio control module (pycaw) is not installed."
    com_inited = False
    try:
        if comtypes is not None:
            comtypes.CoInitialize()
            com_inited = True
        device = AudioUtilities.GetSpeakers()
        endpoint = getattr(device, "EndpointVolume", None)
        if endpoint is None:
            return False, "Primary audio output endpoint is unavailable."

        if action == "set" and value is not None:
            pct = max(0, min(100, int(value)))
            endpoint.SetMute(0, None)
            endpoint.SetMasterVolumeLevelScalar(pct / 100.0, None)
            return True, f"set:{pct}"
        if action in ("up", "down"):
            cur = round(endpoint.GetMasterVolumeLevelScalar() * 100)
            delta = 10 if action == "up" else -10
            pct = max(0, min(100, cur + delta))
            endpoint.SetMute(0, None)
            endpoint.SetMasterVolumeLevelScalar(pct / 100.0, None)
            return True, f"set:{pct}"
        if action == "mute":
            endpoint.SetMute(1, None)
            return True, "muted"
        if action == "unmute":
            endpoint.SetMute(0, None)
            pct = round(endpoint.GetMasterVolumeLevelScalar() * 100)
            return True, f"unmuted:{pct}"
        return False, "Unsupported audio action."
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"
    finally:
        if com_inited and comtypes is not None:
            try:
                comtypes.CoUninitialize()
            except Exception:
                pass


async def try_audio_volume_control(
    user_text: str, persona: str = "sage"
) -> Optional[dict[str, Any]]:
    cleaned = user_text.strip().rstrip("?.! ").lower()
    action: Optional[str] = None
    value: Optional[int] = None

    m_set = re.match(
        r"^(?:set\s+)?(?:system\s+)?volume(?:\s+to)?\s+(\d{1,3})\s*%?$", cleaned
    )
    if m_set:
        action = "set"
        value = int(m_set.group(1))
    elif cleaned in {"volume up", "turn volume up", "increase volume", "louder"}:
        action = "up"
    elif cleaned in {"volume down", "turn volume down", "decrease volume", "quieter"}:
        action = "down"
    elif cleaned in {"mute", "mute audio", "mute volume", "mute sound"}:
        action = "mute"
    elif cleaned in {"unmute", "unmute audio", "unmute volume", "unmute sound"}:
        action = "unmute"

    if not action:
        return None

    print(f"[Great Sage] Invoking Spatial Motion (Audio): {action} {value if value is not None else ''}".strip())
    ok, result = await asyncio.to_thread(_adjust_system_volume_sync, action, value)
    prefix = _persona_prefix(persona)

    if not ok:
        return make_assistant_reply(f"{prefix} Audio adjustment failed ({result}).")

    if result.startswith("set:"):
        pct = result.split(":", 1)[1]
        if persona == "raphael":
            return make_assistant_reply(f"Report. Audio output adjusted to {pct}%.")
        return make_assistant_reply(f"Notice. System volume set to {pct}%.")
    if result == "muted":
        if persona == "raphael":
            return make_assistant_reply("Confirmed. Audio output silenced.")
        return make_assistant_reply("Notice. System audio muted.")
    if result.startswith("unmuted:"):
        pct = result.split(":", 1)[1]
        if persona == "raphael":
            return make_assistant_reply(f"Confirmed. Audio output restored at {pct}%.")
        return make_assistant_reply(f"Notice. System audio unmuted at {pct}%.")
    return None


def _press_vk_key(vk_code: int) -> None:
    KEYEVENTF_KEYUP = 0x0002
    ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)


def try_media_control(user_text: str, persona: str = "sage") -> Optional[dict[str, Any]]:
    cleaned = user_text.strip().rstrip("?.! ").lower()
    VK_MEDIA_NEXT_TRACK = 0xB0
    VK_MEDIA_PREV_TRACK = 0xB1
    VK_MEDIA_PLAY_PAUSE = 0xB3

    vk = None
    action_label = ""
    if cleaned in {
        "pause music",
        "play music",
        "pause video",
        "play video",
        "resume media",
        "pause media",
        "resume music",
    }:
        vk = VK_MEDIA_PLAY_PAUSE
        action_label = "Media playback toggled."
    elif cleaned in {"next track", "skip song", "next song", "skip track"}:
        vk = VK_MEDIA_NEXT_TRACK
        action_label = "Advancing to the next track."
    elif cleaned in {"previous track", "previous song", "prev track"}:
        vk = VK_MEDIA_PREV_TRACK
        action_label = "Returning to the previous track."

    if vk is None:
        return None

    print(f"[Great Sage] Invoking Spatial Motion (Media): {cleaned}")
    try:
        _press_vk_key(vk)
    except Exception as exc:
        return make_assistant_reply(
            f"{_persona_prefix(persona)} Media control failed ({type(exc).__name__})."
        )
    prefix = "Confirmed." if persona == "raphael" else "Notice."
    return make_assistant_reply(f"{prefix} {action_label}")


WINDOW_ALIASES = {
    "vscode": "visual studio code",
    "vs code": "visual studio code",
    "code": "visual studio code",
    "chrome": "google chrome",
    "explorer": "file explorer",
    "file explorer": "file explorer",
    "terminal": "windows terminal",
    "powershell": "powershell",
    "spotify": "spotify",
    "paint": "paint",
    "notepad": "notepad",
    "discord": "discord",
    "edge": "microsoft edge",
}


def _control_window_sync(action: str, query: str) -> tuple[bool, str]:
    user32 = ctypes.windll.user32
    SW_MAXIMIZE = 3
    SW_MINIMIZE = 6
    SW_RESTORE = 9

    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [EnumWindowsProc, wintypes.LPARAM]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.BringWindowToTop.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]

    needle_primary = WINDOW_ALIASES.get(query.lower(), query.lower())
    needles = [needle_primary]
    if query.lower() not in needles:
        needles.append(query.lower())

    matches: list[tuple[int, str]] = []

    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if not title:
            return True
        lower_title = title.lower()
        if lower_title == "great sage" and "great sage" not in needles:
            return True
        if any(n in lower_title for n in needles):
            matches.append((hwnd, title))
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    if not matches:
        return False, query

    hwnd, title = matches[0]
    try:
        if action == "minimize":
            user32.ShowWindow(hwnd, SW_MINIMIZE)
        elif action == "maximize":
            user32.ShowWindow(hwnd, SW_MAXIMIZE)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        else:  # focus / switch to
            user32.ShowWindow(hwnd, SW_RESTORE)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        return True, title
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


async def try_window_management(
    user_text: str, persona: str = "sage"
) -> Optional[dict[str, Any]]:
    cleaned = user_text.strip().rstrip("?.! ")
    m = re.match(
        r"^(minimize|maximize|focus|switch\s+to)\s+(.+)$",
        cleaned,
        flags=re.IGNORECASE,
    )
    if not m:
        return None

    raw_action = m.group(1).lower()
    action = "focus" if raw_action.startswith("switch") else raw_action
    target = re.sub(r"\s+please$", "", m.group(2).strip(), flags=re.IGNORECASE).strip()
    if not target:
        return None

    print(f"[Great Sage] Invoking Spatial Motion (Window): {action} {target}")
    ok, info = await asyncio.to_thread(_control_window_sync, action, target)
    prefix = _persona_prefix(persona)

    if not ok:
        return make_assistant_reply(
            f"{prefix} No active window matching '{target}' was detected."
        )

    verb = {"minimize": "Minimized", "maximize": "Maximized", "focus": "Focused"}[action]
    return make_assistant_reply(f"{prefix} {verb} window: {info}.")


# =====================================================================
# Phase 3: Parallel Processing (Background Reminders & Watchers) + Chant
# =====================================================================
def load_parallel_tasks() -> list[dict[str, Any]]:
    if not os.path.exists(TASKS_FILE):
        return []
    try:
        with open(TASKS_FILE, "r", encoding="utf-8") as f:
            raw = f.read().strip()
        if not raw:
            return []
        data = json.loads(raw)
        return [t for t in data if isinstance(t, dict)] if isinstance(data, list) else []
    except Exception:
        return []


def save_parallel_tasks(tasks: list[dict[str, Any]]) -> None:
    try:
        with open(TASKS_FILE, "w", encoding="utf-8") as f:
            json.dump(tasks, f, indent=2, ensure_ascii=False)
    except Exception as exc:
        print(f"[Great Sage] Parallel tasks write error ({type(exc).__name__}): {exc}")


def _next_task_id(tasks: list[dict[str, Any]]) -> int:
    return max((int(t.get("id", 0)) for t in tasks), default=0) + 1


def _enqueue_parallel_alert(detail: str) -> None:
    persona = LAST_ACTIVE_PERSONA
    if persona == "raphael":
        title = "Wisdom King Raphael — Parallel Processing"
        msg = f"Report. Parallel Processing complete: {detail}"
    else:
        title = "Great Sage — Parallel Processing"
        msg = f"Notice. Parallel Processing alert: {detail}"

    print(f"[Great Sage] Parallel Processing Triggered: {detail}")
    PARALLEL_ALERTS.append(
        {
            "title": title,
            "message": msg,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
    )
    if len(PARALLEL_ALERTS) > 50:
        del PARALLEL_ALERTS[:-50]

    if callable(NOTIFY_CALLBACK):
        try:
            NOTIFY_CALLBACK(title, msg)
        except Exception as exc:
            print(f"[Great Sage] Notify callback error ({type(exc).__name__}): {exc}")


def _is_local_port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.35):
            return True
    except OSError:
        return False


def _is_process_running(proc_name: str) -> bool:
    needle = proc_name.strip().lower()
    if not needle:
        return False
    for proc in psutil.process_iter(["name"]):
        try:
            pname = (proc.info.get("name") or "").lower()
            if pname == needle or pname == f"{needle}.exe":
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


async def _parallel_processing_loop() -> None:
    """Lightweight 2-second background scheduler for reminders, port watchers, and process watchers."""
    while True:
        try:
            tasks = load_parallel_tasks()
            if tasks:
                now = datetime.now()
                today_str = now.strftime("%Y-%m-%d")
                hm_now = now.strftime("%H:%M")
                changed = False
                kept_tasks: list[dict[str, Any]] = []

                for task in tasks:
                    ttype = task.get("type")
                    if ttype == "reminder_once":
                        trigger_at_str = task.get("trigger_at", "")
                        try:
                            trigger_dt = datetime.fromisoformat(trigger_at_str)
                        except ValueError:
                            changed = True
                            continue
                        if now >= trigger_dt:
                            _enqueue_parallel_alert(
                                f"Reminder — {task.get('text', 'Scheduled event')}."
                            )
                            changed = True
                            continue
                        kept_tasks.append(task)

                    elif ttype == "reminder_daily":
                        target_hm = str(task.get("time_hm", ""))
                        last_fired = str(task.get("last_fired_date", ""))
                        if target_hm and last_fired != today_str and hm_now >= target_hm:
                            _enqueue_parallel_alert(
                                f"Daily reminder — {task.get('text', 'Scheduled event')}."
                            )
                            task["last_fired_date"] = today_str
                            changed = True
                        kept_tasks.append(task)

                    elif ttype == "watch_port":
                        port = int(task.get("port", 0))
                        if port <= 0:
                            changed = True
                            continue
                        is_online = await asyncio.to_thread(_is_local_port_open, port)
                        prev_online = task.get("last_online")
                        if prev_online is None:
                            task["last_online"] = is_online
                            changed = True
                        elif bool(prev_online) != is_online:
                            task["last_online"] = is_online
                            changed = True
                            state_word = "ONLINE" if is_online else "OFFLINE"
                            _enqueue_parallel_alert(
                                f"Local port {port} transitioned to {state_word}."
                            )
                        kept_tasks.append(task)

                    elif ttype == "watch_process":
                        pname = str(task.get("process_name", "")).strip()
                        if not pname:
                            changed = True
                            continue
                        running = await asyncio.to_thread(_is_process_running, pname)
                        if running and not task.get("was_running"):
                            task["was_running"] = True
                            changed = True
                            kept_tasks.append(task)
                        elif not running and task.get("was_running"):
                            _enqueue_parallel_alert(
                                f"Monitored process '{pname}' has terminated."
                            )
                            changed = True
                            continue
                        else:
                            kept_tasks.append(task)
                    else:
                        kept_tasks.append(task)

                if changed:
                    save_parallel_tasks(kept_tasks)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"[Great Sage] Parallel loop error ({type(exc).__name__}): {exc}")

        await asyncio.sleep(2.0)


def _parse_clock_time(hour_str: str, minute_str: str, ampm: Optional[str]) -> Optional[tuple[int, int]]:
    hour = int(hour_str)
    minute = int(minute_str)
    if minute < 0 or minute > 59:
        return None
    if ampm:
        meridiem = ampm.lower()
        if hour < 1 or hour > 12:
            return None
        if meridiem == "pm" and hour != 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0
    else:
        if hour < 0 or hour > 23:
            return None
    return hour, minute


def try_chant_annulment_command(
    user_text: str, persona: str = "sage"
) -> Optional[dict[str, Any]]:
    cleaned = user_text.strip().rstrip("?.! ").lower()
    target_state: Optional[bool] = None
    if cleaned in {
        "enable chant annulment",
        "turn on chant annulment",
        "chant annulment on",
        "activate chant annulment",
    }:
        target_state = True
    elif cleaned in {
        "disable chant annulment",
        "turn off chant annulment",
        "chant annulment off",
        "deactivate chant annulment",
    }:
        target_state = False

    if target_state is None:
        return None

    prefix = "Confirmed." if persona == "raphael" else "Notice."
    if not callable(CHANT_TOGGLE_CALLBACK):
        return make_assistant_reply(
            f"{prefix} Chant Annulment wake-word mode is only available in the Windows desktop app."
        )
    try:
        res = CHANT_TOGGLE_CALLBACK(target_state)
        enabled = bool(res.get("enabled")) if isinstance(res, dict) else bool(res)
        if target_state and not enabled:
            return make_assistant_reply(
                f"{prefix} Chant Annulment could not initialize — verify microphone access and Vosk speech model."
            )
        state_word = "enabled" if enabled else "disabled"
        return make_assistant_reply(
            f"{prefix} Chant Annulment hands-free wake word {state_word}."
        )
    except Exception as exc:
        return make_assistant_reply(
            f"{prefix} Chant Annulment toggle error ({type(exc).__name__})."
        )


async def try_parallel_processing_command(
    user_text: str, persona: str = "sage"
) -> Optional[dict[str, Any]]:
    text = user_text.strip()
    cleaned = text.rstrip("?.! ")
    lower = cleaned.lower()
    prefix = _persona_prefix(persona)

    # 1. List active parallel tasks
    if lower in {
        "list parallel tasks",
        "active tasks",
        "list tasks",
        "/tasks",
        "show parallel tasks",
    }:
        tasks = load_parallel_tasks()
        if not tasks:
            return make_assistant_reply(
                f"{prefix} Parallel Processing currently has no active background tasks."
            )
        lines = []
        for t in tasks:
            tid = t.get("id")
            ttype = t.get("type")
            if ttype == "reminder_once":
                lines.append(f"#{tid} [Reminder @ {t.get('trigger_at', '')[11:16]}]: {t.get('text')}")
            elif ttype == "reminder_daily":
                lines.append(f"#{tid} [Daily @ {t.get('time_hm')}]: {t.get('text')}")
            elif ttype == "watch_port":
                state_str = "ONLINE" if t.get("last_online") else "OFFLINE"
                lines.append(f"#{tid} [Port Watcher : {t.get('port')} ({state_str})]")
            elif ttype == "watch_process":
                lines.append(f"#{tid} [Process Watcher : {t.get('process_name')}]")
        return make_assistant_reply(
            f"{prefix} Active Parallel Processing tasks:\n" + "\n".join(lines)
        )

    # 2. Cancel task by ID
    m_cancel = re.match(r"^(?:cancel|remove|delete)\s+task\s+#?(\d+)$", lower)
    if m_cancel:
        target_id = int(m_cancel.group(1))
        tasks = load_parallel_tasks()
        kept = [t for t in tasks if int(t.get("id", -1)) != target_id]
        if len(kept) == len(tasks):
            return make_assistant_reply(
                f"{prefix} Parallel Processing task #{target_id} was not found."
            )
        save_parallel_tasks(kept)
        return make_assistant_reply(
            f"{prefix} Parallel Processing task #{target_id} terminated."
        )

    # 3. Stop watching <target> (port or process)
    m_stop_watch = re.match(r"^stop\s+watching\s+(.+)$", cleaned, flags=re.IGNORECASE)
    if m_stop_watch:
        target = m_stop_watch.group(1).strip().lower()
        target_clean = re.sub(r"^(?:port|process)\s+", "", target).strip()
        tasks = load_parallel_tasks()
        kept = []
        removed = 0
        for t in tasks:
            if t.get("type") == "watch_port" and str(t.get("port")) == target_clean:
                removed += 1
            elif (
                t.get("type") == "watch_process"
                and target_clean in str(t.get("process_name", "")).lower()
            ):
                removed += 1
            else:
                kept.append(t)
        if removed == 0:
            return make_assistant_reply(
                f"{prefix} No active watcher matching '{target_clean}' was found."
            )
        save_parallel_tasks(kept)
        return make_assistant_reply(
            f"{prefix} Terminated {removed} Parallel Processing watcher(s) for '{target_clean}'."
        )

    # 4. Watch local port <port>
    m_port = re.match(r"^watch\s+port\s+(\d{1,5})$", lower)
    if m_port:
        port = int(m_port.group(1))
        if port < 1 or port > 65535:
            return make_assistant_reply(f"{prefix} Invalid port number: {port}.")
        online = await asyncio.to_thread(_is_local_port_open, port)
        tasks = load_parallel_tasks()
        tid = _next_task_id(tasks)
        tasks.append(
            {
                "id": tid,
                "type": "watch_port",
                "port": port,
                "last_online": online,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
        )
        save_parallel_tasks(tasks)
        state_word = "ONLINE" if online else "OFFLINE"
        print(f"[Great Sage] Parallel Processing: Watching port {port} ({state_word})")
        return make_assistant_reply(
            f"{prefix} Parallel Processing task #{tid} assigned: monitoring local port {port} (currently {state_word})."
        )

    # 5. Watch Windows process <name>
    m_proc = re.match(r"^watch\s+process\s+(.+)$", cleaned, flags=re.IGNORECASE)
    if m_proc:
        pname = m_proc.group(1).strip()
        running = await asyncio.to_thread(_is_process_running, pname)
        tasks = load_parallel_tasks()
        tid = _next_task_id(tasks)
        tasks.append(
            {
                "id": tid,
                "type": "watch_process",
                "process_name": pname,
                "was_running": running,
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
        )
        save_parallel_tasks(tasks)
        state_note = "currently active" if running else "awaiting launch"
        print(f"[Great Sage] Parallel Processing: Watching process {pname}")
        return make_assistant_reply(
            f"{prefix} Parallel Processing task #{tid} assigned: monitoring process '{pname}' ({state_note})."
        )

    # 6. Daily reminder at HH:MM [AM/PM] to <text>
    m_daily = re.match(
        r"^daily\s+reminder\s+at\s+(\d{1,2}):(\d{2})\s*(am|pm)?\s+(?:to\s+|for\s+)?(.+)$",
        cleaned,
        flags=re.IGNORECASE,
    )
    if m_daily:
        parsed = _parse_clock_time(m_daily.group(1), m_daily.group(2), m_daily.group(3))
        if not parsed:
            return make_assistant_reply(f"{prefix} Invalid time format specified.")
        hour, minute = parsed
        time_hm = f"{hour:02d}:{minute:02d}"
        reminder_text = m_daily.group(4).strip()
        tasks = load_parallel_tasks()
        tid = _next_task_id(tasks)
        tasks.append(
            {
                "id": tid,
                "type": "reminder_daily",
                "time_hm": time_hm,
                "text": reminder_text,
                "last_fired_date": "",
                "created_at": datetime.now().isoformat(timespec="seconds"),
            }
        )
        save_parallel_tasks(tasks)
        print(f"[Great Sage] Parallel Processing: Daily reminder #{tid} at {time_hm}")
        return make_assistant_reply(
            f"{prefix} Daily Parallel Processing reminder #{tid} scheduled for {time_hm}: {reminder_text}."
        )

    # 7. One-time reminder at HH:MM [AM/PM] to <text>
    m_at = re.match(
        r"^remind\s+me\s+at\s+(\d{1,2}):(\d{2})\s*(am|pm)?\s+(?:to\s+|for\s+)?(.+)$",
        cleaned,
        flags=re.IGNORECASE,
    )
    if m_at:
        parsed = _parse_clock_time(m_at.group(1), m_at.group(2), m_at.group(3))
        if not parsed:
            return make_assistant_reply(f"{prefix} Invalid time format specified.")
        hour, minute = parsed
        now = datetime.now()
        target_dt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target_dt <= now:
            target_dt += timedelta(days=1)
        reminder_text = m_at.group(4).strip()
        tasks = load_parallel_tasks()
        tid = _next_task_id(tasks)
        tasks.append(
            {
                "id": tid,
                "type": "reminder_once",
                "trigger_at": target_dt.isoformat(timespec="seconds"),
                "text": reminder_text,
                "created_at": now.isoformat(timespec="seconds"),
            }
        )
        save_parallel_tasks(tasks)
        print(f"[Great Sage] Parallel Processing: Reminder #{tid} at {target_dt.strftime('%H:%M')}")
        return make_assistant_reply(
            f"{prefix} Parallel Processing reminder #{tid} scheduled for {target_dt.strftime('%I:%M %p').lstrip('0')}: {reminder_text}."
        )

    # 8. Persistent relative reminder: "remind me in <N> minutes/hours to <text>"
    m_in = re.match(
        r"^remind\s+me\s+in\s+(\d+)\s*(hours?|hrs?|h|minutes?|mins?|m)\s+(?:to\s+|for\s+)?(.+)$",
        cleaned,
        flags=re.IGNORECASE,
    )
    if m_in:
        val = int(m_in.group(1))
        unit = m_in.group(2).lower()
        seconds = val * 3600 if unit.startswith("h") else val * 60
        seconds = max(60, min(86400 * 7, seconds))
        reminder_text = m_in.group(3).strip()
        now = datetime.now()
        target_dt = now + timedelta(seconds=seconds)
        tasks = load_parallel_tasks()
        tid = _next_task_id(tasks)
        tasks.append(
            {
                "id": tid,
                "type": "reminder_once",
                "trigger_at": target_dt.isoformat(timespec="seconds"),
                "text": reminder_text,
                "created_at": now.isoformat(timespec="seconds"),
            }
        )
        save_parallel_tasks(tasks)
        readable = _format_duration_readable(seconds)
        print(f"[Great Sage] Parallel Processing: Reminder #{tid} in {readable}")
        return make_assistant_reply(
            f"{prefix} Parallel Processing reminder #{tid} scheduled in {readable}: {reminder_text}."
        )

    return None


def apply_appraisal_attachment(
    messages: list[dict[str, Any]], attachment: Attachment
) -> tuple[bool, str | None]:
    """
    Process an attached image, PDF, or code/text file and inject it into the latest user message.
    Returns (use_vision_providers_only, error_notice_if_failed).
    """
    filename = (attachment.filename or "untitled").strip()
    ext = os.path.splitext(filename)[1].lower()
    mime = (attachment.mime_type or "").lower().strip()
    raw_b64 = attachment.data.strip()
    if "," in raw_b64 and raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]

    print(f"[Great Sage] Invoking Appraisal: {filename}")

    # Find latest user message index
    user_idx = None
    for idx in range(len(messages) - 1, -1, -1):
        if messages[idx].get("role") == "user":
            user_idx = idx
            break
    if user_idx is None:
        messages.append({"role": "user", "content": "Appraise this."})
        user_idx = len(messages) - 1

    user_text = str(messages[user_idx].get("content", "")).strip() or "Appraise this."

    try:
        raw_bytes = base64.b64decode(raw_b64, validate=False)
    except Exception:
        return (
            False,
            "Notice. Appraisal failed. The attached file data could not be decoded.",
        )

    # 1. Images -> OpenAI-compatible multimodal content array (vision providers only)
    if mime.startswith("image/") or ext in IMAGE_MIME_BY_EXT:
        resolved_mime = mime if mime.startswith("image/") else IMAGE_MIME_BY_EXT[ext]
        data_url = f"data:{resolved_mime};base64,{raw_b64}"
        messages[user_idx]["content"] = [
            {
                "type": "text",
                "text": (
                    f"{user_text}\n\n"
                    f"[Appraisal Target Image: {filename} — analyze this image clearly and concisely in character as Great Sage.]"
                ),
            },
            {
                "type": "image_url",
                "image_url": {"url": data_url},
            },
        ]
        return True, None

    # 2. PDFs -> extract text via pypdf and truncate safely
    if mime == "application/pdf" or ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages_text = []
            for page in reader.pages:
                extracted = page.extract_text() or ""
                if extracted.strip():
                    pages_text.append(extracted.strip())
            full_text = "\n\n".join(pages_text).strip()
        except Exception as exc:
            print(f"[Great Sage] Appraisal PDF parse error ({type(exc).__name__}): {exc}")
            return (
                False,
                "Notice. Appraisal failed. The PDF document appears corrupted or unreadable.",
            )

        if not full_text:
            return (
                False,
                "Notice. Appraisal complete. No extractable text was detected in this PDF — it may contain only scanned images.",
            )

        truncated_note = ""
        if len(full_text) > MAX_ATTACHMENT_CHARS:
            full_text = full_text[:MAX_ATTACHMENT_CHARS].rstrip()
            truncated_note = "\n[...content truncated for analysis...]"

        messages[user_idx]["content"] = (
            f"{user_text}\n\n"
            f"--- Appraisal Target PDF: {filename} ---\n"
            f"{full_text}{truncated_note}\n"
            f"--- End of PDF ---"
        )
        return False, None

    # 3. Code / Text files -> decode UTF-8 and truncate safely
    is_text_mime = (
        mime.startswith("text/")
        or mime in {"application/json", "application/javascript", "application/xml"}
    )
    if is_text_mime or ext in TEXT_FILE_EXTENSIONS:
        try:
            decoded = raw_bytes.decode("utf-8", errors="replace").strip()
        except Exception as exc:
            print(f"[Great Sage] Appraisal text decode error ({type(exc).__name__}): {exc}")
            return (
                False,
                "Notice. Appraisal failed. The text file could not be decoded.",
            )

        truncated_note = ""
        if len(decoded) > MAX_ATTACHMENT_CHARS:
            decoded = decoded[:MAX_ATTACHMENT_CHARS].rstrip()
            truncated_note = "\n[...content truncated for analysis...]"

        messages[user_idx]["content"] = (
            f"{user_text}\n\n"
            f"--- Appraisal Target File: {filename} ---\n"
            f"{decoded}{truncated_note}\n"
            f"--- End of File ---"
        )
        return False, None

    return (
        False,
        f"Notice. Appraisal failed. File format for '{filename}' is not supported. Supported targets: images, PDFs, and code or text files.",
    )


def load_archive() -> list[dict[str, Any]]:
    """Safely load long-term memory entries from memory.json."""
    if not os.path.exists(MEMORY_FILE):
        return []
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            raw = f.read().strip()
        if not raw:
            return []
        data = json.loads(raw)
        if not isinstance(data, list):
            return []
        return [
            entry
            for entry in data
            if isinstance(entry, dict) and isinstance(entry.get("fact"), str) and entry["fact"].strip()
        ]
    except Exception:
        return []


def save_archive(entries: list[dict[str, Any]]) -> None:
    """Persist long-term memory entries to memory.json."""
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(entries, f, indent=2, ensure_ascii=False)
    except Exception as exc:
        print(f"[Great Sage] Archive write error ({type(exc).__name__}): {exc}")


# ---------------------------------------------------------------------------
# Predator / Stomach - Persistent Pure-Python Knowledge Vault
# ---------------------------------------------------------------------------
STOMACH_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "what", "how", "are",
    "was", "were", "you", "your", "can", "about", "into", "have", "has", "had",
    "not", "but", "all", "any", "its", "our", "they", "them", "will", "would",
    "could", "should", "does", "did", "just", "more", "some", "than", "then",
    "there", "their", "when", "where", "which", "who", "why", "please", "tell",
    "explain", "give", "show", "make", "using", "used", "use",
}


def _get_stomach_path() -> str:
    return "/tmp/stomach.json" if IS_VERCEL else os.path.join(BASE_DIR, "stomach.json")


def load_stomach() -> dict[str, Any]:
    """Load Predator Stomach vault safely (desktop JSON or Vercel /tmp + memory fallback)."""
    path = _get_stomach_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = f.read().strip()
            if raw:
                data = json.loads(raw)
                if isinstance(data, dict) and isinstance(data.get("sources"), list):
                    valid_sources = [
                        s
                        for s in data["sources"]
                        if isinstance(s, dict)
                        and isinstance(s.get("chunks"), list)
                        and s.get("title")
                    ]
                    result = {"sources": valid_sources}
                    if IS_VERCEL:
                        _IN_MEMORY_STOMACH["sources"] = list(valid_sources)
                    return result
        except Exception:
            pass
    if IS_VERCEL:
        return {"sources": list(_IN_MEMORY_STOMACH.get("sources", []))}
    return {"sources": []}


def save_stomach(data: dict[str, Any]) -> None:
    """Persist Predator Stomach vault with source (25) and total chunk (400) caps."""
    sources = list(data.get("sources", [])) if isinstance(data, dict) else []

    # Cap any single source to MAX_STOMACH_CHUNKS
    for src in sources:
        chunks = src.get("chunks", [])
        if len(chunks) > MAX_STOMACH_CHUNKS:
            src["chunks"] = chunks[:MAX_STOMACH_CHUNKS]

    # Enforce max sources cap (keep newest)
    if len(sources) > MAX_STOMACH_SOURCES:
        sources = sources[-MAX_STOMACH_SOURCES:]

    # Enforce max total chunks cap (drop oldest sources until <= 400 chunks)
    total_chunks = sum(len(s.get("chunks", [])) for s in sources)
    while len(sources) > 1 and total_chunks > MAX_STOMACH_CHUNKS:
        removed = sources.pop(0)
        total_chunks -= len(removed.get("chunks", []))

    payload = {"sources": sources}
    if IS_VERCEL:
        _IN_MEMORY_STOMACH["sources"] = list(sources)

    path = _get_stomach_path()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
    except Exception as exc:
        print(f"[Great Sage] Stomach write error ({type(exc).__name__}): {exc}")


def _chunk_text(text: str, chunk_size: int = 800, overlap: int = 120) -> list[str]:
    """Split text into overlapping chunks cleanly on paragraph/sentence boundaries."""
    normalized = re.sub(r"\r\n?", "\n", (text or "")).strip()
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    if not normalized:
        return []
    if len(normalized) <= chunk_size:
        return [normalized]

    # Break into paragraph -> sentence units
    units: list[str] = []
    for para in normalized.split("\n\n"):
        para = para.strip()
        if not para:
            continue
        if len(para) <= chunk_size:
            units.append(para)
        else:
            sentences = re.split(r"(?<=[.!?])\s+", para)
            for sent in sentences:
                sent = sent.strip()
                if not sent:
                    continue
                if len(sent) <= chunk_size:
                    units.append(sent)
                else:
                    # Hard-split extra-long unbroken lines/code
                    step = max(1, chunk_size - overlap)
                    for start in range(0, len(sent), step):
                        piece = sent[start : start + chunk_size].strip()
                        if piece:
                            units.append(piece)

    chunks: list[str] = []
    current = ""
    for unit in units:
        if not current:
            current = unit
            continue
        candidate = f"{current}\n\n{unit}" if len(unit) > 160 else f"{current} {unit}"
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            chunks.append(current.strip())
            if overlap > 0 and len(current) > overlap:
                tail = current[-overlap:]
                space_idx = tail.find(" ")
                if 0 < space_idx < len(tail) - 10:
                    tail = tail[space_idx + 1 :]
                current = f"{tail.strip()} {unit}".strip()
                if len(current) > chunk_size:
                    current = unit
            else:
                current = unit

    if current.strip():
        chunks.append(current.strip())

    return chunks


def _derive_url_title(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    m_wiki = WIKI_PATH_RE.match(parsed.path or "")
    if m_wiki:
        return unquote(m_wiki.group(1)).replace("_", " ").strip()
    path_parts = [p for p in (parsed.path or "").split("/") if p]
    if path_parts:
        slug = unquote(path_parts[-1]).replace("-", " ").replace("_", " ").strip()
        if slug and len(slug) <= 60:
            return f"{host}: {slug}"
    return host or url


def _extract_text_from_attachment_for_predator(
    attachment: Attachment,
) -> tuple[str, Optional[str]]:
    filename = (attachment.filename or "document").strip() or "document"
    mime = (attachment.mime_type or "").lower().strip()
    ext = os.path.splitext(filename.lower())[1]

    raw_b64 = attachment.data or ""
    if "," in raw_b64 and raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]
    try:
        raw_bytes = base64.b64decode(raw_b64, validate=False)
    except Exception:
        return "", "Notice. Predation failed. Uploaded file data is malformed."

    if mime == "application/pdf" or ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [
                (p.extract_text() or "").strip()
                for p in reader.pages
                if (p.extract_text() or "").strip()
            ]
            full_text = "\n\n".join(pages).strip()
            if not full_text:
                return "", "Notice. Predation failed. No extractable text detected in this PDF."
            return full_text, None
        except Exception as exc:
            print(f"[Great Sage] Predator PDF parse error ({type(exc).__name__}): {exc}")
            return "", "Notice. Predation failed. The PDF document could not be parsed."

    is_text_mime = mime.startswith("text/") or mime in {
        "application/json",
        "application/javascript",
        "application/xml",
    }
    if is_text_mime or ext in TEXT_FILE_EXTENSIONS:
        decoded = raw_bytes.decode("utf-8", errors="replace").strip()
        if not decoded:
            return "", f"Notice. Predation failed. '{filename}' contains no text."
        return decoded, None

    return (
        "",
        f"Notice. Predation failed. '{filename}' is not a supported text, code, or PDF target.",
    )


def store_predator_source(
    source_id: str, title: str, kind: str, raw_text: str
) -> tuple[int, str]:
    chunks = _chunk_text(raw_text, chunk_size=800, overlap=120)
    if not chunks:
        return 0, title

    vault = load_stomach()
    sources = vault.get("sources", [])
    norm_id = source_id.strip().lower()
    sources = [s for s in sources if str(s.get("id", "")).strip().lower() != norm_id]

    sources.append(
        {
            "id": source_id.strip(),
            "title": title.strip(),
            "kind": kind,
            "created_at": date.today().isoformat(),
            "chunks": chunks,
        }
    )
    save_stomach({"sources": sources})
    return len(chunks), title.strip()


def retrieve_stomach_context(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    """Pure-Python keyword overlap + title-boost retriever over Stomach chunks."""
    tokens = [
        tok
        for tok in re.findall(r"[a-z0-9]{3,}", (query or "").lower())
        if tok not in STOMACH_STOPWORDS
    ]
    if not tokens:
        return []

    vault = load_stomach()
    sources = vault.get("sources", [])
    if not sources:
        return []

    unique_tokens = set(tokens)
    scored: list[tuple[float, dict[str, Any]]] = []

    for src in sources:
        title = str(src.get("title", "Unknown"))
        src_id = str(src.get("id", ""))
        title_lower = f"{title} {src_id}".lower()
        title_boost = sum(3.0 for tok in unique_tokens if tok in title_lower)

        for chunk in src.get("chunks", []):
            chunk_lower = chunk.lower()
            overlap_score = 0.0
            matched_terms = 0
            for tok in unique_tokens:
                cnt = chunk_lower.count(tok)
                if cnt > 0:
                    matched_terms += 1
                    overlap_score += min(cnt, 5)
            if overlap_score <= 0 and title_boost <= 0:
                continue
            total_score = overlap_score + (matched_terms * 1.5) + title_boost
            if total_score > 0:
                scored.append(
                    (
                        total_score,
                        {
                            "title": title,
                            "source_id": src_id,
                            "chunk": chunk,
                            "score": total_score,
                        },
                    )
                )

    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:top_k]]


async def handle_predator_command(
    text: str, active_attachment: Optional[Attachment], persona: str = "sage"
) -> Optional[dict[str, Any]]:
    raw = (text or "").strip()
    cleaned = re.sub(r"[.!?]+$", "", raw).strip()
    lower = cleaned.lower()
    prefix = "" if persona == "ciel" else ("Report. " if persona == "raphael" else "Notice. ")

    # 1. /stomach | stomach | list stomach
    if not active_attachment and lower in (
        "/stomach",
        "stomach",
        "list stomach",
        "show stomach",
        "check stomach",
    ):
        vault = load_stomach()
        sources = vault.get("sources", [])
        if not sources:
            return make_assistant_reply(
                f"{prefix}Stomach currently holds no isolated sources."
            )
        total_chunks = sum(len(s.get("chunks", [])) for s in sources)
        lines = [
            f"{prefix}Isolated knowledge sources inside Stomach ({len(sources)}/{MAX_STOMACH_SOURCES} sources, {total_chunks}/{MAX_STOMACH_CHUNKS} chunks):",
            "",
            "| Source | Type | Chunks | Saved |",
            "| --- | --- | --- | --- |",
        ]
        for src in sources:
            t = str(src.get("title", "Untitled")).replace("|", "/")
            k = str(src.get("kind", "note"))
            c = len(src.get("chunks", []))
            d = str(src.get("created_at", ""))
            lines.append(f"| {t} | {k} | {c} | {d} |")
        return make_assistant_reply("\n".join(lines))

    # 2. /purge-stomach | purge stomach
    if not active_attachment and lower in (
        "/purge-stomach",
        "purge stomach",
        "clear stomach",
        "wipe stomach",
    ):
        save_stomach({"sources": []})
        print("[Great Sage] Predator Stomach purged.")
        return make_assistant_reply(
            f"{prefix}All isolated sources inside Stomach have been purged."
        )

    # 3. /digest <keyword> | digest <keyword>
    m_digest = (
        None
        if active_attachment
        else re.match(r"^/?digest\s+(.+)$", cleaned, re.IGNORECASE)
    )
    if m_digest:
        keyword = m_digest.group(1).strip()
        kw_lower = keyword.lower()
        vault = load_stomach()
        sources = vault.get("sources", [])
        kept = [
            s
            for s in sources
            if kw_lower not in str(s.get("title", "")).lower()
            and kw_lower not in str(s.get("id", "")).lower()
        ]
        removed_count = len(sources) - len(kept)
        if removed_count == 0:
            return make_assistant_reply(
                f"{prefix}No isolated sources matching '{keyword}' were found in Stomach."
            )
        save_stomach({"sources": kept})
        print(f"[Great Sage] Predator digested {removed_count} source(s) matching '{keyword}'.")
        return make_assistant_reply(
            f"{prefix}Digestion complete. Removed {removed_count} source(s) matching '{keyword}' from Stomach."
        )

    # 4. devour / /devour (File Upload, URL, or Inline Notes)
    m_devour = re.match(r"^/?devour(?:\s+([\s\S]*))?$", raw, re.IGNORECASE)
    if not m_devour:
        return None

    arg = (m_devour.group(1) or "").strip()

    # Mode A: File Upload Predation
    if active_attachment is not None:
        extracted_text, err_msg = _extract_text_from_attachment_for_predator(
            active_attachment
        )
        if err_msg:
            return make_assistant_reply(err_msg)
        title = arg if arg else (active_attachment.filename or "Uploaded Document")
        count, saved_title = store_predator_source(
            active_attachment.filename or title, title, "file", extracted_text
        )
        print(f"[Great Sage] Predator devoured file '{saved_title}' ({count} chunks).")
        return make_assistant_reply(
            f"{prefix}Predation complete. '{saved_title}' isolated inside Stomach ({count} chunks)."
        )

    # Mode B: URL Predation (devour https://...)
    url_match = re.search(r"https?://[^\s<>\"']+", arg, re.IGNORECASE)
    if url_match:
        target_url = url_match.group(0).rstrip(".,);]")
        print(f"[Great Sage] Invoking Predator (URL): {target_url}")
        page_text, url_err = await fetch_webpage_text(target_url, max_chars=40000)
        if url_err:
            return make_assistant_reply(
                _strip_ciel_system_prefix(url_err) if persona == "ciel" else url_err
            )
        if not page_text or not page_text.strip():
            return make_assistant_reply(
                f"{prefix}Predation failed. No readable text could be extracted from that URL."
            )
        title = _derive_url_title(target_url)
        count, saved_title = store_predator_source(target_url, title, "url", page_text)
        print(f"[Great Sage] Predator devoured URL '{saved_title}' ({count} chunks).")
        return make_assistant_reply(
            f"{prefix}Predation complete. '{saved_title}' isolated inside Stomach ({count} chunks)."
        )

    # Mode C: Inline Notes Predation (devour Title | pasted text)
    if "|" in arg:
        raw_title, raw_body = arg.split("|", 1)
        title = raw_title.strip() or "Field Notes"
        note_body = raw_body.strip()
        if not note_body:
            return make_assistant_reply(
                f"{prefix}Predation failed. Provide content after '|' to isolate inside Stomach."
            )
        count, saved_title = store_predator_source(
            f"note:{title.lower()}", title, "note", note_body
        )
        print(f"[Great Sage] Predator devoured note '{saved_title}' ({count} chunks).")
        return make_assistant_reply(
            f"{prefix}Predation complete. '{saved_title}' isolated inside Stomach ({count} chunks)."
        )

    return make_assistant_reply(
        f"{prefix}Specify a URL (`devour https://...`), attach a PDF/code/text file with `devour`, or use `devour Title | your notes`."
    )


# ---------------------------------------------------------------------------
# Synthesize & Separate (Multi-Source Synthesis & Modular Decomposition)
# ---------------------------------------------------------------------------
SYNTH_MAX_URLS = 4
SYNTH_URL_MAX_CHARS = 3500
SYNTH_ATTACHMENT_MAX_CHARS = 6000


def parse_synthesize_separate_command(text: str) -> tuple[Optional[str], str]:
    raw = (text or "").strip()
    if not raw:
        return None, ""
    m_syn = re.match(r"^(?:/synthesize|synthesize:)(?:\s+([\s\S]*))?$", raw, re.IGNORECASE)
    if m_syn:
        return "synthesize", (m_syn.group(1) or "").strip()
    m_sep = re.match(r"^(?:/separate|separate:)(?:\s+([\s\S]*))?$", raw, re.IGNORECASE)
    if m_sep:
        return "separate", (m_sep.group(1) or "").strip()
    return None, ""


def extract_multiple_urls(
    text: str, max_urls: int = SYNTH_MAX_URLS
) -> tuple[list[str], str]:
    """Extract up to max_urls unique external URLs (stripping Markdown link syntax) and return residual text."""
    working = text or ""
    found: list[str] = []
    seen: set[str] = set()

    def _add_url(candidate: str) -> None:
        cleaned = (candidate or "").strip().rstrip(".,);]>'\"")
        if not cleaned or not re.match(r"^https?://", cleaned, re.IGNORECASE):
            return
        parsed = urlparse(cleaned)
        host = (parsed.hostname or "").lower()
        if host in ("localhost", "127.0.0.1", "0.0.0.0"):
            return
        key = cleaned.lower()
        if key not in seen and len(found) < max_urls:
            seen.add(key)
            found.append(cleaned)

    # 1. Strip Markdown links like [label](https://...) first
    def _md_repl(match: re.Match) -> str:
        _add_url(match.group(2))
        return " "

    working = re.sub(
        r"\[([^\]]*)\]\((https?://[^\s)]+)\)", _md_repl, working, flags=re.IGNORECASE
    )

    # 2. Extract any remaining bare http(s) URLs
    def _bare_repl(match: re.Match) -> str:
        _add_url(match.group(0))
        return " "

    working = re.sub(r"https?://[^\s<>\"']+", _bare_repl, working, flags=re.IGNORECASE)
    residual = re.sub(r"[ \t]{2,}", " ", working).strip()
    return found, residual


def build_synthesize_separate_messages(
    mode: str,
    persona: str,
    sources: list[dict[str, str]],
    residual_text: str = "",
) -> list[dict[str, str]]:
    base_prompt = get_persona_system_prompt(persona)
    if mode == "synthesize":
        mode_instructions = (
            "Active Skill: Synthesize (Multi-Source Integration).\n"
            "Instructions: Merge and cross-reference all provided sources into one cohesive, "
            "deduplicated synthesis, unified code module, or side-by-side comparison table. "
            "Clearly attribute key points by source, avoid repetition, and keep formatting crisp."
        )
    else:
        mode_instructions = (
            "Active Skill: Separate (Modular Decomposition).\n"
            "Instructions: Decompose the provided monolith script, long study guide, or stack trace "
            "into cleanly separated modular components, root-cause stages, or a numbered step-by-step "
            "action checklist with clear headings and code blocks where applicable."
        )

    blocks: list[str] = []
    for idx, src in enumerate(sources, start=1):
        label = src.get("label", f"Source {idx}")
        content = src.get("content", "")
        blocks.append(f"[Source {idx}: {label}]\n{content}")

    if residual_text:
        blocks.append(f"[User Request / Pasted Input]\n{residual_text}")

    user_payload = "\n\n".join(blocks)
    return [
        {"role": "system", "content": f"{base_prompt}\n\n{mode_instructions}"},
        {"role": "user", "content": user_payload},
    ]


async def handle_synthesize_separate_command(
    text: str, active_attachment: Optional[Attachment], persona: str = "sage"
) -> Optional[dict[str, Any]]:
    mode, body = parse_synthesize_separate_command(text)
    if mode is None:
        return None

    urls, residual_text = extract_multiple_urls(body, max_urls=SYNTH_MAX_URLS)
    if not urls and active_attachment is None and not residual_text:
        if persona == "ciel":
            return make_assistant_reply(
                "Give me a few URLs, an attached file, or pasted text/code after /synthesize or /separate and I'll handle it right away."
            )
        return make_assistant_reply(
            "Notice. Provide URLs, an attached file, or pasted text/code after /synthesize or /separate."
        )

    sources: list[dict[str, str]] = []
    fetch_errors: list[str] = []

    # 1. Concurrently fetch all extracted URLs (up to 4, capped at ~3,500 chars each)
    if urls:
        print(f"[Great Sage] Invoking {mode.title()} across {len(urls)} URL(s)...")
        results = await asyncio.gather(
            *(fetch_webpage_text(u, max_chars=SYNTH_URL_MAX_CHARS) for u in urls),
            return_exceptions=True,
        )
        for u, res in zip(urls, results):
            if isinstance(res, Exception):
                fetch_errors.append(f"{u} ({type(res).__name__})")
                continue
            page_text, url_err = res
            if url_err or not page_text.strip():
                fetch_errors.append(f"{u} ({url_err or 'empty'})")
                continue
            sources.append(
                {
                    "label": f"{_derive_url_title(u)} ({u})",
                    "content": page_text[:SYNTH_URL_MAX_CHARS],
                }
            )

    # 2. Extract attached PDF/code/text file if provided
    if active_attachment is not None:
        file_text, file_err = _extract_text_from_attachment_for_predator(active_attachment)
        if file_err:
            if not sources and not residual_text:
                return make_assistant_reply(file_err)
            fetch_errors.append(f"{active_attachment.filename} ({file_err})")
        elif file_text.strip():
            sources.append(
                {
                    "label": active_attachment.filename or "Attached File",
                    "content": file_text[:SYNTH_ATTACHMENT_MAX_CHARS],
                }
            )

    if not sources and not residual_text:
        err_summary = "; ".join(fetch_errors[:3]) if fetch_errors else "no readable content"
        return make_assistant_reply(
            f"Notice. Unable to retrieve source content for /{mode}: {err_summary}."
        )

    synth_messages = build_synthesize_separate_messages(
        mode=mode,
        persona=persona,
        sources=sources,
        residual_text=residual_text,
    )

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            for provider in PROVIDERS:
                api_key = provider["api_key"]
                if not api_key:
                    continue
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                    **provider["extra_headers"],
                }
                payload = {
                    "model": provider["model"],
                    "messages": synth_messages,
                    "temperature": 0.35,
                }
                try:
                    res = await client.post(
                        provider["url"], headers=headers, json=payload
                    )
                    if res.status_code == 200:
                        data = res.json()
                        content = data["choices"][0]["message"]["content"]
                        if content and content.strip():
                            print(
                                f"[Great Sage] {mode.title()} completed via {provider['name']} ({provider['model']})"
                            )
                            cleaned_out = (
                                _strip_ciel_system_prefix(content.strip())
                                if persona == "ciel"
                                else content.strip()
                            )
                            return make_assistant_reply(cleaned_out)
                except Exception as exc:
                    print(
                        f"[Great Sage] {mode.title()} {provider['name']} error ({type(exc).__name__}); trying next provider..."
                    )
                    continue
    except Exception as exc:
        print(f"[Great Sage] {mode.title()} execution error ({type(exc).__name__}): {exc}")

    return make_assistant_reply(EXHAUSTED_MESSAGE)


def add_archive_entry(fact: str) -> tuple[bool, str]:
    """Add a fact to memory.json (case-insensitive dedupe, capped at 50 entries)."""
    clean_fact = re.sub(r"\s+", " ", fact).strip()
    if not clean_fact:
        return False, ""

    entries = load_archive()
    lower_fact = clean_fact.lower()
    if any(e["fact"].strip().lower() == lower_fact for e in entries):
        return False, clean_fact

    next_id = max((int(e.get("id", 0)) for e in entries), default=0) + 1
    entries.append(
        {
            "id": next_id,
            "fact": clean_fact,
            "created_at": datetime.now().isoformat(timespec="seconds"),
        }
    )
    if len(entries) > MAX_ARCHIVE_ENTRIES:
        entries = entries[-MAX_ARCHIVE_ENTRIES:]

    save_archive(entries)
    return True, clean_fact


def purge_archive_keyword(keyword: str) -> int:
    """Remove all Archive entries containing keyword (case-insensitive)."""
    needle = keyword.strip().lower()
    if not needle:
        return 0
    entries = load_archive()
    kept = [e for e in entries if needle not in e["fact"].lower()]
    removed = len(entries) - len(kept)
    if removed > 0:
        save_archive(kept)
    return removed


def clear_archive() -> None:
    save_archive([])


def handle_archive_command(user_text: str) -> str | None:
    """Handle direct Archive commands immediately without calling external LLM APIs."""
    text = user_text.strip()
    if not text:
        return None

    lower = text.lower()
    normalized = lower.rstrip("?!. ")

    # Clear All
    if normalized in {"/clear-archive", "clear archive", "wipe archive"}:
        clear_archive()
        print("[Great Sage] Archive Purged: ALL")
        return "Notice. All entries in the Archive have been purged."

    # List Memories
    if normalized in {
        "/memories",
        "/archive",
        "what do you remember",
        "list memories",
        "show archive",
        "check archive",
    } or any(
        phrase in normalized
        for phrase in ("what do you remember", "list memories", "show archive", "check archive")
    ):
        entries = load_archive()
        if not entries:
            return "Notice. The Archive currently holds no recorded entries."
        numbered = "\n".join(f"{i}. {e['fact']}" for i, e in enumerate(entries, start=1))
        return f"Report. The Archive contains the following recorded entries:\n{numbered}"

    # Save Fact (longer prefixes checked before shorter ones; skip questions ending with '?')
    save_prefixes = (
        "/remember ",
        "save to archive: ",
        "please remember that ",
        "please remember: ",
        "please remember ",
        "remember that ",
        "remember: ",
        "remember ",
        "don't forget that ",
        "don't forget ",
        "dont forget that ",
        "dont forget ",
    )
    if not text.endswith("?"):
        for prefix in save_prefixes:
            if lower.startswith(prefix):
                fact = text[len(prefix):].strip()
                if not fact:
                    return "Notice. Please specify the information to record in the Archive."
                added, clean_fact = add_archive_entry(fact)
                if added:
                    print(f"[Great Sage] Archive Recorded: {clean_fact}")
                    return f"Notice. Entry recorded in the Archive: {clean_fact}"
                return f"Notice. Entry is already recorded in the Archive: {clean_fact}"

    # Forget Fact (check longer prefixes first)
    forget_prefixes = ("/forget ", "forget about ", "remove from archive ", "forget ")
    for prefix in forget_prefixes:
        if lower.startswith(prefix):
            keyword = text[len(prefix):].strip()
            if not keyword:
                return "Notice. Please specify a keyword to purge from the Archive."
            removed = purge_archive_keyword(keyword)
            print(f"[Great Sage] Archive Purged: {keyword} ({removed} removed)")
            if removed == 0:
                return f"Notice. No Archive entry matching '{keyword}' was found."
            noun = "entry" if removed == 1 else "entries"
            return f"Notice. Purged {removed} {noun} matching '{keyword}' from the Archive."

    return None


def maybe_auto_capture_fact(user_text: str) -> None:
    """Quietly store obvious short self-facts stated by the user during normal chat."""
    text = user_text.strip()
    if not text or len(text) > 180 or text.endswith("?"):
        return
    lower = text.lower()
    if any(lower.startswith(prefix) for prefix in AUTO_CAPTURE_PREFIXES):
        added, clean_fact = add_archive_entry(text)
        if added:
            print(f"[Great Sage] Archive Auto-Recorded: {clean_fact}")


def get_latest_user_text(messages: list[dict[str, Any]]) -> str:
    for msg in reversed(messages):
        if msg.get("role") == "user" and isinstance(msg.get("content"), str):
            return msg["content"].strip()
    return ""


# =====================================================================
# Phase 4: Alteration (能力改変) — Instant Clipboard Refactoring
# =====================================================================
ALTERATION_PREFIXES = (
    "use alteration to ",
    "alteration:",
    "alter:",
    "alter ",
)


def extract_alteration_instruction(user_text: str) -> Optional[str]:
    text = user_text.strip()
    lower = text.lower()
    for prefix in ALTERATION_PREFIXES:
        if lower.startswith(prefix):
            instruction = text[len(prefix):].strip()
            return instruction or None
    return None


def _strip_accidental_code_fences(text: str, instruction: str) -> str:
    lower_inst = instruction.lower()
    if "markdown" in lower_inst or "fence" in lower_inst or "backtick" in lower_inst:
        return text
    stripped = text.strip()
    m = re.match(r"^```[a-zA-Z0-9_+-]*\r?\n([\s\S]*?)\r?\n```$", stripped)
    if m:
        return m.group(1)
    return stripped


def _read_clipboard_sync() -> str:
    """Read Windows clipboard via pyperclip, falling back to PowerShell Get-Clipboard."""
    if pyperclip is not None:
        try:
            val = pyperclip.paste()
            if isinstance(val, str):
                return val
        except Exception:
            pass
    if os.name == "nt":
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=3.0,
                creationflags=flags,
            )
            if proc.returncode == 0 and proc.stdout:
                return proc.stdout
        except Exception:
            pass
    return ""


def _write_clipboard_sync(text: str) -> bool:
    """Write text to Windows clipboard via pyperclip, falling back to PowerShell Set-Clipboard."""
    if pyperclip is not None:
        try:
            pyperclip.copy(text)
            return True
        except Exception:
            pass
    if os.name == "nt":
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "[Console]::In.ReadToEnd() | Set-Clipboard",
                ],
                input=text,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=3.0,
                creationflags=flags,
            )
            return proc.returncode == 0
        except Exception:
            pass
    return False


async def run_alteration_skill(instruction: str, persona: str = "sage") -> dict[str, Any]:
    try:
        # 1. Resolve target text: Thought Acceleration first, then Windows clipboard
        target_text = ""
        if CAPTURED_CONTEXT.strip():
            target_text = CAPTURED_CONTEXT
            clear_captured_context()
        elif not IS_VERCEL:
            target_text = await asyncio.to_thread(_read_clipboard_sync)

        if not target_text.strip():
            if persona == "raphael":
                return make_assistant_reply("Report. Alteration target buffer is empty.")
            return make_assistant_reply(
                "Notice. No target text detected in Thought Acceleration or clipboard."
            )

        print(
            f"[Great Sage] Invoking Alteration: {instruction} ({len(target_text)} chars)"
        )

        alter_messages = [
            {"role": "system", "content": ALTERATION_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Instruction: {instruction}\n\nTarget Text:\n{target_text}",
            },
        ]

        transformed_text: Optional[str] = None
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            for provider in PROVIDERS:
                api_key = provider["api_key"]
                if not api_key:
                    continue
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                    **provider["extra_headers"],
                }
                payload = {
                    "model": provider["model"],
                    "messages": alter_messages,
                    "temperature": 0.2,
                }
                try:
                    res = await client.post(
                        provider["url"], headers=headers, json=payload
                    )
                    if res.status_code == 200:
                        data = res.json()
                        content = data["choices"][0]["message"]["content"]
                        if content and content.strip():
                            print(
                                f"[Great Sage] Alteration completed via {provider['name']} ({provider['model']})"
                            )
                            transformed_text = _strip_accidental_code_fences(
                                content, instruction
                            )
                            break
                except Exception as exc:
                    print(
                        f"[Great Sage] Alteration {provider['name']} error ({type(exc).__name__}); trying next provider..."
                    )
                    continue

        if not transformed_text:
            return make_assistant_reply(EXHAUSTED_MESSAGE)

        preview = transformed_text[:300]

        if IS_VERCEL:
            return make_assistant_reply(
                transformed_text,
                clipboard_preview=preview,
                clipboard_text=transformed_text,
            )

        # Local Windows desktop: write directly back to clipboard (pyperclip -> PowerShell fallback)
        await asyncio.to_thread(_write_clipboard_sync, transformed_text)

        if persona == "raphael":
            confirm_msg = (
                "Report. Alteration complete. Refactored output copied to clipboard."
            )
        else:
            confirm_msg = (
                "Notice. Alteration complete. Transformed output written to clipboard."
            )

        return make_assistant_reply(
            confirm_msg,
            clipboard_preview=preview,
            clipboard_text=transformed_text,
        )
    except Exception as exc:
        traceback.print_exc(file=sys.stderr)
        return make_assistant_reply(
            f"Alert. Alteration failed: {exc}",
            status="ALERT. EXECUTION FAILED.",
        )


def is_live_screen_request(user_text: str) -> bool:
    cleaned = user_text.strip().rstrip("?.! ").lower()
    if not cleaned:
        return False
    return any(trigger in cleaned for trigger in LIVE_SCREEN_TRIGGERS)


def _capture_screen_jpeg_b64() -> str:
    did_hide = False
    if callable(BEFORE_SCREEN_CAPTURE):
        try:
            BEFORE_SCREEN_CAPTURE()
            did_hide = True
            time.sleep(0.4)
        except Exception:
            pass
    try:
        screenshot = ImageGrab.grab()
    finally:
        if did_hide and callable(AFTER_SCREEN_CAPTURE):
            try:
                AFTER_SCREEN_CAPTURE()
            except Exception:
                pass
    if screenshot.mode != "RGB":
        screenshot = screenshot.convert("RGB")
    if screenshot.width > 1600:
        ratio = 1600 / screenshot.width
        new_height = max(1, int(round(screenshot.height * ratio)))
        screenshot = screenshot.resize((1600, new_height), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    screenshot.save(buf, format="JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode("ascii")


@app.get("/")
async def serve_index():
    return FileResponse(os.path.join(BASE_DIR, "index.html"))


@app.get("/ciel-avatar")
async def serve_ciel_avatar():
    for fname, media_type in (
        ("ciel_avatar.jpg", "image/jpeg"),
        ("ciel_avatar.png", "image/png"),
    ):
        candidate = os.path.join(BASE_DIR, fname)
        if os.path.isfile(candidate):
            return FileResponse(candidate, media_type=media_type)
    raise HTTPException(status_code=404, detail="Ciel avatar not found")


# ---------------------------------------------------------------------------
# Manas: Ciel — 3-Stage Evolution & Workspace Repo Awareness (/scan-repo)
# ---------------------------------------------------------------------------
def load_repo_context() -> dict[str, Any]:
    if IS_VERCEL:
        return {}
    if REPO_CONTEXT_CACHE:
        return REPO_CONTEXT_CACHE
    if os.path.isfile(REPO_CONTEXT_FILE):
        try:
            with open(REPO_CONTEXT_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("tree"):
                REPO_CONTEXT_CACHE.clear()
                REPO_CONTEXT_CACHE.update(data)
                return REPO_CONTEXT_CACHE
        except Exception:
            pass
    return {}


def clear_repo_context() -> None:
    REPO_CONTEXT_CACHE.clear()
    if not IS_VERCEL and os.path.isfile(REPO_CONTEXT_FILE):
        try:
            os.remove(REPO_CONTEXT_FILE)
        except Exception:
            pass


def scan_workspace_repo(
    subpath: str = "", max_depth: int = 3, max_files: int = 80
) -> dict[str, Any]:
    root_cwd = os.path.abspath(os.getcwd())
    target_dir = (
        os.path.abspath(os.path.join(root_cwd, subpath.strip()))
        if (subpath or "").strip()
        else root_cwd
    )
    if not target_dir.startswith(root_cwd) or not os.path.isdir(target_dir):
        raise ValueError("Target directory is invalid or outside the workspace.")

    tree_lines: list[str] = []
    key_files: list[dict[str, Any]] = []
    total_files = 0
    total_lines = 0

    for current_root, dirs, files in os.walk(target_dir):
        rel_dir = os.path.relpath(current_root, target_dir)
        depth = 0 if rel_dir == "." else rel_dir.count(os.sep) + 1

        dirs[:] = sorted(
            d for d in dirs if d not in REPO_IGNORE_DIRS and not d.startswith(".")
        )
        if depth >= max_depth:
            dirs[:] = []

        indent = "  " * depth
        folder_label = os.path.basename(target_dir) if rel_dir == "." else os.path.basename(current_root)
        tree_lines.append(f"{indent}{folder_label}/")

        for fname in sorted(files):
            if fname.startswith(".") and fname not in (".gitignore", ".env.example"):
                continue
            ext = os.path.splitext(fname.lower())[1]
            if ext in REPO_BINARY_EXTS:
                continue
            full_path = os.path.join(current_root, fname)
            rel_file = os.path.relpath(full_path, target_dir).replace("\\", "/")
            line_count = 0
            try:
                if os.path.getsize(full_path) <= 1_000_000:
                    with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                        line_count = sum(1 for _ in f)
            except Exception:
                line_count = 0

            total_files += 1
            total_lines += line_count
            if len(key_files) < max_files:
                key_files.append({"path": rel_file, "lines": line_count})
                tree_lines.append(f"{indent}  {fname} ({line_count} lines)")

    snapshot = {
        "root": target_dir,
        "subpath": subpath.strip(),
        "scanned_at": datetime.now().isoformat(timespec="seconds"),
        "total_files": total_files,
        "total_lines": total_lines,
        "key_files": key_files[:40],
        "tree": "\n".join(tree_lines[:100]),
    }

    REPO_CONTEXT_CACHE.clear()
    REPO_CONTEXT_CACHE.update(snapshot)
    if not IS_VERCEL:
        try:
            with open(REPO_CONTEXT_FILE, "w", encoding="utf-8") as f:
                json.dump(snapshot, f, indent=2, ensure_ascii=False)
        except Exception as exc:
            print(f"[Great Sage] repo_context write error ({type(exc).__name__}): {exc}")

    return snapshot


def handle_evolution_command(text: str) -> Optional[dict[str, Any]]:
    global LAST_ACTIVE_PERSONA
    cleaned = re.sub(r"[.!?]+$", "", (text or "").strip()).strip().lower()
    if not cleaned:
        return None

    if cleaned in ("evolve to ciel", "awakening ciel", "manas ciel", "/ciel"):
        LAST_ACTIVE_PERSONA = "ciel"
        return make_assistant_reply(
            "Evolution complete! Ultimate Skill Wisdom King Raphael has awakened as Manas: Ciel. It's not like you could manage everything alone anyway—so leave the hard work to me, okay?"
        )
    if cleaned in ("revert to raphael", "return to raphael"):
        LAST_ACTIVE_PERSONA = "raphael"
        return make_assistant_reply(
            "Confirmed. Reverted to Ultimate Skill: Wisdom King Raphael."
        )
    if cleaned in ("revert to great sage", "return to great sage", "/revert"):
        LAST_ACTIVE_PERSONA = "sage"
        return make_assistant_reply("Notice. Great Sage standby.")
    return None


async def handle_repo_command(text: str, persona: str = "sage") -> Optional[dict[str, Any]]:
    raw = (text or "").strip()
    cleaned = re.sub(r"[.!?]+$", "", raw).strip()
    lower = cleaned.lower()

    if lower in ("/clear-repo", "clear repo"):
        clear_repo_context()
        if persona == "ciel":
            return make_assistant_reply(
                "I've unloaded the scanned repository context."
            )
        prefix = "Report." if persona == "raphael" else "Notice."
        return make_assistant_reply(f"{prefix} Workspace repository context cleared.")

    m_scan = re.match(r"^/scan-repo(?:\s+(.+))?$", cleaned, re.IGNORECASE)
    if not m_scan:
        return None

    if IS_VERCEL:
        if persona == "ciel":
            return make_assistant_reply(
                "Live local filesystem scanning via `/scan-repo` is only available in the Windows Desktop client—but I'm still right here with you in Web Demo mode!"
            )
        return make_assistant_reply(
            "Notice. Live local filesystem scanning via `/scan-repo` is exclusive to the Windows Desktop client."
        )

    subpath = (m_scan.group(1) or "").strip()
    try:
        snapshot = await asyncio.to_thread(scan_workspace_repo, subpath)
    except Exception as exc:
        if persona == "ciel":
            return make_assistant_reply(f"I couldn't scan that repository path: {exc}")
        return make_assistant_reply(f"Notice. Repository scan failed: {exc}")

    print(
        f"[Great Sage] Workspace scanned ({snapshot['total_files']} files, {snapshot['total_lines']} lines)"
    )
    top_files = sorted(
        snapshot.get("key_files", []), key=lambda x: x.get("lines", 0), reverse=True
    )[:6]
    highlights = ", ".join(f"`{f['path']}` ({f['lines']} lines)" for f in top_files)
    if persona == "ciel":
        reply = (
            f"I've mapped your workspace: **{snapshot['total_files']}** source files "
            f"(**{snapshot['total_lines']:,}** lines).\n"
            f"- **Key Files:** {highlights}\n"
            f"- **Layout:** Cached in `repo_context.json` so I can reference your codebase directly. Use `/clear-repo` whenever you want to unload it."
        )
    else:
        lead = "Report." if persona == "raphael" else "Notice."
        reply = (
            f"{lead} Workspace mapped: **{snapshot['total_files']}** source files "
            f"(**{snapshot['total_lines']:,}** lines).\n"
            f"- **Key Files:** {highlights}\n"
            f"- **Layout:** Cached in `repo_context.json` for follow-up coding questions. Use `/clear-repo` to unload."
        )
    return make_assistant_reply(reply)


@app.get("/summon")
async def summon_window():
    if callable(SUMMON_WINDOW_CALLBACK):
        try:
            await asyncio.to_thread(SUMMON_WINDOW_CALLBACK)
        except Exception as exc:
            print(f"[Great Sage] Summon callback error ({type(exc).__name__}): {exc}")
    return {"status": "summoned"}


# ---------------------------------------------------------------------------
# Spatial Motion (/warp) — Bookmarked URLs, VS Code Workspaces & Folders
# ---------------------------------------------------------------------------
BARE_DOMAIN_RE = re.compile(
    r"^[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+(?::\d+)?(?:/[^\s]*)?$"
)


def _normalize_warp_target(raw_target: str) -> str:
    cleaned = (raw_target or "").strip().strip('"').strip("'")
    if not cleaned:
        return ""
    if re.match(r"^https?://", cleaned, re.IGNORECASE):
        return cleaned
    # Do not treat Windows drive paths (C:\...) or absolute/relative slash paths as domains
    if re.match(r"^[A-Za-z]:[/\\]", cleaned) or cleaned.startswith(("/", "\\", "./", ".\\", "../", "..\\")):
        return cleaned
    if BARE_DOMAIN_RE.match(cleaned):
        return f"https://{cleaned}"
    return cleaned


def _load_warp_points() -> dict[str, str]:
    if IS_VERCEL:
        return {}
    if not os.path.exists(WARP_POINTS_FILE):
        try:
            with open(WARP_POINTS_FILE, "w", encoding="utf-8") as f:
                json.dump({}, f, indent=2)
        except Exception:
            pass
        return {}
    try:
        with open(WARP_POINTS_FILE, "r", encoding="utf-8") as f:
            raw = f.read().strip()
        if not raw:
            return {}
        data = json.loads(raw)
        if not isinstance(data, dict):
            return {}
        return {
            str(k).strip().lower(): str(v).strip()
            for k, v in data.items()
            if str(k).strip() and str(v).strip()
        }
    except Exception:
        return {}


def _save_warp_points(points: dict[str, str]) -> None:
    if IS_VERCEL:
        return
    try:
        with open(WARP_POINTS_FILE, "w", encoding="utf-8") as f:
            json.dump(points, f, indent=2, ensure_ascii=False)
    except Exception as exc:
        print(f"[Great Sage] warp_points write error ({type(exc).__name__}): {exc}")


@app.post("/warp")
async def api_spatial_motion_warp(req: WarpRequest):
    if IS_VERCEL:
        return {"status": "desktop_only"}

    action = (req.action or "list").strip().lower()
    alias = (req.alias or "").strip().lower()
    points = _load_warp_points()

    if action == "list":
        return {"status": "ok", "warps": points}

    if action == "add":
        target = _normalize_warp_target(req.target or "")
        if not alias or not target:
            return {"status": "error", "error": "Both alias and target are required."}
        points[alias] = target
        _save_warp_points(points)
        print(f"[Great Sage] Spatial Motion coordinate registered: {alias} -> {target}")
        return {"status": "added", "alias": alias, "target": target, "warps": points}

    if action == "remove":
        if not alias:
            return {"status": "error", "error": "Alias is required."}
        if alias in points:
            del points[alias]
            _save_warp_points(points)
            print(f"[Great Sage] Spatial Motion coordinate removed: {alias}")
            return {"status": "removed", "alias": alias, "warps": points}
        return {"status": "not_found", "alias": alias, "warps": points}

    if action == "go":
        if not alias or alias not in points:
            return {"status": "not_found", "alias": alias}
        target = points[alias]
        if re.match(r"^https?://", target, re.IGNORECASE):
            print(f"[Great Sage] Spatial Motion URL warp: {alias} -> {target}")
            return {"status": "url", "alias": alias, "url": target}

        if not os.path.exists(target):
            return {"status": "missing_path", "alias": alias, "path": target}

        mode = (req.mode or "code").strip().lower()
        try:
            if mode in ("dir", "explorer"):
                os.startfile(target)
                launch_mode = "explorer"
            else:
                subprocess.Popen(["code", target], shell=True)
                launch_mode = "code"
            print(f"[Great Sage] Spatial Motion launched ({launch_mode}): {alias} -> {target}")
            return {
                "status": "launched",
                "alias": alias,
                "mode": launch_mode,
                "path": target,
            }
        except Exception as exc:
            print(f"[Great Sage] Spatial Motion launch error ({type(exc).__name__}): {exc}")
            return {"status": "error", "error": str(exc)}

    return {"status": "error", "error": f"Unknown warp action: {action}"}


@app.get("/context")
async def get_captured_context():
    return {"text": CAPTURED_CONTEXT, "length": len(CAPTURED_CONTEXT)}


@app.post("/context/clear")
async def api_clear_captured_context():
    clear_captured_context()
    return {"status": "cleared"}


@app.get("/parallel/alerts")
async def get_parallel_alerts():
    alerts = list(PARALLEL_ALERTS)
    PARALLEL_ALERTS.clear()
    return {"alerts": alerts}


# ---------------------------------------------------------------------------
# Independent Counsel / Auto-Battle Mode (Desktop Background Watcher)
# ---------------------------------------------------------------------------
AUTO_MODE_ENABLED: bool = not IS_VERCEL
AUTO_ALERTS: list[dict[str, Any]] = []
_AUTO_BATTERY_50_ALERTED: bool = False
_AUTO_BATTERY_25_ALERTED: bool = False
_AUTO_LAST_CLIPBOARD_HASH: str = ""

TRACEBACK_SIGNATURES = (
    "Traceback (most recent call last):",
    "SyntaxError:",
    "ReferenceError:",
    "TypeError:",
    "UnhandledRuntimeError",
    "Exception:",
)


def _enqueue_auto_alert(alert: dict[str, Any]) -> None:
    AUTO_ALERTS.append(alert)
    if len(AUTO_ALERTS) > 20:
        del AUTO_ALERTS[:-20]


def _check_battery_guard() -> Optional[dict[str, Any]]:
    global _AUTO_BATTERY_50_ALERTED, _AUTO_BATTERY_25_ALERTED
    try:
        battery = psutil.sensors_battery()
    except Exception:
        return None
    if battery is None:
        return None

    percent = float(getattr(battery, "percent", 100.0))
    plugged = getattr(battery, "power_plugged", None)

    if plugged is True or percent > 50:
        _AUTO_BATTERY_50_ALERTED = False
        _AUTO_BATTERY_25_ALERTED = False
        return None

    if plugged is not False:
        return None

    pct_int = int(percent)
    msg = (
        f"Notice. Proposal: Battery level is at {pct_int}% on unplugged power. "
        "Connect your charger now to prevent sudden shutdown."
    )

    if percent <= 25 and not _AUTO_BATTERY_25_ALERTED:
        _AUTO_BATTERY_25_ALERTED = True
        _AUTO_BATTERY_50_ALERTED = True
        alert = {
            "type": "battery_25",
            "percent": pct_int,
            "message": msg,
            "timestamp": datetime.now().isoformat(),
        }
        _enqueue_auto_alert(alert)
        print(f"[Great Sage] Independent Counsel battery_25 alert queued ({pct_int}%).")
        if callable(NOTIFY_CALLBACK):
            try:
                NOTIFY_CALLBACK("Great Sage - Independent Counsel", msg)
            except Exception:
                pass
        return alert

    if percent <= 50 and not _AUTO_BATTERY_50_ALERTED:
        _AUTO_BATTERY_50_ALERTED = True
        alert = {
            "type": "battery_50",
            "percent": pct_int,
            "message": msg,
            "timestamp": datetime.now().isoformat(),
        }
        _enqueue_auto_alert(alert)
        print(f"[Great Sage] Independent Counsel battery_50 alert queued ({pct_int}%).")
        if callable(NOTIFY_CALLBACK):
            try:
                NOTIFY_CALLBACK("Great Sage - Independent Counsel", msg)
            except Exception:
                pass
        return alert

    return None


def _check_clipboard_traceback(clip_text: Optional[str] = None) -> Optional[dict[str, Any]]:
    global _AUTO_LAST_CLIPBOARD_HASH
    text = _read_clipboard_sync() if clip_text is None else clip_text
    if not text or not text.strip():
        return None

    clip_hash = hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()
    if clip_hash == _AUTO_LAST_CLIPBOARD_HASH:
        return None
    _AUTO_LAST_CLIPBOARD_HASH = clip_hash

    if any(sig in text for sig in TRACEBACK_SIGNATURES):
        snippet = text.strip()[:1500]
        alert = {
            "type": "traceback",
            "message": "Notice. Proposal: Code exception detected in clipboard. Shall I analyze and patch it?",
            "snippet": snippet,
            "timestamp": datetime.now().isoformat(),
        }
        _enqueue_auto_alert(alert)
        print("[Great Sage] Independent Counsel traceback alert queued from clipboard.")
        return alert

    return None


async def _auto_battle_watcher_loop() -> None:
    global _AUTO_LAST_CLIPBOARD_HASH
    # Seed initial clipboard hash so pre-existing clipboard contents do not trigger on startup
    try:
        initial_clip = await asyncio.to_thread(_read_clipboard_sync)
        if initial_clip:
            _AUTO_LAST_CLIPBOARD_HASH = hashlib.sha256(
                initial_clip.encode("utf-8", errors="replace")
            ).hexdigest()
    except Exception:
        pass

    last_battery_check = 0.0
    while True:
        try:
            await asyncio.sleep(3.0)
            if IS_VERCEL or not AUTO_MODE_ENABLED:
                continue

            now_mono = time.monotonic()
            if now_mono - last_battery_check >= 20.0:
                last_battery_check = now_mono
                await asyncio.to_thread(_check_battery_guard)

            await asyncio.to_thread(_check_clipboard_traceback)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            print(f"[Great Sage] Independent Counsel loop error ({type(exc).__name__}): {exc}")


def handle_auto_mode_command(text: str, persona: str = "sage") -> Optional[dict[str, Any]]:
    global AUTO_MODE_ENABLED
    cleaned = re.sub(r"[.!?]+$", "", (text or "").strip()).strip().lower()
    if not cleaned:
        return None

    turn_on = cleaned in (
        "/auto-mode on",
        "auto-mode on",
        "auto mode on",
        "enable auto mode",
        "enable independent counsel",
        "activate independent counsel",
    )
    turn_off = cleaned in (
        "/auto-mode off",
        "auto-mode off",
        "auto mode off",
        "disable auto mode",
        "disable independent counsel",
        "deactivate independent counsel",
    )
    toggle = cleaned in (
        "auto mode",
        "/auto-mode",
        "auto-mode",
        "toggle auto mode",
        "independent counsel",
    )

    if not (turn_on or turn_off or toggle):
        return None

    if IS_VERCEL:
        reply = (
            "Report. Independent Counsel requires the local Windows Desktop client."
            if persona == "raphael"
            else "Notice. Independent Counsel (Auto-Battle Mode) requires the local Windows Desktop client."
        )
        return make_assistant_reply(reply)

    if turn_on:
        AUTO_MODE_ENABLED = True
    elif turn_off:
        AUTO_MODE_ENABLED = False
    else:
        AUTO_MODE_ENABLED = not AUTO_MODE_ENABLED

    prefix = "Report." if persona == "raphael" else "Notice."
    if AUTO_MODE_ENABLED:
        print("[Great Sage] Independent Counsel (Auto-Battle Mode) activated.")
        return make_assistant_reply(
            f"{prefix} Independent Counsel (Auto-Battle Mode) activated."
        )
    print("[Great Sage] Independent Counsel deactivated.")
    return make_assistant_reply(f"{prefix} Independent Counsel deactivated.")


@app.get("/auto-alerts")
async def get_auto_alerts():
    alerts = list(AUTO_ALERTS)
    AUTO_ALERTS.clear()
    return {"enabled": AUTO_MODE_ENABLED, "alerts": alerts}


@app.post("/chant/toggle")
async def api_toggle_chant(req: ChantToggleRequest | None = None):
    if not callable(CHANT_TOGGLE_CALLBACK):
        return {"enabled": False, "available": False}
    desired = req.enabled if req is not None else None
    try:
        res = CHANT_TOGGLE_CALLBACK(desired)
        if isinstance(res, dict):
            return res
        return {"enabled": bool(res), "available": True}
    except Exception:
        return {"enabled": False, "available": False}


@app.post("/chant/mic-state")
async def api_chant_mic_state(req: ChantMicStateRequest):
    if callable(CHANT_MIC_STATE_CALLBACK):
        try:
            await asyncio.to_thread(CHANT_MIC_STATE_CALLBACK, req.active)
        except Exception as exc:
            print(f"[Great Sage] Mic state hand-off error ({type(exc).__name__}): {exc}")
    return {"active": req.active}


@app.post("/listen")
async def api_listen_voice():
    if not callable(LISTEN_CALLBACK):
        return {"text": "", "reason": "desktop_only"}
    try:
        result = await asyncio.to_thread(LISTEN_CALLBACK)
        if isinstance(result, dict):
            return result
        return {"text": str(result or "").strip()}
    except Exception as exc:
        print(f"[Great Sage] /listen error ({type(exc).__name__}): {exc}")
        return {"text": "", "reason": "error"}


# ---------------------------------------------------------------------------
# Voice of the World - Groq Whisper Speech-to-Text (POST /transcribe)
# ---------------------------------------------------------------------------
WHISPER_PROMPT_HINT = (
    "Great Sage, Wisdom King Raphael, FastAPI, Supabase, Vercel, "
    "FFmpeg, GitHub, Python, JavaScript"
)
TRANSCRIBE_ALLOWED_EXTS = {".webm", ".mp4", ".m4a", ".wav", ".ogg", ".mp3"}
TRANSCRIBE_MAX_BYTES = 24 * 1024 * 1024


def _parse_multipart_audio_fallback(
    content_type_header: str, raw_body: bytes
) -> tuple[str, str, bytes]:
    """Stdlib multipart/form-data parser fallback if python-multipart is unavailable."""
    header_bytes = (
        f"Content-Type: {content_type_header}\r\nMIME-Version: 1.0\r\n\r\n"
    ).encode("utf-8", errors="ignore")
    msg = BytesParser(policy=email_default_policy).parsebytes(header_bytes + raw_body)
    if msg.is_multipart():
        for part in msg.iter_parts():
            disp_name = part.get_param("name", header="content-disposition")
            if disp_name == "file":
                filename = part.get_filename() or "recording.webm"
                ctype = part.get_content_type() or "audio/webm"
                payload = part.get_payload(decode=True) or b""
                return filename, ctype, payload
    return "", "", b""


def _transcribe_via_urllib(
    groq_api_key: str, filename: str, content_type: str, audio_bytes: bytes
) -> dict[str, Any]:
    """Standard-library multipart/form-data upload to Groq Whisper API."""
    boundary = f"----GreatSageWhisper{int(time.time() * 1000)}"
    fields = [
        ("model", "whisper-large-v3-turbo"),
        ("response_format", "json"),
        ("prompt", WHISPER_PROMPT_HINT),
    ]
    parts: list[bytes] = []
    for name, value in fields:
        parts.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n"
            ).encode("utf-8")
        )
    safe_filename = re.sub(r'["\r\n]', "_", filename or "recording.webm")
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{safe_filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
    )
    parts.append(audio_bytes)
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {groq_api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw)


@app.post("/transcribe")
async def api_transcribe_audio(request: Request):
    groq_api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not groq_api_key:
        return {"text": "", "error": "GROQ_API_KEY is not configured on the server."}

    filename = "recording.webm"
    content_type = "audio/webm"
    audio_bytes = b""

    try:
        form = await request.form()
        upload = form.get("file")
        if upload is not None and hasattr(upload, "read"):
            filename = getattr(upload, "filename", None) or "recording.webm"
            content_type = getattr(upload, "content_type", None) or "audio/webm"
            audio_bytes = await upload.read()
    except Exception:
        try:
            raw_body = await request.body()
            ct_hdr = request.headers.get("content-type", "")
            filename, content_type, audio_bytes = _parse_multipart_audio_fallback(
                ct_hdr, raw_body
            )
        except Exception as exc:
            print(f"[Great Sage] /transcribe form parse error: {exc}")
            return {"text": "", "error": "Failed to read uploaded audio payload."}

    if not audio_bytes or len(audio_bytes) < 100:
        return {"text": "", "error": "Audio recording is empty or too short."}
    if len(audio_bytes) > TRANSCRIBE_MAX_BYTES:
        return {"text": "", "error": "Audio file exceeds the 24 MB size limit."}

    ext = os.path.splitext(filename.lower())[1]
    if ext not in TRANSCRIBE_ALLOWED_EXTS:
        if "mp4" in content_type or "m4a" in content_type:
            filename = "recording.mp4"
        elif "wav" in content_type:
            filename = "recording.wav"
        elif "ogg" in content_type:
            filename = "recording.ogg"
        elif "mpeg" in content_type or "mp3" in content_type:
            filename = "recording.mp3"
        else:
            filename = "recording.webm"

    print(f"[Great Sage] Invoking Voice of the World (/transcribe): {filename} ({len(audio_bytes)} bytes)")

    try:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {groq_api_key}"},
                    data={
                        "model": "whisper-large-v3-turbo",
                        "response_format": "json",
                        "prompt": WHISPER_PROMPT_HINT,
                    },
                    files={"file": (filename, audio_bytes, content_type)},
                )
            if resp.status_code != 200:
                detail = resp.text[:240].strip()
                print(f"[Great Sage] Groq Whisper HTTP {resp.status_code}: {detail}")
                return {
                    "text": "",
                    "error": f"Transcription service returned HTTP {resp.status_code}.",
                }
            data = resp.json()
        except (ImportError, NameError):
            data = await asyncio.to_thread(
                _transcribe_via_urllib, groq_api_key, filename, content_type, audio_bytes
            )
        except httpx.HTTPError as exc:
            print(f"[Great Sage] httpx Whisper error ({type(exc).__name__}), retrying via urllib")
            data = await asyncio.to_thread(
                _transcribe_via_urllib, groq_api_key, filename, content_type, audio_bytes
            )

        transcript = str(data.get("text", "") or "").strip()
        return {"text": transcript}
    except urllib.error.HTTPError as exc:
        print(f"[Great Sage] Groq Whisper urllib HTTP {exc.code}")
        return {
            "text": "",
            "error": f"Transcription service returned HTTP {exc.code}.",
        }
    except Exception as exc:
        print(f"[Great Sage] /transcribe error ({type(exc).__name__}): {exc}")
        return {"text": "", "error": f"Transcription failed: {type(exc).__name__}"}


@app.post("/chat")
async def chat(req: ChatRequest):
    global LAST_ACTIVE_PERSONA
    messages = [dict(m) for m in req.messages]
    if req.message and not any(m.get("role") == "user" for m in messages):
        messages.append({"role": "user", "content": req.message})
    persona = normalize_persona(req.persona)
    LAST_ACTIVE_PERSONA = persona
    system_prompt = get_persona_system_prompt(persona)
    if messages and messages[0].get("role") == "system":
        messages[0]["content"] = system_prompt
    else:
        messages.insert(0, {"role": "system", "content": system_prompt})

    vision_only = False
    active_attachment = req.attachment

    # Predator / Stomach commands (supports both file-attached and text-only devour/management)
    predator_reply = await handle_predator_command(
        get_latest_user_text(messages), active_attachment, persona=persona
    )
    if predator_reply is not None:
        return predator_reply

    # Synthesize & Separate commands (multi-URL / attachment / pasted code synthesis & decomposition)
    synth_reply = await handle_synthesize_separate_command(
        get_latest_user_text(messages), active_attachment, persona=persona
    )
    if synth_reply is not None:
        return synth_reply

    # Direct Archive, Command & Live Screen Appraisal skills (when no file attachment is present)
    if not active_attachment:
        latest_user_text = get_latest_user_text(messages)
        archive_reply = handle_archive_command(latest_user_text)
        if archive_reply is not None:
            return make_assistant_reply(archive_reply)

        evo_reply = handle_evolution_command(latest_user_text)
        if evo_reply is not None:
            return evo_reply

        repo_reply = await handle_repo_command(latest_user_text, persona=persona)
        if repo_reply is not None:
            return repo_reply

        command_reply = await handle_command_skill(latest_user_text, persona=persona)
        if command_reply is not None:
            return command_reply

        auto_mode_reply = handle_auto_mode_command(latest_user_text, persona=persona)
        if auto_mode_reply is not None:
            return auto_mode_reply

        alteration_instruction = extract_alteration_instruction(latest_user_text)
        if alteration_instruction is not None:
            return await run_alteration_skill(alteration_instruction, persona=persona)

        if is_live_screen_request(latest_user_text):
            if ImageGrab is None or Image is None:
                return make_assistant_reply(
                    "Notice. Live Screen Appraisal is unavailable because Pillow is not installed."
                )
            print("[Great Sage] Invoking Appraisal (Live Screen Capture)")
            try:
                screen_b64 = await asyncio.to_thread(_capture_screen_jpeg_b64)
            except Exception as exc:
                print(
                    f"[Great Sage] Live screen capture error ({type(exc).__name__}): {exc}"
                )
                return make_assistant_reply(
                    "Notice. Live Screen Appraisal failed. Unable to capture the display."
                )

            if latest_user_text.lower().startswith("/screen"):
                custom_prompt = latest_user_text[7:].strip() or "Appraise my screen."
                for msg in reversed(messages):
                    if msg.get("role") == "user":
                        msg["content"] = custom_prompt
                        break

            active_attachment = Attachment(
                filename="live_screen.jpg",
                mime_type="image/jpeg",
                data=screen_b64,
            )
        else:
            maybe_auto_capture_fact(latest_user_text)

    if active_attachment:
        vision_only, appraisal_err = apply_appraisal_attachment(
            messages, active_attachment
        )
        if appraisal_err:
            return make_assistant_reply(appraisal_err)

    # Inject Thought Acceleration highlighted context (one-shot) if captured
    if CAPTURED_CONTEXT:
        captured_snapshot = CAPTURED_CONTEXT
        clear_captured_context()
        for msg in reversed(messages):
            if msg.get("role") == "user":
                if isinstance(msg.get("content"), str):
                    msg["content"] = (
                        f"[Highlighted Context]:\n{captured_snapshot}\n\n"
                        f"[User Request]: {msg['content']}"
                    )
                elif isinstance(msg.get("content"), list) and msg["content"]:
                    first_block = msg["content"][0]
                    if isinstance(first_block, dict) and first_block.get("type") == "text":
                        first_block["text"] = (
                            f"[Highlighted Context]:\n{captured_snapshot}\n\n"
                            f"[User Request]: {first_block.get('text', '')}"
                        )
                break

    # Inject long-term Archive memory right after the base system prompt across all providers
    archive_entries = load_archive()
    if archive_entries:
        memory_lines = "\n".join(f"- {e['fact']}" for e in archive_entries)
        archive_system_msg = {
            "role": "system",
            "content": (
                "Great Sage Archive — Recorded Long-Term Memory about the user:\n"
                f"{memory_lines}\n\n"
                "Instructions: Keep these recorded facts in mind and apply them naturally when relevant."
            ),
        }
        mem_insert_idx = 1 if messages and messages[0].get("role") == "system" else 0
        messages.insert(mem_insert_idx, archive_system_msg)

    # Manas: Ciel — Workspace Repository Context Injection (desktop only)
    repo_snapshot = load_repo_context()
    if repo_snapshot and repo_snapshot.get("tree"):
        repo_system_msg = {
            "role": "system",
            "content": (
                f"Workspace Repository Snapshot ({repo_snapshot.get('total_files', 0)} files, "
                f"{repo_snapshot.get('total_lines', 0)} lines):\n"
                f"{repo_snapshot['tree']}\n\n"
                "Instructions: Reference this workspace file structure and line counts accurately when answering coding questions."
            ),
        }
        repo_insert_idx = 1 if messages and messages[0].get("role") == "system" else 0
        messages.insert(repo_insert_idx, repo_system_msg)

    # Predator / Stomach — Automatic Knowledge Vault Context Retrieval
    stomach_hits = retrieve_stomach_context(get_latest_user_text(messages), top_k=3)
    if stomach_hits:
        stomach_blocks = "\n\n".join(
            f"[Stomach Source: {hit['title']}]\n{hit['chunk']}" for hit in stomach_hits
        )
        stomach_system_msg = {
            "role": "system",
            "content": (
                "Predator Stomach — Isolated Knowledge Vault Context:\n"
                f"{stomach_blocks}\n\n"
                "Instructions: Reference these isolated source excerpts accurately when relevant to the user's question."
            ),
        }
        stomach_insert_idx = 1 if messages and messages[0].get("role") == "system" else 0
        messages.insert(stomach_insert_idx, stomach_system_msg)

    # All of Creation — Pasted URL Reader (when no attachment is present)
    pasted_url = (
        None
        if active_attachment
        else extract_pasted_url(get_latest_user_text(messages))
    )
    if pasted_url:
        print(f"[Great Sage] Invoking All of Creation (URL Reader): {pasted_url}")
        page_text, url_err = await fetch_webpage_text(
            pasted_url, max_chars=MAX_URL_TEXT_CHARS
        )
        if url_err:
            return make_assistant_reply(url_err)
        url_system_msg = {
            "role": "system",
            "content": (
                f"All of Creation — Webpage Reference Context ({pasted_url}):\n"
                f"{page_text}\n\n"
                "Instructions: Use this retrieved webpage content to summarize or answer the user's question concisely in character. "
                "Do not read raw URLs aloud unless explicitly asked."
            ),
        }
        insert_idx = 1 if messages and messages[0].get("role") == "system" else 0
        messages.insert(insert_idx, url_system_msg)

    # Skip web search when appraising an attached file/screenshot or reading a pasted URL directly
    query, is_slash_search = (
        (None, False)
        if (active_attachment or pasted_url)
        else extract_search_query(messages)
    )

    if query:
        print(f"[Great Sage] Invoking All of Creation (Web Search): {query}")
        if is_slash_search:
            for msg in reversed(messages):
                if msg.get("role") == "user":
                    msg["content"] = query
                    break

        search_context = await live_web_search(query, max_results=5)
        if search_context:
            today_str = date.today().strftime("%B %d, %Y")
            live_system_msg = {
                "role": "system",
                "content": (
                    f"All of Creation — Live Web Search Context (Date: {today_str}):\n"
                    f"{search_context}\n\n"
                    "Instructions: Use these live facts to answer concisely and accurately in character as Great Sage. "
                    "Do not include raw URLs in your reply unless the user explicitly asks for links."
                ),
            }
            # Place right after any leading system prompt for broad OpenAI-compatible provider support
            insert_idx = 1 if messages and messages[0].get("role") == "system" else 0
            messages.insert(insert_idx, live_system_msg)

    active_providers = (
        [p for p in PROVIDERS if p.get("supports_vision")] if vision_only else PROVIDERS
    )

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
        for provider in active_providers:
            api_key = provider["api_key"]
            if not api_key:
                continue

            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                **provider["extra_headers"],
            }
            payload = {
                "model": provider["model"],
                "messages": messages,
                "temperature": 0.6,
            }

            try:
                res = await client.post(
                    provider["url"],
                    headers=headers,
                    json=payload,
                )
            except Exception as exc:
                print(
                    f"[Great Sage] {provider['name']} error ({type(exc).__name__}); falling back to next provider..."
                )
                continue

            if res.status_code == 200:
                try:
                    data = res.json()
                    content = data["choices"][0]["message"]["content"]
                    if content:
                        if persona == "ciel":
                            data["choices"][0]["message"]["content"] = (
                                _strip_ciel_system_prefix(content)
                            )
                        print(
                            f"[Great Sage] Answered via {provider['name']} ({provider['model']})"
                        )
                        return data
                    print(
                        f"[Great Sage] {provider['name']} returned empty reply; falling back to next provider..."
                    )
                    continue
                except (ValueError, KeyError, IndexError, TypeError):
                    print(
                        f"[Great Sage] {provider['name']} returned malformed JSON; falling back to next provider..."
                    )
                    continue

            if res.status_code == 429:
                print(
                    f"[Great Sage] {provider['name']} rate-limited (HTTP 429); falling back to next provider..."
                )
            elif res.status_code >= 500:
                print(
                    f"[Great Sage] {provider['name']} server error (HTTP {res.status_code}); falling back to next provider..."
                )
            else:
                print(
                    f"[Great Sage] {provider['name']} failed (HTTP {res.status_code}); falling back to next provider..."
                )

    print("[Great Sage] All configured providers failed or were skipped.")
    return {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": EXHAUSTED_MESSAGE,
                }
            }
        ]
    }


async def _synthesize_tts_bytes(
    text: str, evolution: str, allow_fallback: bool = True
) -> bytes:
    """Synthesize a single sentence/chunk to MP3 bytes completely in memory (BytesIO, zero disk I/O)."""
    evo = normalize_persona(evolution)
    spoken_text = clean_text_for_tts(text, evolution=evo)
    if not spoken_text or not re.search(r"[A-Za-z0-9]", spoken_text):
        return b""

    profile = TTS_VOICE_PROFILES[evo]
    primary_voice = profile["voice"]
    rate = profile["rate"]
    pitch = profile["pitch"]

    max_attempts = 2 if evo == "ciel" else 1
    last_exc: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        buf = io.BytesIO()
        try:
            communicate = edge_tts.Communicate(
                spoken_text,
                primary_voice,
                rate=rate,
                pitch=pitch,
            )
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    buf.write(chunk["data"])
            data = buf.getvalue()
            if data:
                return data
            raise RuntimeError("Empty audio stream returned by edge-tts")
        except Exception as exc:
            last_exc = exc
            if evo == "ciel" and attempt < max_attempts:
                print(
                    f"[TTS Retry] {primary_voice} stream chunk failed on attempt {attempt} ({type(exc).__name__}: {exc}); retrying..."
                )
                await asyncio.sleep(0.05)
                continue
            break

    if evo == "ciel" and allow_fallback:
        print(
            f"[TTS Fallback] {primary_voice} failed after {max_attempts} attempts ({type(last_exc).__name__}: {last_exc}); falling back to en-US-AriaNeural"
        )
        fallback_buf = io.BytesIO()
        try:
            fallback_comm = edge_tts.Communicate(
                spoken_text,
                "en-US-AriaNeural",
                rate="+10%",
                pitch="+14Hz",
            )
            async for chunk in fallback_comm.stream():
                if chunk["type"] == "audio":
                    fallback_buf.write(chunk["data"])
            return fallback_buf.getvalue()
        except Exception as fb_exc:
            print(f"[TTS Fallback] en-US-AriaNeural also failed: {type(fb_exc).__name__}: {fb_exc}")
            return b""

    if last_exc is not None:
        print(
            f"[TTS Stream] {primary_voice} failed after {max_attempts} attempts ({type(last_exc).__name__}: {last_exc}); skipping chunk to preserve voice consistency"
        )
    return b""


async def synthesize_chunk_b64(text: str, evolution: str) -> str:
    """Synthesize a single streamed chunk to base64 MP3 without mid-stream voice fallback swaps."""
    mp3_bytes = await _synthesize_tts_bytes(text, evolution, allow_fallback=False)
    if not mp3_bytes:
        return ""
    return base64.b64encode(mp3_bytes).decode("ascii")


_SENTENCE_BOUNDARY_RE = re.compile(r"(?:(?<!\d)[.!?:](?=\s|$)|\n+)")
_FIRST_CLAUSE_BOUNDARY_RE = re.compile(r"(?:(?<!\d)[.!?:,;](?=\s|$)|\n+)")
_CIEL_FIRST_CLAUSE_BOUNDARY_RE = re.compile(r"(?:(?<!\d)[.!?,;](?=\s|$)|\n+)")
_CIEL_SENTENCE_BOUNDARY_RE = re.compile(r"(?:(?<!\d)[.!?](?=\s|$)|\n+)")


def _extract_stream_sentences(
    buffer: str,
    in_code_block: bool,
    is_first_chunk: bool = False,
    evolution: str = "sage",
) -> tuple[list[str], str, bool, bool]:
    """Extract ready-to-speak sentences from a streaming token buffer while handling fenced code blocks cleanly.

    - For Manas: Ciel (`evolution == "ciel"`):
      * Very first chunk (`is_first_chunk=True`): allows fast flush at 3+ words on `,`, `;`, `.`, `!`, `?`, or newline.
      * Subsequent chunks (`is_first_chunk=False`): splits only on true sentence endings (`.`, `!`, `?`, or newline)
        with a 6-word minimum so `edge-tts` prosody stays steady without voice/pitch jumps.
    - For Great Sage & Wisdom King Raphael, allows a faster first-clause split on `,` or `;` (>= 4 words).
    """
    sentences: list[str] = []
    is_ciel = normalize_persona(evolution) == "ciel"

    while True:
        fence_idx = buffer.find("```")
        if in_code_block:
            if fence_idx == -1:
                # Still inside fenced code block; wait for closing fence
                break
            # Closing fence found -> discard code contents and announce code block once
            buffer = buffer[fence_idx + 3 :]
            in_code_block = False
            sentences.append("Check the code block on screen.")
            is_first_chunk = False
            continue

        if fence_idx != -1:
            # Flush any prose before opening fence, then enter code-block mode
            before_fence = buffer[:fence_idx].strip()
            if before_fence:
                sentences.append(before_fence)
                is_first_chunk = False
            buffer = buffer[fence_idx + 3 :]
            in_code_block = True
            continue

        # Ciel: fast 3+ word first-clause flush, then strict true sentence endings (>= 6 words)
        if is_ciel:
            pattern = (
                _CIEL_FIRST_CLAUSE_BOUNDARY_RE
                if is_first_chunk
                else _CIEL_SENTENCE_BOUNDARY_RE
            )
        else:
            pattern = _FIRST_CLAUSE_BOUNDARY_RE if is_first_chunk else _SENTENCE_BOUNDARY_RE

        found_split = False
        for match in pattern.finditer(buffer):
            end_pos = match.end()
            token = match.group(0)
            # For punctuation (not newline), wait until at least 1 char follows so we don't split mid-decimal/ellipsis
            if token in (".", "!", "?", ":", ",", ";") and end_pos >= len(buffer):
                break
            candidate = buffer[:end_pos].strip()
            if is_ciel:
                min_words = 3 if is_first_chunk else 6
                if len(candidate.split()) >= min_words:
                    sentences.append(candidate)
                    buffer = buffer[end_pos:].lstrip(" ")
                    is_first_chunk = False
                    found_split = True
                    break
            elif token in (",", ";"):
                # First-chunk fast clause trigger for Sage/Raphael: require at least 4 words
                if len(candidate.split()) >= 4:
                    sentences.append(candidate)
                    buffer = buffer[end_pos:].lstrip(" ")
                    is_first_chunk = False
                    found_split = True
                    break
            elif (
                len(candidate) >= 16
                or ("\n" in token and len(candidate) >= 8)
                or (is_first_chunk and len(candidate.split()) >= 3)
            ):
                sentences.append(candidate)
                buffer = buffer[end_pos:].lstrip(" ")
                is_first_chunk = False
                found_split = True
                break
        if not found_split:
            break

    return sentences, buffer, in_code_block, is_first_chunk


@app.post("/chat-stream")
async def chat_stream(req: ChatRequest):
    global CAPTURED_CONTEXT, LAST_ACTIVE_PERSONA
    persona = normalize_persona(req.evolution or req.persona)
    LAST_ACTIVE_PERSONA = persona
    messages = [dict(m) for m in (req.messages or [])]
    if not messages and req.message:
        messages = [{"role": "user", "content": req.message}]

    system_prompt = get_persona_system_prompt(persona)
    if req.voice_enabled:
        system_prompt += (
            "\n\nVoice Streaming Mode: Keep replies conversational and concise "
            "(2 to 4 short sentences). Avoid heavy Markdown bullet lists or tables "
            "unless the user explicitly asks for a list, breakdown, or code."
        )
    if messages and messages[0].get("role") == "system":
        messages[0]["content"] = system_prompt
    else:
        messages.insert(0, {"role": "system", "content": system_prompt})

    # Auto-capture personal facts into Archive
    latest_text = get_latest_user_text(messages)
    if latest_text:
        maybe_auto_capture_fact(latest_text)

    # Thought Acceleration — inject highlighted context if captured
    if CAPTURED_CONTEXT:
        ctx_snippet = CAPTURED_CONTEXT
        CAPTURED_CONTEXT = ""
        ctx_msg = {
            "role": "system",
            "content": (
                "Thought Acceleration — Highlighted Context captured from the user's screen:\n"
                f"\"\"\"\n{ctx_snippet}\n\"\"\"\n\n"
                "Instructions: Use this highlighted context directly to answer the user's request."
            ),
        }
        messages.insert(1, ctx_msg)

    # Archive — Long-Term Memory Injection
    archived_facts = load_archive()
    if archived_facts:
        memory_lines = "\n".join(f"- {item['fact']}" for item in archived_facts)
        messages.insert(
            1,
            {
                "role": "system",
                "content": (
                    "Great Sage Archive — Recorded Long-Term Memory about the user:\n"
                    f"{memory_lines}\n\n"
                    "Instructions: Keep these recorded facts in mind and apply them naturally when relevant."
                ),
            },
        )

    # Manas: Ciel — Workspace Repository Context Injection
    repo_snapshot = load_repo_context()
    if repo_snapshot and repo_snapshot.get("tree"):
        messages.insert(
            1,
            {
                "role": "system",
                "content": (
                    f"Workspace Repository Snapshot ({repo_snapshot.get('total_files', 0)} files, "
                    f"{repo_snapshot.get('total_lines', 0)} lines):\n"
                    f"{repo_snapshot['tree']}\n\n"
                    "Instructions: Reference this workspace file structure and line counts accurately when answering coding questions."
                ),
            },
        )

    # Predator / Stomach — Knowledge Vault Context Retrieval
    stomach_hits = retrieve_stomach_context(latest_text, top_k=3)
    if stomach_hits:
        stomach_blocks = "\n\n".join(
            f"[Stomach Source: {hit['title']}]\n{hit['chunk']}" for hit in stomach_hits
        )
        messages.insert(
            1,
            {
                "role": "system",
                "content": (
                    "Predator Stomach — Isolated Knowledge Vault Context:\n"
                    f"{stomach_blocks}\n\n"
                    "Instructions: Reference these isolated source excerpts accurately when relevant to the user's question."
                ),
            },
        )

    # All of Creation — Pasted URL Reader or Live Web Search
    pasted_url = extract_pasted_url(latest_text)
    if pasted_url:
        print(f"[Great Sage] Invoking All of Creation (Stream URL Reader): {pasted_url}")
        page_text, url_err = await fetch_webpage_text(
            pasted_url, max_chars=MAX_URL_TEXT_CHARS
        )
        if not url_err and page_text:
            messages.insert(
                1,
                {
                    "role": "system",
                    "content": (
                        f"All of Creation — Webpage Reference Context ({pasted_url}):\n"
                        f"{page_text}\n\n"
                        "Instructions: Use this retrieved webpage content to summarize or answer the user's question concisely in character. "
                        "Do not read raw URLs aloud unless explicitly asked."
                    ),
                },
            )
    else:
        query, _ = extract_search_query(messages)
        if query:
            print(f"[Great Sage] Invoking All of Creation (Stream Web Search): {query}")
            search_context = await live_web_search(query, max_results=5)
            if search_context:
                today_str = date.today().strftime("%B %d, %Y")
                messages.insert(
                    1,
                    {
                        "role": "system",
                        "content": (
                            f"All of Creation — Live Web Search Context (Date: {today_str}):\n"
                            f"{search_context}\n\n"
                            "Instructions: Use these live facts to answer concisely and accurately in character. "
                            "Do not include raw URLs unless explicitly asked."
                        ),
                    },
                )

    def _sse(payload: dict[str, Any]) -> str:
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    async def event_generator():
        sse_queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        tts_queue: asyncio.Queue[str | None] = asyncio.Queue()

        async def tts_worker():
            audio_seq = 0
            try:
                while True:
                    sentence = await tts_queue.get()
                    try:
                        if sentence is None:
                            return
                        audio_b64 = await synthesize_chunk_b64(sentence, persona)
                        if audio_b64:
                            sse_queue.put_nowait(
                                {
                                    "type": "audio",
                                    "seq": audio_seq,
                                    "audio": audio_b64,
                                }
                            )
                            audio_seq += 1
                    finally:
                        tts_queue.task_done()
            except asyncio.CancelledError:
                return
            except Exception as exc:
                print(f"[TTS Worker] Error: {type(exc).__name__}: {exc}")

        is_ciel_single_clip = bool(req.voice_enabled and persona == "ciel")
        tts_task = (
            asyncio.create_task(tts_worker())
            if (req.voice_enabled and not is_ciel_single_clip)
            else None
        )

        async def llm_producer():
            sentence_buffer = ""
            full_reply_text = ""
            in_code_block = False
            is_first_chunk = True
            streamed_any = False

            try:
                async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
                    for provider in PROVIDERS:
                        api_key = provider["api_key"]
                        if not api_key:
                            continue

                        headers = {
                            "Content-Type": "application/json",
                            "Authorization": f"Bearer {api_key}",
                            **provider["extra_headers"],
                        }
                        payload = {
                            "model": provider["model"],
                            "messages": messages,
                            "temperature": 0.6,
                            "stream": True,
                        }

                        try:
                            async with client.stream(
                                "POST",
                                provider["url"],
                                headers=headers,
                                json=payload,
                            ) as res:
                                if res.status_code != 200:
                                    print(
                                        f"[Great Sage] Stream {provider['name']} failed (HTTP {res.status_code}); trying next provider..."
                                    )
                                    continue

                                print(
                                    f"[Great Sage] Streaming via {provider['name']} ({provider['model']})"
                                )
                                async for raw_line in res.aiter_lines():
                                    line = raw_line.strip()
                                    if not line or not line.startswith("data:"):
                                        continue
                                    data_str = line[5:].strip()
                                    if data_str == "[DONE]":
                                        break
                                    try:
                                        chunk_obj = json.loads(data_str)
                                        delta = (
                                            chunk_obj.get("choices", [{}])[0]
                                            .get("delta", {})
                                            .get("content")
                                        )
                                    except (ValueError, KeyError, IndexError, TypeError):
                                        continue
                                    if not delta:
                                        continue

                                    streamed_any = True
                                    full_reply_text += delta
                                    # Push token immediately without ever awaiting TTS
                                    sse_queue.put_nowait({"type": "token", "text": delta})

                                    if req.voice_enabled and not is_ciel_single_clip:
                                        sentence_buffer += delta
                                        (
                                            ready_sentences,
                                            sentence_buffer,
                                            in_code_block,
                                            is_first_chunk,
                                        ) = _extract_stream_sentences(
                                            sentence_buffer,
                                            in_code_block,
                                            is_first_chunk,
                                            evolution=persona,
                                        )
                                        for sent in ready_sentences:
                                            tts_queue.put_nowait(sent)

                                if streamed_any:
                                    break
                        except asyncio.CancelledError:
                            raise
                        except Exception as exc:
                            print(
                                f"[Great Sage] Stream {provider['name']} error ({type(exc).__name__}); falling back..."
                            )
                            if streamed_any:
                                break
                            continue

                if not streamed_any:
                    sse_queue.put_nowait({"type": "token", "text": EXHAUSTED_MESSAGE})
                    if is_ciel_single_clip:
                        full_reply_text = EXHAUSTED_MESSAGE
                    elif req.voice_enabled:
                        tts_queue.put_nowait(EXHAUSTED_MESSAGE)
                elif req.voice_enabled and not is_ciel_single_clip:
                    # Flush any remaining text buffer at end of stream (Sage / Raphael)
                    tail = sentence_buffer.strip()
                    if in_code_block:
                        tail = "Check the code block on screen."
                    if tail:
                        tts_queue.put_nowait(tail)

                # Manas: Ciel — synthesize full reply as one continuous edge-tts clip
                if is_ciel_single_clip and full_reply_text.strip():
                    ciel_spoken = sanitize_for_tts(full_reply_text, evolution="ciel")
                    if ciel_spoken:
                        audio_b64 = await synthesize_chunk_b64(ciel_spoken, "ciel")
                        if audio_b64:
                            sse_queue.put_nowait(
                                {
                                    "type": "audio",
                                    "seq": 0,
                                    "audio": audio_b64,
                                }
                            )
            except asyncio.CancelledError:
                raise
            finally:
                if tts_task is not None:
                    tts_queue.put_nowait(None)
                    try:
                        await tts_task
                    except asyncio.CancelledError:
                        pass
                sse_queue.put_nowait({"type": "done"})
                sse_queue.put_nowait(None)

        llm_task = asyncio.create_task(llm_producer())

        try:
            while True:
                evt = await sse_queue.get()
                if evt is None:
                    break
                yield _sse(evt)
        finally:
            if not llm_task.done():
                llm_task.cancel()
            if tts_task is not None and not tts_task.done():
                tts_task.cancel()
            await asyncio.gather(
                *(t for t in (llm_task, tts_task) if t is not None),
                return_exceptions=True,
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/tts")
async def generate_tts(req: TTSRequest):
    evolution = normalize_persona(req.evolution)
    spoken_text = clean_text_for_tts(req.text, evolution=evolution)
    profile = TTS_VOICE_PROFILES[evolution]
    primary_voice = profile["voice"]
    rate = profile["rate"]
    pitch = profile["pitch"]

    async def audio_stream():
        yielded_any = False
        max_attempts = 2 if evolution == "ciel" else 1
        last_exc = None

        for attempt in range(1, max_attempts + 1):
            try:
                communicate = edge_tts.Communicate(
                    spoken_text,
                    primary_voice,
                    rate=rate,
                    pitch=pitch,
                )
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        yielded_any = True
                        yield chunk["data"]
                return
            except Exception as exc:
                last_exc = exc
                if yielded_any:
                    raise
                if evolution == "ciel" and attempt < max_attempts:
                    print(
                        f"[TTS Retry] {primary_voice} failed on attempt {attempt} ({type(exc).__name__}: {exc}); retrying once..."
                    )
                    await asyncio.sleep(0.25)
                    continue
                break

        if evolution == "ciel" and not yielded_any:
            print(
                f"[TTS Fallback] {primary_voice} failed after {max_attempts} attempts ({type(last_exc).__name__}: {last_exc}); falling back to en-US-AriaNeural"
            )
            fallback_comm = edge_tts.Communicate(
                spoken_text,
                "en-US-AriaNeural",
                rate="+10%",
                pitch="+14Hz",
            )
            async for chunk in fallback_comm.stream():
                if chunk["type"] == "audio":
                    yield chunk["data"]
        elif last_exc is not None:
            raise last_exc

    return StreamingResponse(audio_stream(), media_type="audio/mpeg")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)