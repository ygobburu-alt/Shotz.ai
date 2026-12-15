"""Generate the iQOO Builders Cup hackathon pitch deck for Team Viii Pickles."""

from __future__ import annotations

import os
from pathlib import Path
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "docs" / "assets"
OUT_PPTX = ROOT / "docs" / "Viii_Pickles_ShotzAI_iQOO_Builders_Cup.pptx"

# Palette — Obsidian Studio matching Shotz.ai UI
C_BG = RGBColor(9, 9, 11)          # #09090B
C_CARD = RGBColor(17, 17, 20)      # #111114
C_CARD2 = RGBColor(24, 24, 28)     # #18181C
C_BORDER = RGBColor(46, 46, 54)    # #2E2E36
C_TEXT = RGBColor(250, 250, 250)   # #FAFAFA
C_MUTED = RGBColor(152, 152, 162)  # #9898A2
C_VOLT = RGBColor(217, 249, 157)   # #D9F99D
C_CYAN = RGBColor(56, 189, 248)    # #38BDF8
C_AMBER = RGBColor(245, 158, 11)   # #F59E0B
C_PURPLE = RGBColor(192, 132, 252) # #C084FC
C_ROSE = RGBColor(251, 113, 133)   # #FB7185

FONT_DISPLAY = "Segoe UI"
FONT_MONO = "Consolas"


def set_bg(slide, color=C_BG) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(slide, x, y, w, h, fill=C_CARD, line=C_BORDER, radius=True):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if radius and len(shp.adjustments) > 0:
        shp.adjustments[0] = 0.04
    if fill is not None:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    else:
        shp.fill.background()
    if line is not None:
        shp.line.color.rgb = line
        shp.line.width = Pt(1)
    else:
        shp.line.fill.background()
    return shp


def add_text(
    slide,
    x,
    y,
    w,
    h,
    text,
    size=14,
    color=C_TEXT,
    bold=False,
    font=FONT_DISPLAY,
    align=PP_ALIGN.LEFT,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Pt(2)
    tf.margin_right = Pt(2)
    tf.margin_top = Pt(2)
    tf.margin_bottom = Pt(2)
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return tb


def add_bullets(slide, x, y, w, h, items, size=13, color=C_MUTED, accent=C_VOLT):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Pt(2)
    tf.margin_top = Pt(2)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(8)
        r1 = p.add_run()
        r1.text = "▸ " + lead + (" — " if body else "")
        r1.font.name = FONT_DISPLAY
        r1.font.size = Pt(size)
        r1.font.bold = True
        r1.font.color.rgb = accent if body else color
        if body:
            r2 = p.add_run()
            r2.text = body
            r2.font.name = FONT_DISPLAY
            r2.font.size = Pt(size)
            r2.font.color.rgb = color
    return tb


def add_header(slide, eyebrow: str, title: str, slide_num: int) -> None:
    set_bg(slide)
    # Top subtle hairline
    add_rect(slide, 0.6, 0.42, 12.13, 0.015, fill=C_BORDER, line=None, radius=False)
    add_text(slide, 0.6, 0.14, 7.0, 0.28, eyebrow, size=9, color=C_VOLT, bold=True, font=FONT_MONO)
    add_text(
        slide,
        9.4,
        0.14,
        3.33,
        0.28,
        f"VIII PICKLES  ·  iQOO BUILDERS CUP  ·  {slide_num:02d}/10",
        size=8.5,
        color=C_MUTED,
        font=FONT_MONO,
        align=PP_ALIGN.RIGHT,
    )
    add_text(slide, 0.6, 0.56, 12.1, 0.58, title, size=26, color=C_TEXT, bold=True)


def build_deck() -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ------------------------------------------------------------------
    # SLIDE 1: COVER
    # ------------------------------------------------------------------
    s1 = prs.slides.add_slide(blank)
    set_bg(s1)

    # Pill badge
    badge = add_rect(s1, 0.7, 0.85, 5.1, 0.38, fill=C_CARD2, line=C_VOLT)
    add_text(
        s1, 0.82, 0.90, 4.9, 0.28,
        "TEAM VIII PICKLES  ·  iQOO BUILDERS CUP  ·  OPEN INNOVATION",
        size=9.5, color=C_VOLT, bold=True, font=FONT_MONO,
    )

    add_text(s1, 0.7, 1.55, 6.2, 0.95, "Shotz.ai", size=54, color=C_TEXT, bold=True)
    add_text(
        s1, 0.7, 2.52, 6.1, 0.85,
        "Make your videos come to life.\nOffline-first, hybrid AI + timeline video director.",
        size=19, color=C_VOLT, bold=False,
    )
    add_text(
        s1, 0.7, 3.62, 5.9, 1.15,
        "Turn raw phone sports matches, guitar sessions, or livestreams into broadcast-ready reels and 9:16 Shorts — AI builds the first cut on a visible timeline, and the creator stays in control.",
        size=13.5, color=C_MUTED,
    )

    # Bottom metadata cards on Slide 1
    meta_items = [
        ("REPO", "github.com/ygobburu-alt/Shotz.ai"),
        ("STACK", "FastAPI · OpenCV · FFmpeg · Claude"),
        ("TARGET", "iQOO 16 / Android Mobile-First"),
    ]
    for i, (k, v) in enumerate(meta_items):
        cx = 0.7 + i * 2.02
        add_rect(s1, cx, 5.55, 1.92, 0.95, fill=C_CARD, line=C_BORDER)
        add_text(s1, cx + 0.14, 5.68, 1.65, 0.24, k, size=8.5, color=C_VOLT, bold=True, font=FONT_MONO)
        add_text(s1, cx + 0.14, 5.95, 1.65, 0.45, v, size=10, color=C_TEXT)

    # Hero visual: real ESPN + CV rendered frame
    add_rect(s1, 6.95, 0.95, 5.7, 5.55, fill=C_CARD, line=C_BORDER)
    add_text(s1, 7.18, 1.12, 5.2, 0.28, "LIVE OUTPUT · REAL 22.67S PICKLEBALL MATCH", size=9, color=C_CYAN, bold=True, font=FONT_MONO)
    espn_img = ASSETS / "frame_espn_cv.png"
    if espn_img.exists():
        s1.shapes.add_picture(str(espn_img), Inches(7.15), Inches(1.48), width=Inches(5.3))
    # Mini timeline graphic below hero image
    add_text(s1, 7.18, 4.65, 5.2, 0.24, "SYNCHRONIZED NLE TIMELINE BUILT LIVE", size=8.5, color=C_MUTED, font=FONT_MONO)
    tracks = [
        ("V1 SRC", C_BORDER, 0.0, 1.0),
        ("V2 CV", C_CYAN, 0.18, 0.25),
        ("V3 DIR", C_VOLT, 0.05, 0.88),
        ("A1 PCM", C_AMBER, 0.22, 0.62),
        ("CUTS", C_ROSE, 0.55, 0.28),
    ]
    for idx, (lbl, col, start_f, wid_f) in enumerate(tracks):
        ty = 4.95 + idx * 0.28
        add_rect(s1, 7.18, ty, 5.24, 0.22, fill=C_BG, line=C_BORDER, radius=False)
        add_text(s1, 7.22, ty + 0.01, 0.72, 0.20, lbl, size=7.5, color=C_MUTED, font=FONT_MONO)
        add_rect(s1, 8.0 + start_f * 4.35, ty + 0.03, max(0.35, wid_f * 4.35), 0.16, fill=col, line=None, radius=False)

    # ------------------------------------------------------------------
    # SLIDE 2: PERSONAL PAIN STORY
    # ------------------------------------------------------------------
    s2 = prs.slides.add_slide(blank)
    add_header(s2, "01 · OUR STORY & THE PAIN", "It Started on a Floodlit Pickleball Turf — With a Clip That Never Got Shared", 2)

    # Left panel: Real personal story + raw gallery screenshot
    add_rect(s2, 0.6, 1.30, 6.25, 5.65, fill=C_CARD, line=C_BORDER)
    add_text(s2, 0.84, 1.46, 5.75, 0.25, "THE ACTUAL MOMENT THAT SPARKED SHOTZ.AI", size=9.5, color=C_VOLT, bold=True, font=FONT_MONO)

    raw_img = ASSETS / "frame_raw.png"
    if raw_img.exists():
        s2.shapes.add_picture(str(raw_img), Inches(0.84), Inches(1.78), width=Inches(5.30))
        # Subtle gallery badge overlaid on raw image bottom-left
        add_rect(s2, 0.96, 4.35, 3.65, 0.30, fill=C_BG, line=C_ROSE, radius=False)
        add_text(s2, 1.04, 4.39, 3.5, 0.22, "Gallery_Match_Clip.mp4 · No Score · No Cuts", size=8.5, color=C_ROSE, font=FONT_MONO)

    story_beats = [
        ("6:15 PM · On the court", "We propped a phone against the fence to film our 2v2 rally."),
        ("6:30 PM · Packing paddles", "Everyone asked 'Send the highlight!' — we only had raw footage."),
        ("11:00 PM · Still in WhatsApp", "Too tired for a laptop NLE, so our best rally died in the gallery."),
    ]
    for idx, (b_time, b_txt) in enumerate(story_beats):
        by = 4.96 + idx * 0.58
        add_text(s2, 0.84, by, 2.25, 0.48, b_time, size=10.5, color=C_VOLT, bold=True, font=FONT_MONO)
        add_text(s2, 3.05, by, 3.60, 0.48, b_txt, size=11, color=C_MUTED)

    # Right panel: Why this repeats for millions & why current tools fail
    add_rect(s2, 7.10, 1.30, 5.63, 2.10, fill=C_CARD2, line=C_VOLT)
    add_text(s2, 7.34, 1.46, 5.15, 0.25, "WE ARE NOT ALONE", size=9.5, color=C_VOLT, bold=True, font=FONT_MONO)
    add_text(
        s2, 7.34, 1.78, 5.15, 1.45,
        "Every weekend, millions of players at local turfs, indie guitarists in bedrooms, and student creators film great moments — yet 90% never post because editing takes longer than playing.",
        size=13.5, color=C_TEXT,
    )

    fail_cards = [
        (
            "MANUAL MOBILE EDITORS FAIL ON THE COURT",
            C_CYAN,
            [
                ("45-minute tax", "Scrubbing dead walk-ups, adding a scorebug, and cropping 9:16 manually kills the urge to share."),
            ],
        ),
        (
            "CLOUD AI EDITORS FAIL THE CREATOR",
            C_ROSE,
            [
                ("Black box + data drain", "Spotty turf Wi-Fi chokes uploads, silent rallies get skipped, and you can't fix a wrong cut."),
            ],
        ),
    ]
    for i, (ft, fc, fb) in enumerate(fail_cards):
        fy = 3.60 + i * 1.72
        add_rect(s2, 7.10, fy, 5.63, 1.54, fill=C_CARD, line=C_BORDER)
        add_rect(s2, 7.10, fy, 0.07, 1.54, fill=fc, line=None, radius=False)
        add_text(s2, 7.34, fy + 0.16, 5.15, 0.28, ft, size=10, color=fc, bold=True, font=FONT_MONO)
        add_bullets(s2, 7.34, fy + 0.50, 5.15, 0.95, fb, size=12, color=C_MUTED, accent=C_TEXT)

    # ------------------------------------------------------------------
    # SLIDE 3: THE SOLUTION & CLAIM DISCIPLINE
    # ------------------------------------------------------------------
    s3 = prs.slides.add_slide(blank)
    add_header(s3, "02 · THE SOLUTION", "Offline-First Hybrid Director: AI Proposes, Creator Decides", 3)

    # 5-step horizontal loop
    steps = [
        ("01 CAPTURE", "Phone camera, gallery upload, or stream URL", C_TEXT),
        ("02 EVENT TRACK", "OpenCV motion + 16kHz audio peaks & FFT chords", C_CYAN),
        ("03 AI FIRST CUT", "Assembles scoreboard, LUTs & highlight windows", C_VOLT),
        ("04 EDIT TIMELINE", "Trim, override score, or direct by voice/chat", C_PURPLE),
        ("05 EXPORT MP4", "16:9 broadcast master + 9:16 vertical Shorts", C_ROSE),
    ]
    for i, (st_t, st_d, col) in enumerate(steps):
        sx = 0.6 + i * 2.46
        add_rect(s3, sx, 1.38, 2.26, 1.55, fill=C_CARD, line=C_BORDER)
        add_text(s3, sx + 0.16, 1.52, 1.95, 0.26, st_t, size=10, color=col, bold=True, font=FONT_MONO)
        add_text(s3, sx + 0.16, 1.88, 1.95, 0.9, st_d, size=12, color=C_MUTED)
        if i < 4:
            add_text(s3, sx + 2.27, 1.95, 0.2, 0.35, "→", size=14, color=C_MUTED, align=PP_ALIGN.CENTER)

    # Two pillars below
    add_rect(s3, 0.6, 3.22, 5.9, 2.45, fill=C_CARD, line=C_BORDER)
    add_text(s3, 0.84, 3.4, 5.4, 0.28, "AI WITH MANUAL CONTROL", size=10, color=C_VOLT, bold=True, font=FONT_MONO)
    add_bullets(
        s3, 0.84, 3.76, 5.4, 1.8,
        [
            ("Visible provenance", "Every event tags confidence & source (cv_motion_audio vs user_correction)."),
            ("1-tap overrides", "Edit team names, scores, or click any timeline block to scrub & adjust."),
            ("Voice or manual", "AI handles 90% of prep or assists a single styling pass."),
        ],
        size=12.5,
    )

    add_rect(s3, 6.83, 3.22, 5.9, 2.45, fill=C_CARD, line=C_BORDER)
    add_text(s3, 7.07, 3.4, 5.4, 0.28, "PRIVACY & CONNECTIVITY ADVANTAGE", size=10, color=C_CYAN, bold=True, font=FONT_MONO)
    add_bullets(
        s3, 7.07, 3.76, 5.4, 1.8,
        [
            ("Compact JSON, not raw video", "Optional Claude API receives only structured timestamps, never raw frames."),
            ("Deterministic local fallback", "Full voice/text directing and rendering still run if cloud API is offline."),
            ("Designed for on-device", "Built to migrate CV & audio models onto phone hardware."),
        ],
        size=12.5,
    )

    # Honest positioning callout
    add_rect(s3, 0.6, 5.95, 12.13, 0.98, fill=C_CARD2, line=C_VOLT)
    add_text(s3, 0.82, 6.07, 11.7, 0.25, "HONEST POSITIONING", size=8.5, color=C_VOLT, bold=True, font=FONT_MONO)
    add_text(
        s3, 0.82, 6.33, 11.7, 0.52,
        "Unlike black-box cloud editors or manual-only NLEs, Shotz.ai is a hybrid workflow: local analysis builds an editable first cut on a DaVinci-style timeline while the creator keeps precise final control.",
        size=12.5, color=C_TEXT,
    )

    # ------------------------------------------------------------------
    # SLIDE 4: LIVE DAVINCI TIMELINE & VISUAL MODES (REAL FRAMES!)
    # ------------------------------------------------------------------
    s4 = prs.slides.add_slide(blank)
    add_header(s4, "03 · PRODUCT EXPERIENCE", "Real Footage → Live CV Detections → Stylized Broadcasts", 4)

    frames = [
        ("RAW PHONE INPUT", "Unedited 848×478 turf video", "frame_raw.png", C_MUTED),
        ("ESPN PRO + CV TRACKS", "OpenCV player boxes + scoreboard HUD", "frame_espn_cv.png", C_CYAN),
        ("ILLUSTRATED COMIC SHADER", "Bilateral ink shader + viral captions", "frame_comic.png", C_VOLT),
    ]
    for i, (ftitle, fsub, fname, col) in enumerate(frames):
        fx = 0.6 + i * 4.12
        add_rect(s4, fx, 1.32, 3.88, 3.15, fill=C_CARD, line=C_BORDER)
        add_text(s4, fx + 0.16, 1.44, 3.55, 0.24, ftitle, size=9.5, color=col, bold=True, font=FONT_MONO)
        add_text(s4, fx + 0.16, 1.68, 3.55, 0.24, fsub, size=10.5, color=C_MUTED)
        fpath = ASSETS / fname
        if fpath.exists():
            s4.shapes.add_picture(str(fpath), Inches(fx + 0.16), Inches(2.0), width=Inches(3.56))

    # 5-Track DaVinci Timeline Visual Breakdown
    add_rect(s4, 0.6, 4.65, 12.13, 2.35, fill=C_CARD, line=C_BORDER)
    add_text(s4, 0.82, 4.78, 11.5, 0.26, "DAVINCI-STYLE LIVE BUILDING 5-TRACK TIMELINE (BUILT SEQUENTIALLY DURING ANALYSIS)", size=9, color=C_VOLT, bold=True, font=FONT_MONO)

    nle_rows = [
        ("V1 SRC", "Source clip + motion curve (22.67s)", C_BORDER, [(0.0, 1.0, "pickleball-demo.mp4 · 22.7s")]),
        ("V2 CV", "Rally spans & paddle-hit diamonds", C_CYAN, [(0.17, 0.23, "Rally #1 (3 hits)"), (0.58, 0.22, "Rally #2 (2 hits)"), (0.81, 0.14, "Rally #3")]),
        ("V3 DIR", "Scoreboard, lower-thirds, 0.5x slow-mo", C_VOLT, [(0.0, 0.98, "SCOREBOARD · 4—3"), (0.37, 0.14, "LOWER-THIRD"), (0.83, 0.12, "0.5x SLOW-MO")]),
        ("A1 PCM", "16kHz audio waveform + onset spikes", C_AMBER, [(0.23, 0.04, "Hit"), (0.28, 0.04, "Hit"), (0.43, 0.04, "Hit"), (0.65, 0.04, "Hit"), (0.75, 0.04, "Hit")]),
        ("CUTS", "Auto-sliced 16:9 & 9:16 highlight reels", C_ROSE, [(0.17, 0.24, "Clip 01 · 5.3s"), (0.58, 0.24, "Clip 02 · 5.3s"), (0.80, 0.15, "Clip 03 · 3.4s")]),
    ]
    for r_idx, (r_lbl, r_desc, r_col, segs) in enumerate(nle_rows):
        ry = 5.12 + r_idx * 0.35
        add_rect(s4, 0.82, ry, 11.68, 0.29, fill=C_BG, line=C_BORDER, radius=False)
        add_text(s4, 0.90, ry + 0.03, 0.72, 0.22, r_lbl, size=8.5, color=r_col, bold=True, font=FONT_MONO)
        for st, wd, stxt in segs:
            bx = 1.72 + st * 10.65
            bw = max(0.45, wd * 10.65)
            add_rect(s4, bx, ry + 0.04, bw, 0.21, fill=C_CARD2, line=r_col, radius=False)
            add_text(s4, bx + 0.05, ry + 0.04, bw - 0.08, 0.2, stxt, size=7.5, color=C_TEXT, font=FONT_MONO)

    # ------------------------------------------------------------------
    # SLIDE 5: VOICE & CLAUDE AI DIRECTOR + MULTI-DOMAIN MODES
    # ------------------------------------------------------------------
    s5 = prs.slides.add_slide(blank)
    add_header(s5, "04 · VOICE & PROMPT DIRECTING", "Direct Edits by Voice or Chat — Beyond Static Buttons", 5)

    # Left: Voice + Claude loop
    add_rect(s5, 0.6, 1.32, 5.95, 5.65, fill=C_CARD, line=C_BORDER)
    add_text(s5, 0.84, 1.5, 5.4, 0.28, "NATURAL-LANGUAGE PRODUCTION PLANNER", size=9.5, color=C_VOLT, bold=True, font=FONT_MONO)
    add_text(
        s5, 0.84, 1.82, 5.4, 0.55,
        "Speak via Web Speech Mic or type an edit instruction. Claude API (or offline NLU fallback) emits a timestamp-clamped DirectorPlan JSON.",
        size=12.5, color=C_MUTED,
    )

    prompts = [
        ("“ESPN pro broadcast with 0.5x slow-mo on the last hit”", "Applies broadcast glass HUD + inserts speed_ramp keyframe at final shot impact."),
        ("“Turn on illustrated comic style and cut 9:16 reels”", "Switches OpenCV bilateral ink shader + portrait 720×1280 export framing."),
        ("“Set score to 7–5 and rename teams to Aces vs Rivals”", "Updates scoreboard bug and logs provenance safely."),
        ("“Switch to Guitar mode and show Am F C G chord diagrams”", "Activates FFT chromagram mode + fretboard SVG/Canvas chord overlays."),
    ]
    for i, (pr, res) in enumerate(prompts):
        py = 2.55 + i * 1.05
        add_rect(s5, 0.84, py, 5.46, 0.92, fill=C_BG, line=C_BORDER)
        add_text(s5, 1.0, py + 0.09, 5.15, 0.3, pr, size=11, color=C_VOLT, bold=True)
        add_text(s5, 1.0, py + 0.42, 5.15, 0.42, res, size=10.5, color=C_MUTED)

    # Right: 4 Creator Verticals
    verticals = [
        ("01 · SPORTS TURF", "Pickleball, Badminton, Turf Cricket", "Perspective-aware OpenCV MOG2 player tracking + audio paddle-hit onsets + live scoreboard & rally highlights.", C_VOLT),
        ("02 · GUITAR STUDIO", "Live Acoustic & Music Creators", "16kHz FFT chromagram template matching detects strum onsets & renders real-time chord fingering diagrams.", C_ROSE),
        ("03 · STREAM CLIPPER", "Live HLS (.m3u8) & Long Feeds", "Multi-signal excitement scorer (0.45 audio + 0.40 motion + impact density) isolates top viral peaks into 9:16 Shorts.", C_CYAN),
        ("04 · AGENT MCP SERVER", "HTTP JSON-RPC + Stdio Transport", "Exposes 4 MCP tools (analyze, direct, export, list) so AI agents like Claude Desktop can drive edits programmatically.", C_PURPLE),
    ]
    for i, (vtag, vsub, vdesc, vcol) in enumerate(verticals):
        vy = 1.32 + i * 1.44
        add_rect(s5, 6.82, vy, 5.91, 1.30, fill=C_CARD, line=C_BORDER)
        add_rect(s5, 6.82, vy, 0.07, 1.30, fill=vcol, line=None, radius=False)
        add_text(s5, 7.04, vy + 0.12, 5.5, 0.24, vtag, size=9.5, color=vcol, bold=True, font=FONT_MONO)
        add_text(s5, 7.04, vy + 0.36, 5.5, 0.28, vsub, size=13, color=C_TEXT, bold=True)
        add_text(s5, 7.04, vy + 0.68, 5.5, 0.54, vdesc, size=10.5, color=C_MUTED)

    # ------------------------------------------------------------------
    # SLIDE 6: LIVESTREAM LINK CLIPPING
    # ------------------------------------------------------------------
    s6 = prs.slides.add_slide(blank)
    add_header(s6, "05 · LIVESTREAM CLIPPER", "Timeline-Based Stream Highlight Extraction & 9:16 Export", 6)

    add_text(
        s6, 0.6, 1.25, 12.1, 0.52,
        "Shotz.ai ingests a bounded segment from a live HLS (.m3u8) stream, direct media feed, or VOD link via yt-dlp + FFmpeg, marks candidate peaks directly on the timeline, and exports vertical Shorts.",
        size=13.5, color=C_MUTED,
    )

    # Pipeline boxes
    pipe = [
        ("STREAM SOURCE", "HLS .m3u8 / .mp4\nor platform URL\n(bounded 15–35s)", C_CYAN),
        ("PEAK SCORER", "0.45 Audio RMS\n+ 0.40 Motion\n+ Onset Density", C_AMBER),
        ("TIMELINE MARKERS", "Non-overlapping\nViral Peak #1, #2\non CUTS track", C_VOLT),
        ("9:16 SHORTS", "FFmpeg libx264\ncenter-cropped\n720×1280 MP4", C_ROSE),
    ]
    for i, (pt, pd, pcol) in enumerate(pipe):
        px = 0.6 + i * 3.12
        add_rect(s6, px, 2.0, 2.82, 2.1, fill=C_CARD, line=pcol)
        add_text(s6, px + 0.2, 2.18, 2.4, 0.28, pt, size=10, color=pcol, bold=True, font=FONT_MONO)
        add_text(s6, px + 0.2, 2.58, 2.4, 1.3, pd, size=13, color=C_TEXT)
        if i < 3:
            add_text(s6, px + 2.84, 2.85, 0.26, 0.35, "→", size=16, color=C_MUTED, align=PP_ALIGN.CENTER)

    # Honest cloud vs local transparency panel
    add_rect(s6, 0.6, 4.45, 12.13, 2.45, fill=C_CARD2, line=C_BORDER)
    add_text(s6, 0.85, 4.65, 11.6, 0.28, "REAL-WORLD ENGINEERING TRANSPARENCY (VERIFIED BEHAVIOR)", size=9.5, color=C_VOLT, bold=True, font=FONT_MONO)
    add_bullets(
        s6, 0.85, 5.02, 11.6, 1.75,
        [
            ("Live HLS & Local YouTube verified", "Direct .m3u8 streams (14.98s Mux HLS) work directly on Render; YouTube Live (c2jxfTYAqWY) verified in 11s locally."),
            ("Cloud datacenter constraint handled honestly", "Public cloud IPs (Render/AWS) are blocked by YouTube without YT_COOKIES_B64 or YT_DLP_PROXY; UI includes 1-click Live HLS demo & clear error state."),
            ("No external API key required", "Uses open-source yt-dlp + FFmpeg + OpenCV/NumPy — zero paid clipping API dependency."),
        ],
        size=12,
    )

    # ------------------------------------------------------------------
    # SLIDE 7: TECHNICAL ARCHITECTURE
    # ------------------------------------------------------------------
    s7 = prs.slides.add_slide(blank)
    add_header(s7, "06 · ARCHITECTURE", "Modular Pipeline — Browser Canvas, Python CV, Director & FFmpeg", 7)

    layers = [
        (
            "MOBILE / BROWSER CLIENT",
            "web/index.html · web/app.js",
            C_VOLT,
            [
                ("Capture & Upload", "HTML5 camera capture='environment' + file upload"),
                ("Real-Time Preview", "Canvas CV bounding boxes, LUT preview, 0.5x slow-mo"),
                ("Voice & NLE UI", "Web Speech API mic + 5-track interactive timeline"),
            ],
        ),
        (
            "FASTAPI + CV & AUDIO ENGINE",
            "server/app.py · cv_pipeline.py",
            C_CYAN,
            [
                ("OpenCV MOG2", "Perspective-aware player tracking & motion curve"),
                ("Audio PCM + FFT", "16kHz FFmpeg PCM onsets + chromagram chord match"),
                ("Stream Ingest", "yt-dlp multi-client + FFmpeg bounded HLS capture"),
            ],
        ),
        (
            "AI DIRECTOR + MCP SERVER",
            "claude_director.py · mcp_server.py",
            C_PURPLE,
            [
                ("Claude API", "Optional ANTHROPIC_API_KEY reasoning over event JSON"),
                ("Offline Fallback", "Deterministic NLU handles style/score/clip prompts"),
                ("MCP Protocol", "POST /mcp + stdio exposing 4 agent tools"),
            ],
        ),
        (
            "RENDERING & EXPORT ENGINE",
            "video_renderer.py · Dockerfile",
            C_ROSE,
            [
                ("Frame Shaders", "Illustrated comic bilateral+edge, ESPN, Neon, 16mm"),
                ("H.264 + AAC", "Deadlock-free FFmpeg pipe preserving source audio"),
                ("Multi-Format", "Master 16:9 broadcast + 9:16 cropped Reels/Shorts"),
            ],
        ),
    ]

    for i, (ltitle, lfile, lcol, litems) in enumerate(layers):
        lx = 0.6 + (i % 2) * 6.2
        ly = 1.32 + (i // 2) * 2.85
        add_rect(s7, lx, ly, 5.93, 2.62, fill=C_CARD, line=C_BORDER)
        add_text(s7, lx + 0.22, ly + 0.16, 5.5, 0.26, ltitle, size=10.5, color=lcol, bold=True, font=FONT_MONO)
        add_text(s7, lx + 0.22, ly + 0.42, 5.5, 0.24, lfile, size=9.5, color=C_MUTED, font=FONT_MONO)
        add_bullets(s7, lx + 0.22, ly + 0.78, 5.5, 1.7, litems, size=11.5, color=C_MUTED, accent=C_TEXT)

    # ------------------------------------------------------------------
    # SLIDE 8: WHY IT FITS iQOO & QUANTIZATION ROADMAP
    # ------------------------------------------------------------------
    s8 = prs.slides.add_slide(blank)
    add_header(s8, "07 · iQOO BUILDERS CUP FIT", "Phone-Central Workload & iQOO 16 Quantization Roadmap", 8)

    add_rect(s8, 0.6, 1.35, 5.9, 5.5, fill=C_CARD, line=C_BORDER)
    add_text(s8, 0.84, 1.55, 5.4, 0.28, "WHY THIS PUSHES THE iQOO 16", size=10, color=C_VOLT, bold=True, font=FONT_MONO)
    add_bullets(
        s8, 0.84, 1.98, 5.4, 4.6,
        [
            ("Sustained mobile workload", "Combines camera capture, frame/audio analysis, responsive Canvas timeline rendering, and H.264 export."),
            ("Real HackTracker telemetry", "Measures genuine battery, thermals, CPU/GPU load, memory, and frame rate rather than idle REST calls."),
            ("Court & stage ready", "Works at outdoor turfs and live venues where connectivity drops."),
            ("Voice-first ergonomics", "Players/coaches direct edits hands-free right after a rally."),
        ],
        size=13,
    )

    add_rect(s8, 6.83, 1.35, 5.9, 5.5, fill=C_CARD, line=C_BORDER)
    add_text(s8, 7.07, 1.55, 5.4, 0.28, "CURRENT PROTOTYPE VS. FINALE PLAN", size=10, color=C_CYAN, bold=True, font=FONT_MONO)
    add_bullets(
        s8, 7.07, 1.98, 5.4, 4.6,
        [
            ("Running today (Prototype)", "Browser handles camera capture, Canvas CV/HUD rendering & Web Speech voice; Python server runs OpenCV, FFmpeg & optional Claude API."),
            ("Planned Finale (iQOO 16)", "Deploy quantized INT8 vision/audio models (TFLite / ONNX) on-device for zero-server rally & strum detection."),
            ("Benchmarking commitment", "Latency, memory footprint, and accuracy deltas will be profiled directly on the competition iQOO 16 before claiming on-device inference."),
        ],
        size=13,
    )

    # ------------------------------------------------------------------
    # SLIDE 9: VERIFIED EVIDENCE & BENCHMARKS
    # ------------------------------------------------------------------
    s9 = prs.slides.add_slide(blank)
    add_header(s9, "08 · VERIFIED PROTOTYPE METRICS", "End-to-End Test Results Observed in Working Build", 9)

    kpis = [
        ("17", "CV & AUDIO EVENTS", "8 paddle hits, 3 rallies,\n3 point ends, 3 highlights", C_VOLT),
        ("4.4 MB", "H.264 BROADCAST MP4", "Full 22.67s comic+HUD\nmaster + 3 clips rendered", C_CYAN),
        ("12 s", "URL TO 9:16 CLIP", "End-to-end stream ingest,\npeak cut & 950KB 9:16 MP4", C_AMBER),
        ("4 TOOLS", "MCP SERVER READY", "Verified over HTTP /mcp\n& stdio JSON-RPC 2.0", C_PURPLE),
    ]
    for i, (val, lbl, sub, col) in enumerate(kpis):
        kx = 0.6 + i * 3.12
        add_rect(s9, kx, 1.38, 2.86, 2.35, fill=C_CARD, line=C_BORDER)
        add_text(s9, kx + 0.2, 1.58, 2.46, 0.72, val, size=36, color=col, bold=True, font=FONT_MONO)
        add_text(s9, kx + 0.2, 2.36, 2.46, 0.28, lbl, size=9.5, color=C_TEXT, bold=True, font=FONT_MONO)
        add_text(s9, kx + 0.2, 2.72, 2.46, 0.85, sub, size=11, color=C_MUTED)

    add_rect(s9, 0.6, 4.02, 12.13, 2.88, fill=C_CARD, line=C_BORDER)
    add_text(s9, 0.85, 4.2, 11.6, 0.28, "TESTED & DEPLOYED ARTIFACTS", size=9.5, color=C_VOLT, bold=True, font=FONT_MONO)
    add_bullets(
        s9, 0.85, 4.58, 11.6, 2.2,
        [
            ("Pickleball Sample (samples/pickleball-demo.mp4)", "Real 22.67s 2v2 outdoor doubles clip (848×478, 30fps) — tracks players, audio impacts & rally windows."),
            ("Guitar Mode Verified", "FFT chromagram estimation extracts chord transitions (F, Dm) and renders SVG/Canvas fretboard overlays."),
            ("Cloud Deployment Live", "Containerized via Dockerfile (Python 3.12 + OpenCV headless + FFmpeg + Node.js) for Render & Railway."),
            ("Open Source Repository", "https://github.com/ygobburu-alt/Shotz.ai — clean modular Python + zero-build frontend."),
        ],
        size=12,
    )

    # ------------------------------------------------------------------
    # SLIDE 10: JUDGE DEMO FLOW & BUSINESS VIABILITY
    # ------------------------------------------------------------------
    s10 = prs.slides.add_slide(blank)
    add_header(s10, "09 · DEMO & BUSINESS MODEL", "45-Second Judge Demo Loop & Go-to-Market", 10)

    add_rect(s10, 0.6, 1.35, 6.3, 5.55, fill=C_CARD, line=C_BORDER)
    add_text(s10, 0.85, 1.55, 5.8, 0.28, "45-SECOND LIVE JUDGE DEMO", size=10, color=C_VOLT, bold=True, font=FONT_MONO)
    demo_steps = [
        ("1. Our Turf Clip", "Start with the exact unedited phone match from Slide 2."),
        ("2. Live Timeline Build", "Show scanner & 5-track DaVinci timeline populating CV boxes + hits."),
        ("3. Manual Control", "Edit team score (logs user_correction) & click timeline clip to seek."),
        ("4. Voice Prompt Edit", "Speak 'Illustrated comic style, 0.5x slow-mo, 9:16 reels'."),
        ("5. Export & Stream", "Share the 9:16 reel before leaving the court + Live HLS demo."),
    ]
    for i, (ds_t, ds_d) in enumerate(demo_steps):
        dy = 2.0 + i * 0.92
        add_rect(s10, 0.85, dy, 5.8, 0.78, fill=C_BG, line=C_BORDER)
        add_text(s10, 1.02, dy + 0.08, 5.45, 0.25, ds_t, size=11.5, color=C_VOLT, bold=True)
        add_text(s10, 1.02, dy + 0.36, 5.45, 0.34, ds_d, size=10.5, color=C_MUTED)

    add_rect(s10, 7.15, 1.35, 5.58, 3.65, fill=C_CARD, line=C_BORDER)
    add_text(s10, 7.38, 1.55, 5.1, 0.28, "BUSINESS VIABILITY", size=10, color=C_CYAN, bold=True, font=FONT_MONO)
    add_bullets(
        s10, 7.38, 1.95, 5.1, 2.9,
        [
            ("Turf & Sports Venues (B2B)", "Per-court SaaS for pickleball, badminton & box cricket turfs to deliver instant match reels."),
            ("Creators & Musicians (B2C)", "Freemium on-device editor; Pro tier for custom broadcast themes, cloud stream ingest & 4K export."),
            ("OEM / Hardware Edge", "Natural showcase app for flagship camera + NPU phones like iQOO 16."),
        ],
        size=12,
    )

    add_rect(s10, 7.15, 5.2, 5.58, 1.7, fill=C_CARD2, line=C_VOLT)
    add_text(s10, 7.38, 5.38, 5.1, 0.32, "TEAM VIII PICKLES", size=15, color=C_VOLT, bold=True, font=FONT_MONO)
    add_text(
        s10, 7.38, 5.75, 5.1, 0.95,
        "iQOO Builders Cup · Open Innovation\nGitHub: github.com/ygobburu-alt/Shotz.ai",
        size=12, color=C_TEXT,
    )

    prs.save(str(OUT_PPTX))
    return OUT_PPTX


if __name__ == "__main__":
    out = build_deck()
    print("Saved deck:", out, "bytes:", out.stat().st_size)
