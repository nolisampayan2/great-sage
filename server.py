import asyncio
from datetime import date
import os
import re
from typing import Any

from ddgs import DDGS
import edge_tts
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

load_dotenv()

PROVIDERS = [
    {
        "name": "Groq",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "model": "openai/gpt-oss-20b",
        "api_key": os.getenv("GROQ_API_KEY", "").strip(),
        "extra_headers": {},
    },
    {
        "name": "Google AI Studio",
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "model": "gemini-3.5-flash-lite",
        "api_key": os.getenv("GEMINI_API_KEY", "").strip(),
        "extra_headers": {},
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
    },
]

REQUEST_TIMEOUT_SECONDS = 25.0
SEARCH_TIMEOUT_SECONDS = 8.0
EXHAUSTED_MESSAGE = (
    "Notice. All computation cores are currently exhausted. Please try again shortly."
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

app = FastAPI()

# Allow your localhost/great-sage page to call this server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    messages: list[dict[str, Any]]


class TTSRequest(BaseModel):
    text: str
    voice: str = "en-US-AriaNeural"  # Calm, natural female neural voice
    rate: str = "-4%"                # Slightly measured, analytical pace
    pitch: str = "+2Hz"              # Clean, cool tone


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


def clean_text_for_tts(text: str) -> str:
    """Keep spoken TTS natural by replacing markdown links with labels and removing raw URLs."""
    cleaned = MD_LINK_PATTERN.sub(r"\1", text)
    cleaned = URL_PATTERN.sub("", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned or text


@app.post("/chat")
async def chat(req: ChatRequest):
    messages = [dict(m) for m in req.messages]
    query, is_slash_search = extract_search_query(messages)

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


@app.post("/tts")
async def generate_tts(req: TTSRequest):
    spoken_text = clean_text_for_tts(req.text)
    communicate = edge_tts.Communicate(
        spoken_text,
        req.voice,
        rate=req.rate,
        pitch=req.pitch,
    )

    async def audio_stream():
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                yield chunk["data"]

    return StreamingResponse(audio_stream(), media_type="audio/mpeg")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)