# Great Sage — Local AI Assistant

A local, anime-inspired AI assistant (*Great Sage / Raphael*) featuring a deep-space starfield UI, an interactive layered HTML5 Canvas + SVG golden magic circle, real-time audio-reactive voice resonance, and a resilient multi-provider LLM backend with live web search, file/screenshot appraisal, persistent memory, and local Windows PC controls.

---

## Architecture & Tech Stack

### Frontend (`index.html`)
- **Zero-framework single-file UI:** Vanilla HTML, CSS, and JavaScript with no external image assets.
- **Layered Magic Circle & Cosmic Void:** Procedural SVG concentric rune rings + glowing golden-white dodecagon core sandwiched between dual HTML5 Canvases (`#orbCanvasBack` / `#orbCanvasFront`) over a 3-layer animated space starfield (`#bgCanvas`) with shooting stars and golden HUD framing.
- **Hero ↔ Chat Transition:** Enlarged, centered hero orb on load that smoothly glides and docks to the top (`chat-active`) on first message, with a borderless anime subtitle feed (`Notice.` / `Answer.` / `Report.` gold keyword highlighting + markdown rendering) and a frosted glass pill input bar.
- **Web Audio API & Voice Input:**
  - `AnalyserNode` (`fftSize = 256`) sampled pre-reverb for real-time **Voice Resonance** orb pulsing.
  - Synthesized stereo `ConvolverNode` reverb (~18% wet mix) for an ethereal vocal acoustic space.
  - Synthesized 3-harmonic Web Audio bell chime when countdown timers complete.
  - Browser Web Speech API (`SpeechRecognition`) for microphone input (`🎙️ Speak`), plus automatic `window.speechSynthesis` fallback if the local TTS server is offline.
- **Inline SVG Favicon:** High-contrast `64×64` obsidian-and-gold magic circle data URI in `<head>`.

### Backend (`server.py`)
- **Server:** Python + FastAPI + Uvicorn (`http://127.0.0.1:8000`).
- **Neural TTS (`POST /tts`):** Microsoft Edge-TTS (`en-US-AriaNeural`, `rate="-4%"`, `pitch="+2Hz"`) streamed as `audio/mpeg`, with automatic URL/markdown stripping for natural speech.
- **Automatic Multi-Provider LLM Fallback (`POST /chat`):** Requests route through an ordered OpenAI-compatible provider chain (25s timeout per provider), automatically failing over on HTTP `429`, `5xx`, or network/timeout errors:

| Priority | Provider | Model | Vision Support |
| --- | --- | --- | --- |
| Primary | **Groq** | `openai/gpt-oss-20b` | Text only |
| Backup 1 | **Google AI Studio** | `gemini-3.5-flash-lite` | Yes (Multimodal) |
| Backup 2 | **OpenRouter** | `openrouter/free` | Yes (Multimodal) |

---

## Unique Skills & Command Reference

### 1. Voice Resonance
| Control / Feature | Behavior |
| --- | --- |
| `Voice: ON / OFF` | Toggles Edge-TTS playback and cancels active speech immediately when turned off. |
| `🎙️ Speak` | Captures spoken prompts via Chrome/Edge Web Speech API and submits automatically. |
| Real-Time Audio Reactivity | Core scale (+0%–12%), halo glow, light beams, and ring energy pulse in sync with spoken syllables. |

### 2. All of Creation (Live Web Search)
Powered by `ddgs` (async via `asyncio.to_thread`, 8s timeout, safe fallback if unavailable).

| Trigger | Example |
| --- | --- |
| Explicit slash command | `/search latest FastAPI release` |
| Automatic live-info keywords | Messages containing `latest`, `news`, `weather`, `today`, `price`, `current`, `score`, `who won`, `2026`, `search`, `look up`, `forecast`, `trending`, etc. |

### 3. Appraisal (Vision & Document Analysis)
Attach files up to **5 MB** via **Drag & Drop** anywhere onto the window, the **paperclip button** in the input bar, or **`Ctrl+V` clipboard paste** for screenshots. Submitting an attachment with an empty text box automatically sends `"Appraise this."`.

| Target Type | Supported Formats | Processing Path |
| --- | --- | --- |
| Images & Screenshots | `.png`, `.jpg`, `.jpeg`, `.webp` | Multimodal `image_url` routed directly to vision providers (**Google AI Studio `gemini-3.5-flash-lite`** → **OpenRouter `openrouter/free`**). |
| PDF Documents | `.pdf` | Text extracted via `pypdf.PdfReader` (truncated safely to 12,000 chars) and analyzed by the normal provider chain. |
| Code & Text Files | `.py`, `.js`, `.ts`, `.html`, `.css`, `.json`, `.md`, `.txt`, `.csv`, `.yaml`, `.sql`, `.log`, etc. | UTF-8 decoded (truncated safely to 12,000 chars) and analyzed by the normal provider chain. |

### 4. Archive (Long-Term Memory)
Stored locally in `memory.json` (deduplicated, capped at 50 entries) and injected as system context across Groq, Google AI Studio, and OpenRouter. Direct Archive commands execute locally with zero API calls.

| Action | Triggers / Examples |
| --- | --- |
| Save fact | `/remember ...`, `remember ...`, `remember that ...`, `remember: ...`, `please remember ...`, `don't forget ...`, `save to archive: ...` (non-questions) |
| Auto-capture | Quietly records short (`<= 180` chars) non-question statements starting with `my name is `, `call me `, `i am building `, `i'm building `, `im building `, `i am working on `, `i'm working on `, `im working on `, `my project is `, `my current project is `, `my tech stack is `, `i prefer ` |
| List memories | `/memories`, `/archive`, `what do you remember`, `list memories`, `show archive`, `check archive` |
| Forget by keyword | `/forget <keyword>`, `forget <keyword>`, `forget about <keyword>`, `remove from archive <keyword>` |
| Wipe Archive | `/clear-archive`, `clear archive`, `wipe archive` |

### 5. Command (PC Control, System Diagnostics & Spoken Timers)
Executed locally with zero LLM calls when matched.

| Sub-Skill | Triggers / Examples | Behavior |
| --- | --- | --- |
| **System Diagnostics** | `/status`, `pc status`, `pc stats`, `system status`, `check cpu`, `check ram`, `cpu usage`, `ram usage`, `battery` | Reports live CPU load, RAM usage, `C:` drive usage, and battery status via `psutil`. |
| **Spoken Timers** | `/timer 10s stretch`, `set a 5 minute timer for coffee`, `set timer for 1 hour 30 minutes`, `timer 30 seconds`, `remind me in 2 minutes to check the build` | Waits for Great Sage's initialization speech to finish, displays a live monospace `COUNTDOWN:` HUD beneath `.status`, plays a synthesized Web Audio chime at `00:00`, and announces completion aloud. |
| **Cancel Timers** | `/cancel-timers`, `cancel timer`, `cancel timers` | Terminates all active countdowns and hides the countdown HUD. |
| **Safe App & Site Launcher** | `/open <target>`, `open <target>`, `launch <target>` | Launches only approved Windows apps/sites from `LAUNCH_WHITELIST` (unlisted `open` prompts safely fall through to chat). |

**Approved `LAUNCH_WHITELIST` Targets:**

| Command Target | Action |
| --- | --- |
| `vscode`, `vs code` | Launches VS Code (`code`) |
| `chrome` | Launches Google Chrome (`start chrome`) |
| `calculator`, `calc` | Launches Windows Calculator (`calc.exe`) |
| `notepad` | Launches Notepad (`notepad.exe`) |
| `task manager` | Launches Task Manager (`taskmgr.exe`) |
| `file explorer`, `explorer` | Launches File Explorer (`explorer.exe`) |
| `terminal`, `powershell` | Launches Windows Terminal (`wt.exe`, falls back to `powershell.exe`) |
| `github` | Opens `https://github.com` |
| `youtube` | Opens `https://www.youtube.com` |

---

## Windows Desktop App Mode

Great Sage includes a native Windows desktop mode (`desktop.py` + `GreatSage.bat`) powered by `pywebview`, `pystray`, `pynput`, and `pillow` — **no XAMPP or external web server required**.

- **One-Click Launch (`GreatSage.bat`):** Double-click `GreatSage.bat` (or pin a shortcut to your desktop/taskbar) to launch Great Sage cleanly with no console window, complete with the custom multi-size golden `great_sage.ico` window, taskbar, and tray icon.
- **Global Summon Hotkey (`Ctrl + Alt + G`):** Press **`Ctrl + Alt + G`** from any app to summon Great Sage as a centered, always-on-top compact floating Magic-Circle HUD (`680×460`). Press **`Ctrl + Alt + G`** again to hide her back to the tray.
- **`Expand` / `Compact` Toggle:** Click the top-right **Expand** button inside the desktop HUD to switch between the compact floating HUD (`680×460`) and a full workspace window (`1120×760`), or use Windows' native maximize button (`□`).
- **Background System Tray Mode:** Clicking the window's `X` button hides Great Sage quietly to the Windows system tray while keeping timers and the local backend running. Click the golden tray icon to summon, or right-click → **Quit Great Sage** to exit completely.
- **Live Screen Appraisal (`appraise my screen` / `/screen`):** Ask *"appraise my screen"*, *"what's on my screen"*, *"look at my screen"*, or `/screen` — Great Sage automatically hides her HUD for `0.4s`, captures an unobstructed screenshot of whatever app is behind her, pops back up, and analyzes it with vision AI (Google AI Studio → OpenRouter).

---

## Setup & Running Locally

### Prerequisites
- **Python 3.10+**
- **Desktop Mode:** No web server needed (`server.py` serves `index.html` directly at `http://127.0.0.1:8000/`).
- **Optional Browser Mode:** XAMPP (Apache) or any local static server if you prefer opening `http://localhost/great-sage/` in Chrome/Edge.

### Step-by-Step Setup
1. **Clone the repository:**
   ```bash
   git clone https://github.com/nolisampayan2/great-sage.git
   cd great-sage
   ```

2. **Install Python dependencies** (includes `fastapi`, `uvicorn`, `httpx`, `python-dotenv`, `edge-tts`, `ddgs`, `pypdf`, `psutil`, `pydantic`, `pywebview`, `pillow`, `pystray`, and `pynput`):
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure API keys:**
   Copy `.env.example` to `.env` and fill in at least one provider key (adding all three enables full automatic fallback + vision/screen appraisal):
   ```env
   GROQ_API_KEY=your_groq_api_key_here
   GEMINI_API_KEY=your_google_ai_studio_api_key_here
   OPENROUTER_API_KEY=your_openrouter_api_key_here
   ```

4. **Launch Great Sage:**
   - **Windows Desktop App (Recommended):** Double-click `GreatSage.bat` or run:
     ```bash
     python desktop.py
     ```
   - **Browser Mode:** Run `python server.py` and open `http://127.0.0.1:8000/` (or `http://localhost/great-sage/` via XAMPP).

---

## Privacy & Security
- **API keys stay on the backend:** `index.html` never holds or transmits API keys; all LLM requests are proxied through `server.py`.
- **Git-ignored secrets & personal data:** Both `.env` (API keys) and `memory.json` (your personal Archive entries) are excluded in `.gitignore` so they are never tracked or pushed to GitHub.
- **Strict launcher whitelist:** The `Command` launcher only executes entries explicitly defined in `LAUNCH_WHITELIST` inside `server.py`.
