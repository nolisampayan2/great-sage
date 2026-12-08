import os
from typing import Any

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
EXHAUSTED_MESSAGE = (
    "Notice. All computation cores are currently exhausted. Please try again shortly."
)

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


@app.post("/chat")
async def chat(req: ChatRequest):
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
                "messages": req.messages,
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
    communicate = edge_tts.Communicate(
        req.text,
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