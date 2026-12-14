# iQOO Builders Cup — Round 1 Submission & Demo Video Guide

> **Registration Deadline:** Dec 15 (Round 1 Online)  
> **Recommended Track:** **Open Innovation** *(Anything outside the other tracks, with AI and the phone at the core)* — or **Productivity** *(AI that automates video editing/production workflows)*. **Open Innovation** is the strongest fit for sports/creator AI + mobile camera.

---

## 1. Ready-to-Paste Submission Details

### Project / Team Title
**Shotz.ai — Mobile-First AI Broadcast & Viral Director Engine**

### One-Line Tagline
*Make your videos come to life: turn raw phone footage or streams into pro broadcasts, illustrated reels, and auto-cut highlights directed by voice.*

### Problem Statement
Local sports matches (pickleball, badminton, turf cricket), indie musicians, and mobile creators capture thousands of hours of raw footage on their phones — yet turning a shaky single-angle clip into a pro broadcast with scoreboards, rally highlights, chord overlays, or viral 9:16 Reels requires desktop NLEs like DaVinci Resolve and hours of manual scrubbing.

### Our Solution (Shotz.ai)
**Shotz.ai** is an AI Production Director built around the smartphone camera:
1. **Shoot or Import on Phone**: Capture a match or performance directly on an Android/iQOO phone (or load a stream feed).
2. **Live CV + Audio Transient Detection**: Runs OpenCV motion/subject tracking (`MOG2`) and 16kHz PCM audio onset detection (plus FFT chromagram chord estimation for Guitar mode) to detect players, paddle hits, rally boundaries, and musical chords.
3. **DaVinci-Style Live Building Timeline**: Instead of a black-box spinner, Shotz.ai visibly constructs a synchronized 5-track NLE timeline (`V1 Source`, `V2 CV Vision`, `V3 AI Director`, `A1 Audio PCM`, `Clips Auto-Cuts`) while rendering live bounding boxes and HUD graphics over the monitor.
4. **Voice & Chat AI Director (Claude)**: Instead of static button menus, creators speak or type instructions (*"Make this ESPN pro broadcast with 0.5x slow-mo on the net smash"* or *"Switch to Illustrated Comic anime style and export 9:16 Reels"*). Claude translates the request + structured event JSON into a validated `DirectorPlan` that updates filters, HUDs, speed ramps, and FFmpeg exports.
5. **1-Tap Broadcast + 9:16 Shorts Export**: Renders an H.264 MP4 master with baked-in overlays/shaders plus automatically sliced 16:9 and 9:16 highlight clips.

### Mobile & iQOO Angle (25/25 Points Focus)
- **Phone-First Capture & Experience**: Designed mobile-first (`capture="environment"` camera ingestion, responsive touch timeline, and Web Speech voice directing right on the court).
- **Hybrid Edge + Cloud Architecture**: Real-time Canvas HUD overlays, filter previews, and voice capture run directly on the phone browser; OpenCV CV tracking, FFmpeg rendering, and optional Claude API reasoning run on the server today.
- **Quantization Roadmap for Finale (iQOO 16)**: *The architecture is explicitly designed to support quantized, mobile-friendly vision/audio models (e.g., INT8 TFLite/ONNX player & transient models); on-device deployment and HackTracker profiling on the iQOO 16 are our Round 3 / Finale validation steps.*

### Feasibility & Real-World Impact (50/50 Points Focus)
- **Working End-to-End Prototype Today**: Tested on real outdoor pickleball doubles footage (`22.67s`, 4 players, 8 detected paddle impacts, 3 segmented rally highlights, real libx264 MP4 & 9:16 Reels export).
- **Transparent Provenance**: Every timeline event tracks confidence and source (`cv_motion_audio`, `audio_fft`, `user_correction`) with deterministic local fallback if Claude API is offline.
- **Multi-Vertical Scale**: Same configurable director schema adapts across **Turf Sports**, **Guitar/Music Education** (live chord diagrams), and **Creator Livestream Clipping**.

### Repository & Demo Links
- **GitHub Repo:** `https://github.com/ygobburu-alt/Shotz.ai`
- **Core Stack:** Python, FastAPI, OpenCV, FFmpeg (`libx264`), NumPy, Anthropic Claude API, HTML5 Canvas + Web Speech API.

---

## 2. 60-Second Evaluator Video Script (Shoot on Turf + App Screen)

1. **[0:00 – 0:12] On the Pickleball Turf (Phone Camera)**
   - Film 5 seconds of you holding your phone recording a real pickleball rally on the turf.
   - Speak to camera: *"We just shot a pickleball match on our phone. Normally it sits in the gallery — watch how Shotz.ai brings it to life."*
2. **[0:12 – 0:24] Home Screen Hook**
   - Show Shotz.ai Home Screen: *"Make your videos come to life — turn boring phone videos into viral broadcasts right on your phone."*
   - Tap **"Launch Live Pickleball Match Demo"** (or upload the clip you just shot).
3. **[0:24 – 0:40] Live AI Detection + DaVinci Timeline**
   - Show the scanner beam + live CV bounding boxes tracking the players (`P1`, `P2`, `P3`) and paddle-hit spikes appearing on the 5-track DaVinci timeline (`V1`, `V2`, `V3`, `A1`, `CLIPS`).
4. **[0:40 – 0:52] Voice Claude Prompt Magic**
   - Tap the glowing **Mic button** and say: *"Make this illustrated comic style, set score to 7-5, and add 0.5x slow-mo with 9:16 viral clips."*
   - Show the live preview instantly switching to the comic shader, updated scoreboard, slow-mo playback, and updated timeline blocks!
5. **[0:52 – 1:00] Final Export & Guitar Bonus**
   - Click **Export MP4 + Clips**, play the rendered 9:16 highlight clip, and briefly flash **Guitar Mode** (`Am → F → C → G` chord HUD) to show multi-domain versatility.
