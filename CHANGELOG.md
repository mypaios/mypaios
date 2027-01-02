# Changelog

All notable changes to MyPaiOS are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and version numbers follow the project's own display-version scheme (the app
shows `1.13.51.108`; git tags use the short form, e.g. `v1.13.51`).

Entries before the initial public release summarize the project's internal
build history (previously numbered `0.x`), condensed from the in-app "What's
New" changelog.

## [Unreleased] - since 2026-07-20

### Security
- **Chat and email text can no longer become page code.** The message renderer,
  the email reply editor, the calendar, notes, gallery, themes and group chat
  now escape or clean every outside text before it is shown.
- **Previews opened in their own tab are sandboxed**, so a generated page cannot
  reach your MyPaiOS data.
- **First password.** An unattended install writes the generated admin password
  to `data/first-login-password.txt` (readable by you only) instead of printing
  it in the log. The file is removed when you change the password.
- **Removing a user now erases their data too**: chats, documents, notes,
  calendar, mail summaries, memories, files and settings. Before, it stayed and
  would have shown up for a new user with the same name.
- A picture upload has to be a real picture, not only named like one.
- The Python and shell "Run" button now uses an admin-only endpoint without a
  shell command in between. Remote host names are checked more strictly.
- Scripts from a public CDN are pinned by version and checksum. The image
  helper servers accept calls from this computer only.
- For computers with more than one person: looking at another server over ssh, reading a project folder, coding windows, Mail Guard, the Telegram status and the Codex model commands are for admins only, and a server name can no longer be read as an ssh option. A model comparison needs a saved model address, as a normal chat does.
- For computers with more than one person: the activity log, the text shown in the Activity panel, the mail writing style and the videos made by AI are each person's own.
- New [PRIVACY.md](PRIVACY.md): what is kept and what can leave your computer.
- Word import uses mammoth 1.13.1 (was 1.8.0), in readable form.
- Updated `mcp`, Electron and the desktop build tools to versions without known
  security reports.

### Fixed
- **Restoring a backup that contains skills works again.** It stopped halfway,
  so the settings after the skills were not restored.
- The page no longer freezes when another panel is opened while Tasks is still
  closing.

### Removed
- **`claude-cli` and `gemini-cli` chat models.** Anthropic does not permit other
  apps to send requests through Claude plans, and Google restricts other
  software from using the Gemini CLI sign-in. Use an Anthropic or Gemini API key
  in Settings → Add Models. `codex-cli` and local models are unchanged.

### Added
- **Finds Ollama by itself** — on first start, a local Ollama is added and a
  sensible small model becomes the default. Turn it off with
  `OLLAMA_AUTODETECT=false`; run it again with "Find my models".
- **Starter cards** on the empty chat screen: research, ask about a file, work
  on code, compare models — or set up a model when there is none yet.
- **Small models** in the Local AI catalog: `granite4:3b` (2.1 GB),
  `qwen3.5:4b`, `lfm2.5:8b` and `gemma4:e2b`.
- **Headless** section in the README: the `paios` shell commands and the
  agent's headless browser. `playwright` is now listed in
  `requirements-optional.txt`.
- **Full feature reference** — a standalone page cataloguing all 13 feature
  areas, 51 named capabilities, and 108 individual details, each cited
  against the exact source file and line that implements it
  ([`feature-reference.html`](feature-reference.html)), linked from the
  homepage's "Built in public" numbers section.
- A short note on why the version number **1.13.51.108** carries resonance in
  Hindu tradition (the Rig Veda's "Ekam," Trayodashi, the Shakti Peethas, and
  the many traditional uses of 108) — framed as a discovered resonance in an
  ordinary incrementing build number, not a deliberate original design.

### Changed
- **Brand color is teal, red is only for errors** — in dark and light. A saved,
  untouched default theme moves over; custom themes are left alone.
- **Sidebar groups fold** — click a heading to open or close it; items sit
  indented under their heading and the app remembers your choice. Chats and
  Tools start open. A folded group shows a dot when something inside needs you.
- Even sidebar rows, readable text on colored buttons, and the π mark on every
  icon.

### Fixed
- Activity and Storage crashed on a fresh install (`psutil` was missing from
  `requirements.txt`).
- With `LOCALHOST_BYPASS=true`, the page did not know you were signed in.
- The headless browser gave a misleading error after one failed launch; it now
  says what to install.

### Removed
- All direct dollar-figure comparisons against ChatGPT/Claude/Gemini pricing
  (the $20/mo table, the "$3,600 over five years" math, the live cost
  ticker) from the homepage and README. Non-pricing comparisons — offline
  support, model choice, rate limits, open source — stay.
- The full ChatGPT/Claude/Gemini side-by-side comparison table, on both the
  homepage and README.

### Fixed
- **Stale UI in the Electron desktop shell.** The `/` route serving the app's
  HTML had no `Cache-Control` header at all, so Chromium fell back to
  heuristic caching for the entry document — unlike `/static/*.js/.css`,
  which already had a deliberate `no-cache` fix for this exact class of bug.
  A browser tab reloaded often mostly got away with it; the desktop shell's
  long-lived, never-cleared profile could keep serving a stale `index.html`
  indefinitely across restarts, so UI fixes that shipped fine never actually
  appeared in the app. Added `Cache-Control: no-store` to the HTML response,
  and the shell now also calls `session.clearCache()` on boot (previously it
  only cleared service-workers/cache-storage, which doesn't touch the HTTP
  disk cache) so existing installs pick up the fix immediately.

### Security
- Resolved all 106 open Dependabot alerts. Bumped `mcp` (pinned to `1.28.1`
  specifically — the earliest release with the WebSocket Host/Origin
  validation fix, GHSA-vj7q-gjh5-988w, that doesn't drop the
  `Server.list_tools()` API `mcp_servers/*.py` depends on; `2.0.0`+ removes
  it), `pypdf`, `cryptography`, `aiohttp`, `setuptools`, `pillow`
  (+`torchvision` to match), `pydantic-settings`, and `starlette`. Bumped the
  Electron desktop shell (`electron` 33→43.4.0, `electron-builder`
  25→26.15.7), which transitively resolved every `tar`/`js-yaml`/
  `ip-address`/`brace-expansion`/`form-data` alert too (`npm audit`: 0
  vulnerabilities). One critical `chromadb` alert dismissed as not
  applicable: it's a transitive dependency of `chromadb-client` that this
  app never runs as a server (only the embedded, in-process client), and no
  patched release exists upstream yet.

## [1.13.51.108] - 2026-07-20

### Initial public release

MyPaiOS — My Personal AI OS — published at
[github.com/mypaios/mypaios](https://github.com/mypaios/mypaios).

Highlights of what ships in this first public version:

- **Chat & agents** against any local or API model (Ollama, vLLM, llama.cpp,
  OpenRouter, OpenAI, GitHub Copilot), with tools, MCP servers, skills, and
  persistent memory. The assistant persona is **Pi**.
- **Cookbook** — hardware-aware model recommendations with one-click download
  and serving (built on llmfit).
- **Deep Research** — multi-step research runs with cited visual reports
  (adapted from Tongyi DeepResearch).
- **Compare** — side-by-side and blind multi-model testing.
- **Documents** — a multi-tab editor where AI assists rather than writes.
- **Email** — IMAP/SMTP with local AI triage (Mail Guard drafts only, never
  auto-sends), **Notes & Tasks**, and a CalDAV-aware **Calendar**.
- **Voice & video** — local speech-to-text (faster-whisper), TTS (Kokoro), and
  video analysis that turns clips into a timestamped, chat-able digest.
- **Crew** multi-agent orchestration and a **Code** tab with Plan / Act /
  Review / Research modes, detached server-side runs, and a universal Stop.
- **Local-first security posture** — auth on by default, admin-gated
  privileged tools, prompt-injection hardening for untrusted content, PWA
  mobile support, 2FA.

### Changed
- Product renamed to **MyPaiOS** (tagline: "My Personal AI OS") for the public
  release; the assistant persona remains **Pi**. Internal identifiers
  intentionally keep their historic `paios` names (see AGENTS.md).
- Documentation set rewritten for the public repository: README, CONTRIBUTING
  (DCO, `main`-based flow), SECURITY (GitHub Private Vulnerability Reporting),
  THREAT_MODEL, CODE_OF_CONDUCT, and issue/PR templates.

---

## Pre-public history (internal builds)

### 0.9.12 - 2026-07-20 — Two-layer brand + reorganized help
- Product/persona split introduced: the product name and the **Pi** assistant
  persona became distinct (~140 strings across app, login, desktop app, docs).
- Help guide reorganized to mirror the app sidebar; reads as pure app help.
- Chat polish: consistent hover action row, content-hugging bubbles,
  jump-to-latest arrow, old chats open at the newest message.

### 0.9.11 - 2026-07-19 — Complete help guide + PDF export
- In-app guide downloadable as a locally rendered PDF (`/help.pdf`).
- 6 new help sections (slash commands, personas & group chat, standing
  instructions, email, deep research, agent tool catalog); 23 sections
  deepened; 13 stale spots fixed after a feature-vs-docs audit.
- Uniform message actions (Copy/Edit/Regenerate), tidier menus.

### 0.9.10 - 2026-07-18 — Video analysis, CLI subscriptions & cost tracking
- Local video analysis: keyframes + speech transcript merge into a timestamped
  digest you can chat with; answers cite `[mm:ss]`; uploads up to 512 MB.
- CLI models: use Claude Code / Codex subscriptions as chat models, no API key.
- Cloud provider groundwork: 11 API presets and real per-message/per-chat cost
  tracking; local models stay free.
- New vision (qwen3-vl) and research model families; stability and UI fixes.

### 0.9.9 - 2026-06-16 — Agents panel simplified
- Cleaner agent cards with one-line summaries, state dots, and tighter
  schedule lines; duplicate-agent guard.

### 0.9.8 / 0.9.7 / 0.9.6 - 2026-06-15 — Deep Research reliability
- Visual Report opens in-app (fixed "Not authenticated" in new tabs).
- Per-step model routing: a fast model reads pages, the reasoner synthesizes —
  research completes in minutes instead of timing out.
- Robust web search client; research modes now change strategy, not just
  output; global and per-project standing-instruction files (`PI.md`).

### 0.9.5 / 0.9.4 / 0.9.3 - 2026-06-14..15 — Control, modes & accessibility
- Display size zoom (90-160%) and reduce-motion accessibility toggles.
- Activity tab became the universal Stop for anything running.
- Code tab modes: Plan (read-only) / Act / Review / Deep Research / Code.
- Code runs finish server-side even if the client disconnects; light activity
  log for fast triage; in-app help modal + live version badge.

### 0.9.2 / 0.9.1 - 2026-06-13..14 — Code agent + UX backlog burn
- Code tab upgraded to a Claude-Code-style agent: reads before editing,
  surgical edits, iterates until done, verifies its work; fixed the 422 error
  that broke Code chats.
- 52 micro-UX fixes (Esc closes modals, error toasts, per-account unread dots,
  bulk archive, and more).

### 0.9.0 - 2026-06-12 — Six major capabilities
- Mail Guard (local AI email triage for up to 40 accounts), Artifacts (live
  inline HTML/SVG/React preview), Voice mode, browser-use tool (Playwright),
  40 prebuilt agent templates, regrouped sidebar.

### 0.8.x - 2026-06-09..11 — Power features
- Crew multi-agent orchestration, Code Board (16 concurrent sessions),
  Activity & capacity monitor, Storage panel, vision chat, deep-think toggle,
  Telegram gateway.

### 0.7.x - 2026-06-05..08 — Automation & local stack
- Agents Hub scheduler, Local AI Hub (six modalities), drive-wide file search,
  Cookbook & Compare, interactive help guide, OCR for scanned PDFs, local
  image generation, Whisper STT + Kokoro TTS.

### 0.1 - 0.6 — Foundation (fork point: Odysseus MIT snapshot, 2026-06-05)
- Chat, sessions, RAG memory (ChromaDB), notes, tasks, calendar, multi-account
  email, connectors hub, Ollama local LLM pipeline.

[1.13.51.108]: https://github.com/mypaios/mypaios/releases/tag/v1.13.51
