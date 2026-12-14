# Shotz.ai — Mobile-First AI Broadcast & Viral Director Engine

> **Make your videos come to life.** Turn ordinary phone videos into broadcast-grade sports coverage, guitar chord overlays, illustrated anime reels, and auto-cut highlight clips — directed by voice or chat.

Built for **iQOO Builders Cup**.

## What It Does
1. **Mobile-First Showcase & Capture**: Shoot straight from your phone camera (`capture="environment"`), upload a recording, load the included real pickleball match (`samples/pickleball-demo.mp4`), or test the Livestream Highlight Clipper adapter.
2. **Real Computer Vision + Audio Transient Pipeline**:
   - **OpenCV MOG2** subject tracking extracts normalized player/performer bounding boxes and motion energy curves.
   - **16kHz PCM Audio Onset Detection (FFmpeg + NumPy)** detects paddle-hit spikes in sports or strum onsets + **FFT chromagram chord estimation** in Guitar mode.
3. **DaVinci-Style Live Building Multi-Track NLE Timeline**:
   - Watch tracks (`V1 SOURCE`, `V2 CV VISION`, `V3 AI DIRECTOR`, `A1 AUDIO PCM`, `CLIPS AUTO-CUTS`) populate live as detections complete.
   - Click any event or clip to jump playhead, inspect confidence/provenance (`cv_motion_audio` vs `user_correction`), or edit scoreboard values.
4. **Voice & Chat AI Director (Claude API + Deterministic Local Fallback)**:
   - Speak via Web Speech mic or type natural-language prompts (e.g., *"Make this ESPN pro broadcast with 0.5x slow-mo on the net smash"*, *"Turn on illustrated comic anime style and cut 9:16 viral shorts"*, *"Show Am F C G guitar chord diagrams"*).
   - Emits a structured `DirectorPlan` JSON that updates live Canvas HUD overlays, CSS/OpenCV filters, playback speed-ramps, and FFmpeg exports.
5. **Real H.264 Broadcast & Highlight Rendering**:
   - Renders `processed_broadcast.mp4` (with optional Illustrated Comic edge-inking shader, ESPN/Neon/16mm LUTs, scoreboard, lower-thirds, and audio preserved) plus individual **16:9** and **9:16 vertical Reels/Shorts** clips.

## Architecture & Transparency
- **Browser / On-Device Layer**: WebGL/Canvas real-time overlay rendering, CSS filter preview, Web Speech API voice capture, responsive mobile NLE UI.
- **Server / Compute Layer**: FastAPI, OpenCV MOG2 tracking, FFmpeg H.264 encoding, optional Anthropic Claude API (`ANTHROPIC_API_KEY`) with full offline deterministic NLU fallback.
- **On-device AI note**: *The architecture is designed to support quantized, mobile-friendly models; on-device deployment and benchmarking on the iQOO 16 are planned validation steps.*

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env   # Optional: add ANTHROPIC_API_KEY for live Claude API reasoning
python -m uvicorn server.app:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` in your desktop or mobile browser (or over local Wi-Fi on your Android/iQOO phone using `http://<your-laptop-ip>:8000`).

## Deploy to Cloud (Render / Railway / Docker)
- **Render (Free / 1-Click Blueprint):** Connect `https://github.com/ygobburu-alt/Shotz.ai` in [Render](https://dashboard.render.com) → **New + → Blueprint** (uses `render.yaml`), or **New Web Service** with **Docker** runtime. Optionally add `ANTHROPIC_API_KEY`, `YT_COOKIES_B64`, or `YT_DLP_PROXY` in Environment Variables.
- **Railway:** Create a New Project → **Deploy from GitHub repo** (`ygobburu-alt/Shotz.ai`) — uses `Dockerfile` / `railway.toml` automatically.
- **Docker:** `docker build -t shotz-ai . && docker run -p 8000:8000 shotz-ai`

## MCP Server (Claude Desktop / Antigravity / AI Agents)
Shotz.ai exposes an MCP (Model Context Protocol) server with 4 tools (`list_projects`, `analyze_video_or_stream`, `direct_video_edit`, `export_broadcast_and_clips`):
- **HTTP JSON-RPC:** `POST /mcp` (live on your local or deployed Render URL)
- **Stdio:** `python -m server.mcp_server`
