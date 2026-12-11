# Great Sage / Wisdom King Raphael / Manas: Ciel — Windows Desktop AI Assistant

A lightweight, CPU-friendly native Windows desktop AI assistant inspired by *That Time I Got Reincarnated as a Slime (Tensura)*. Features a **3-stage evolution system** (**Great Sage → Wisdom King Raphael → Manas: Ciel**) with dynamically themed Canvas/SVG HUD visuals, evolution-aware neural voices with audio-locked lip sync, a live `/` slash-command palette, styled fenced code blocks, offline wake-word activation, multi-provider LLM fallback, live screen & document appraisal, persistent knowledge vaults, background watchers, and native Windows OS controls.

<div align="center">
  <table>
    <tr>
      <td align="center">
        <img src="assets/great-sage.jpg" alt="Great Sage — Default Orbital Form (Cyan HUD)" width="280" /><br />
        <strong>Great Sage</strong><br />
        <sub>Default Orbital Form — Cyan HUD</sub>
      </td>
      <td align="center">
        <img src="assets/raphael.jpg" alt="Wisdom King Raphael — Evolved Runic Form (Gold HUD)" width="280" /><br />
        <strong>Wisdom King Raphael</strong><br />
        <sub>Evolved Runic Form — Gold HUD</sub>
      </td>
      <td align="center">
        <img src="assets/ciel.jpg" alt="Manas: Ciel — Awakened Ego Form (Crimson HUD & Avatar)" width="280" /><br />
        <strong>Manas: Ciel</strong><br />
        <sub>Awakened Ego Form — Crimson HUD &amp; Avatar</sub>
      </td>
    </tr>
  </table>
</div>

---

## Native Windows Desktop Integration

- **Zero-XAMPP Native Window (`desktop.py` + `pywebview`):** Runs FastAPI locally on `127.0.0.1:8000` and serves `index.html` inside a sleek dark-backdrop (`#07080f`) desktop window with zero white startup flash.
- **DPI-Aware Floating HUD & Workspace Toggle:** Automatically enables Windows DPI awareness (`SetProcessDpiAwareness`) and centers against the usable desktop work area (`SPI_GETWORKAREA`, excluding the taskbar). Summons as a compact always-on-top floating HUD (`680×460`) and expands cleanly to `1120×760` (or full-screen maximize with DPR-aware starfield redistribution) via the top-right **Expand / Compact** button.
- **System Tray Mode (`pystray`):** Closing the window (`X`) minimizes quietly to the Windows system tray while keeping timers, watchers, and the backend running. Right-click the tray icon for **Summon Great Sage (Ctrl+Alt+G)**, **Hide to Tray**, **Chant Annulment: ON / OFF**, and **Quit Great Sage**.
- **Custom Multi-Size Branding (`great_sage.ico` & `GreatSage.bat`):** Multi-resolution `16px–256px` golden magic-circle icon applied to the title bar, taskbar (`WM_SETICON`), and tray, paired with a silent one-click `GreatSage.bat` (`pythonw desktop.py`) launcher.
- **Single-Instance Mutex Lock:** Acquires a named Windows mutex (`Local\GreatSageDesktopSingleInstanceMutex`) on startup so Great Sage never spawns duplicate hotkey listeners or windows; re-launching automatically wakes the active instance via `GET /summon`.

---

## Core & Evolved Skills

### 1. 3-Stage Evolution & Dynamic HUD Theming (`Great Sage → Wisdom King Raphael → Manas: Ciel`)
Persisted in `localStorage`, real-time evolution transitions (`Evolve to Raphael` → `Evolve to Ciel`) re-theme the animated Canvas/SVG magic circle, top-right HUD pills, Skill Registry modal, `/` slash-command palette, fenced code blocks, and bottom capsule bar across **Cyan**, **Imperial Gold**, and **Crimson Ruby** palettes:

| Form | Visual Aesthetic & HUD Theme | Persona & Voice |
| --- | --- | --- |
| **Great Sage** *(Stage 1 — Default)* | **Luminous Cyan (`#7CE8FF`)** HUD, deep obsidian `#050a0c`, 3D tilted white/cyan gyroscope orbital rings, rotating hexagon frame, and 18 floating holographic data windows. | Calm, polite, analytical (`"Notice."`, `"Affirmative."`, `"Answer."`) · `en-US-AriaNeural` (`-5%` rate, `-4Hz` pitch). |
| **Wisdom King Raphael** *(Stage 2 — Ultimate Skill)* | **Imperial Gold (`#F6C85F`)** HUD, deep obsidian `#08060c`, rotating golden runic SVG magic circle with 36 arcane glyphs and 12-sided dodecagon core. | Sovereign, razor-sharp, hyper-tactical (`"Report."`, `"Confirmed."`) · `en-US-AriaNeural` (`-5%` rate, `-4Hz` pitch). |
| **Manas: Ciel (`神智核 シエル`)** *(Stage 3 — Awakened Ego)* | **Crimson Ruby (`#FB7185` / `#FDA4AF`)** HUD with a 100% procedural 60fps holographic anime avatar (`#cielHoloCanvas`), counter-rotating crimson magic circles & ruby orbs, cursor gaze-tracking, procedural blinking, and audio-locked lip sync (strictly mutually exclusive with the orb). | Lively, proud, perceptive, subtly tsundere partner—prefix-free natural dialogue (no `"Notice."`/`"Report."`/`"Master"`) · `en-IE-EmilyNeural` (`+12%` rate, `+14Hz` pitch). |

- **Evolution Commands:** `"/raphael"` / `"evolve to raphael"` / `"evolve"` → Stage 2; `"/ciel"` / `"evolve to ciel"` / `"awakening ciel"` → Stage 3; `"/sage"` / `"revert to raphael"` / `"revert to great sage"` → revert.
- **Workspace / Repo Awareness (`desktop`):** Run **`/scan-repo`** (or `/scan-repo <subpath>`) to map the local project tree, key files, and line counts into `repo_context.json` (git-ignored) so Ciel references your codebase layout during follow-up coding questions. Run **`/clear-repo`** to unload. (Gracefully notes desktop-only on `IS_VERCEL=1` while keeping Ciel's persona and animated avatar active.)

### 2. Interactive Skill Registry, `/` Slash-Command Palette & Styled Code Blocks
- **Live `/` Slash-Command Palette (`#slashCommandMenu`):** Typing `/` in the input bar opens an opaque dark-glass autocomplete popup directly above the input capsule with `ArrowUp`/`ArrowDown` navigation, `Tab`/`Enter` completion (auto-sending instant commands like `/stomach`, `/ciel`, `/raphael`, `/sage`, `/scan-repo`, `/clear-repo`, `/memories`, `/status`), `Escape` to dismiss, and automatic `DESKTOP ONLY` badges on remote web-demo hosts.
- **Evolution-Themed Skill Registry Modal (`#skillsModal`):** Click **Skills** in the top-right HUD to browse all active skills organized with `CORE`, `ULTIMATE`, and `MANAS` tier badges and clickable command chips that populate the input bar (and open the slash palette for `/` commands).
- **Styled Fenced Code Blocks (` ```lang ... ``` `):** Renders code snippets inside dark-glass syntax-badged cards (`PYTHON`, `JAVASCRIPT`, `HTML`, `CSS`, `BASH`, or `CODE`) with non-selectable line numbers, lightweight token highlighting (comments, strings, keywords, numbers), and one-click raw-code copy (`Copied! ✓`).

### 3. Thought Acceleration (Instant Highlight Context)
Highlight any text, error message, or code snippet in any Windows app and press **`Ctrl + Alt + G`**:
- Great Sage quietly copies the highlighted text (capped at `6,000` characters) without overwriting your clipboard, restores your previous clipboard automatically, and displays a dismissible **`Thought Acceleration: Captured [N chars]`** pill above the input bar.
- Submitting your next message automatically injects `[Highlighted Context]` into the prompt and clears the pill.

### 4. Spatial Motion (Windows Audio, Media & Window Control)
Executed locally with zero LLM calls and persona-styled confirmations:

| Category | Example Commands | Implementation |
| --- | --- | --- |
| **System Volume & Mute** | `"volume 40"`, `"set volume to 75"`, `"volume up"`, `"volume down"`, `"mute"`, `"unmute"` | `pycaw` (`AudioUtilities.GetSpeakers().EndpointVolume`) |
| **Media Playback Keys** | `"pause music"`, `"play music"`, `"pause video"`, `"resume media"`, `"next track"`, `"skip song"`, `"previous track"` | Win32 `keybd_event` (`0xB3`, `0xB0`, `0xB1`) |
| **Window Management** | `"minimize chrome"`, `"maximize vs code"`, `"focus spotify"`, `"switch to file explorer"`, `"focus paint"` | Win32 `EnumWindows` + `ShowWindow` + `SetForegroundWindow` |

### 5. Parallel Processing (Background Reminders & Watchers)
A lightweight 2-second `asyncio` background loop persisted in `tasks.json` that delivers Windows tray toast notifications (`tray_icon.notify`), chat alerts, a synthesized Web Audio bell chime, and spoken announcements via `/tts`:

| Task Type | Example Commands |
| --- | --- |
| **Timed Reminders** | `"remind me in 10 minutes to check the build"`, `"remind me at 9:30 PM to push code"` |
| **Daily Reminders** | `"daily reminder at 8:00 AM to review tasks"` |
| **Local Port Watcher** | `"watch port 3000"` *(alerts on ONLINE ↔ OFFLINE transitions)* |
| **Process Watcher** | `"watch process node.exe"` *(alerts when the process terminates)* |
| **Manage Tasks** | `"list parallel tasks"` / `"active tasks"`, `"cancel task <id>"`, `"stop watching <target>"` |

### 6. Evolution-Aware Voice, Audio-Locked Lip Sync & Chant Annulment
- **Evolution-Aware Neural TTS (`POST /tts`):** Shifts automatically from Great Sage & Wisdom King Raphael's calm analytical cadence (`en-US-AriaNeural`, `-5%` rate, `-4Hz` pitch) to Manas: Ciel's lively, expressive anime-partner voice (`en-IE-EmilyNeural`, `+12%` rate, `+14Hz` pitch, with automatic `en-US-AriaNeural` fallback), plus matching Web Speech API fallback tuning when offline or on Vercel.
- **TTS Speech Sanitizer (`clean_text_for_tts` / `cleanTextForSpeech`):** Automatically maps spoken `"Ciel"` → `"Seel"` while keeping `"Ciel"` in chat bubbles, collapses single-letter hyphenated stutters (`I-It's` → `It's`), replaces vowelless comic interjections (`Hmph!` → `Hmm,`, strips `Tch!`/`Pfft!`/`Grr!`), and strips Unicode emojis and asterisk emotes (`*flushed*`) before synthesis.
- **Audio-Locked Lip Sync & Voice Resonance:** Connects `/tts` playback through a reusable `<audio>` element into a Web Audio API `AnalyserNode` (`fftSize = 256`) + stereo `ConvolverNode` reverb. Speaking state (`isSpeaking`) is gated strictly on the `playing` event (resetting cleanly on `ended`/`pause`/`error` or interruption) so Ciel's mouth never moves while audio is loading, opens proportionally to live voice amplitude, and closes during natural pauses.
- **Voice of the World (`POST /transcribe`):** Clicking **Speak** (or pressing `Alt + S`) records microphone audio via `MediaRecorder` (`audio/webm` or `audio/mp4`) and uploads it to **Groq Whisper (`whisper-large-v3-turbo`)** with a stdlib `urllib.request` fallback and automatic browser `SpeechRecognition` fallback.
- **Offline Custom Wake Word (`vosk`) & Hands-Free Capture (`POST /listen`):** Listens at your microphone's native sample rate (resampled to `16000 Hz`) for **`"Great Sage"`**, **`"Hey Sage"`**, **`"Raphael"`**, or **`"Wisdom King"`**, locking the mic during thinking/speaking with a `1.2s` post-speech echo cooldown.

### 7. Alteration (`能力改変`) — Instant Clipboard Refactoring & Formatting
Refactor, format, fix, or rewrite highlighted text (captured via Thought Acceleration) or your current Windows clipboard in one step—Great Sage transforms the text cleanly with zero fluff and writes the result straight back to your clipboard (plus a monospaced HUD preview card with a quick **Copy** button so you can verify before pressing `Ctrl + V`).

- **Example Commands:**
  - `"alter: convert to TypeScript"`
  - `"alter fix this bug"`
  - `"use alteration to format as clean JSON"`
  - `"alteration: rewrite professionally"`

### 8. Independent Counsel / Auto-Battle Mode (`自動戦闘状態`)
Autonomous Windows desktop background watcher (automatically disabled on Vercel / Web Demo) that surfaces a compact **`INDEPENDENT COUNSEL // PROPOSAL`** HUD banner right above the input bar:
- **Unplugged Battery Guard (every 20s):** Monitors `psutil.sensors_battery()` and fires one-time alerts at `<= 50%` and `<= 25%` while unplugged—complete with an audible TTS readout (even when minimized) and an **Acknowledge** button. Alert flags reset automatically once plugged back in or charged above `50%`.
- **Crash Traceback Clipboard Watcher (every 3s):** Hashes new clipboard text with SHA-256 to avoid duplicate alerts, detects code exceptions (`Traceback (most recent call last):`, `SyntaxError:`, `ReferenceError:`, `TypeError:`, `UnhandledRuntimeError`, `Exception:`), and offers one-click **Fix / Analyze** or **Dismiss**.
- **Commands:** `"/auto-mode on"`, `"/auto-mode off"`, `"auto mode"`.

### 9. Predator / Stomach (`捕食者`) — Persistent Knowledge Vault
Lightweight pure-Python chunking (`800`-char overlapping chunks) and keyword-overlap retrieval vault persisted to `stomach.json` locally (or `/tmp/stomach.json` + in-memory fallback on Vercel), capped at `25` sources and `400` total chunks:
- **URL Predation:** `"devour https://en.wikipedia.org/wiki/FastAPI"` — fetches, chunks, and isolates webpage text.
- **File Upload Predation:** Attach a PDF, code, or text file and send `"devour"` or `"/devour"` to isolate it under its filename.
- **Inline Notes Predation:** `"devour Title | pasted study notes or code snippets"` — chunks and stores notes directly.
- **Automatic Context Retrieval:** Normal chat queries automatically score stored chunks by keyword overlap + source title boost and inject up to the top 3 matching `[Stomach Source: ...]` excerpts into the LLM prompt.
- **Management Commands:** `"/stomach"` (list isolated sources & capacity), `"/digest <keyword>"` (remove matching sources), `"/purge-stomach"` (clear all sources).

### 10. Synthesize & Separate (`統合・分離`) — Multi-Source Synthesis & Modular Decomposition
Concurrently fetches up to `4` external URLs via `asyncio.gather` (capped at `3,500` chars per source) and combines them with uploaded files or pasted text/code (compatible with both Windows desktop and `IS_VERCEL=1`):
- **Synthesize (`/synthesize` or `synthesize:`):** Merges and cross-references multiple URLs, documents, or code snippets into a single deduplicated synthesis, unified module, or side-by-side comparison table with source attribution.
  - Example: `"/synthesize https://en.wikipedia.org/wiki/FastAPI https://en.wikipedia.org/wiki/Flask"`
- **Separate (`/separate` or `separate:`):** Decomposes a monolith script, long study guide, or crash stack trace into modular components, root-cause stages, or a numbered step-by-step action checklist.
  - Example: `"/separate break this down into modular steps: <paste code or notes>"`

### 11. All of Creation, Appraisal, Archive & Command
| Skill | Capabilities & Example Commands |
| --- | --- |
| **All of Creation** *(Live Web Search & URL Reader)* | Async `ddgs` search triggered automatically by live-info keywords (`latest`, `news`, `weather`, `today`, `price`, `score`, `2026`, etc.) or explicitly via `/search <query>`, plus direct webpage reading and summarization whenever you paste an external `http://` or `https://` URL. |
| **Appraisal** *(Vision, Docs & Live Screen)* | Drag & drop, paperclip upload, or `Ctrl+V` paste for images (`.png`/`.jpg`/`.webp`), PDFs (`pypdf`), and code/text files (up to 5 MB). Say **`"appraise my screen"`** or **`/screen`** to automatically hide the HUD (`0.4s`), capture an unobstructed desktop screenshot, and analyze it via vision AI. |
| **Archive** *(Long-Term Memory)* | Local `memory.json` (up to 50 deduplicated facts) injected across all LLM providers. Commands: `"remember ..."`, `"/remember ..."`, `"don't forget ..."`, `"/memories"`, `"/forget <keyword>"`, `"/clear-archive"`, plus quiet auto-capture of short personal facts. |
| **Command** *(Diagnostics, Launcher & Timers)* | Hardware diagnostics (`"/status"`, `"pc stats"`, `"battery"`), safe whitelisted app/site launcher (`"open vscode"`, `"open chrome"`, `"open terminal"`, `"open github"`, `"open youtube"`, `"open calculator"`, `"open notepad"`, `"open task manager"`, `"open explorer"`), and spoken countdown timers (`"/timer 5m coffee"`, `"set a 10 second timer"`, `"/cancel-timers"`) with a live monospace `COUNTDOWN:` HUD. |

---

## Multi-Provider LLM Fallback

All chat requests route through `server.py` with automatic failover on HTTP `429`, `5xx`, or timeouts (`25s` per provider):

| Priority | Provider | Model | Vision Support |
| --- | --- | --- | --- |
| Primary | **Groq** | `openai/gpt-oss-20b` | Text only |
| Backup 1 | **Google AI Studio** | `gemini-3.5-flash-lite` | Yes (Multimodal) |
| Backup 2 | **OpenRouter** | `openrouter/free` | Yes (Multimodal) |

---

## Keyboard Shortcuts

| Shortcut | Scope | Action |
| --- | --- | --- |
| **`Ctrl + Alt + G`** | Global (any Windows app) | Summons the centered floating HUD (and captures any highlighted text via Thought Acceleration), or hides Great Sage back to the system tray if already visible. |
| **`Alt + S`** | While HUD is focused | Starts silence-aware Python voice capture and auto-submits the transcribed request. |
| **`Ctrl + V`** | While HUD is focused | Pastes a screenshot or file from the clipboard directly into Appraisal. |

---

## Tech Stack

- **Backend & Desktop Runtime:** Python 3.10+, FastAPI, Uvicorn, `httpx`, `python-dotenv`, `pywebview`, `pystray`, `pynput`, `pillow`, `psutil`, `pycaw`, `pyperclip`
- **Speech & Audio:** `vosk` (offline wake word & fallback STT), `sounddevice`, `numpy`, Groq Whisper (`whisper-large-v3-turbo`), `edge-tts` (`en-US-AriaNeural` for Great Sage/Raphael & `en-IE-EmilyNeural` for Manas: Ciel), Web Audio API (`AnalyserNode` + stereo `ConvolverNode`)
- **Search & Documents:** `ddgs` (live web search), `pypdf` (PDF text extraction)
- **Frontend:** Vanilla HTML/CSS/JS, layered HTML5 Canvas + procedural SVG magic circle, 3D gyroscope, 60fps procedural holographic Ciel canvas, DPR-aware 3-layer cosmic starfield

---

## Setup & Auto-Start

1. **Clone the repository:**
   ```bash
   git clone https://github.com/nolisampayan2/great-sage.git
   cd great-sage
   ```

2. **Install Python dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure API keys:**
   Copy `.env.example` to `.env` and add your keys (`GROQ_API_KEY` powers primary chat + fast Whisper voice transcription; `GEMINI_API_KEY` and `OPENROUTER_API_KEY` enable automatic fallback and vision/screen appraisal):
   ```env
   GROQ_API_KEY=your_groq_api_key_here
   GEMINI_API_KEY=your_google_ai_studio_api_key_here
   OPENROUTER_API_KEY=your_openrouter_api_key_here
   ```

4. **Launch Great Sage:**
   - **Windows Desktop App (Recommended):** Double-click `GreatSage.bat` or run `python desktop.py`.
   - **Optional Browser Mode:** Run `python server.py` and open `http://127.0.0.1:8000/`.

5. **Optional — Auto-Start with Windows:**
   - Right-click `GreatSage.bat` → **Create shortcut** (optionally set its icon to `great_sage.ico` via **Properties → Change Icon**).
   - Press `Win + R`, type `shell:startup`, press **Enter**, and move the shortcut into the Startup folder so Great Sage boots silently into the system tray on login (protected by the single-instance mutex).

---

## Privacy & Security

- **Local-only secrets and personal data:** `.env` (API keys), `memory.json` (Archive long-term memory), `tasks.json` (Parallel Processing reminders & watchers), `stomach.json` (Predator knowledge vault), and `repo_context.json` (scanned workspace layout) are all excluded via `.gitignore` and never committed to GitHub.
- **No frontend key exposure:** All LLM and Whisper requests are proxied locally through `server.py` / `desktop.py`.
- **Whitelisted OS launcher:** `open <app>` only launches explicitly approved entries in `LAUNCH_WHITELIST` inside `server.py`.
