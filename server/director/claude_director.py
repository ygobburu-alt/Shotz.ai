"""AI Broadcast Director powered by Claude API with deterministic local NLU fallback."""

from __future__ import annotations

import json
import os
import re
from typing import Dict, List, Optional

from server.models import (
    AnalysisResult,
    DirectorPlan,
    FilterStyleConfig,
    GraphicInstruction,
    HighlightClipPlan,
    ModeType,
)

try:
    import anthropic  # type: ignore
except Exception:
    anthropic = None


FILTER_PRESETS: Dict[str, FilterStyleConfig] = {
    "espn_pro": FilterStyleConfig(
        preset="espn_pro",
        label="ESPN Pro Broadcast",
        illustration_mode=False,
        contrast=1.10,
        saturation=1.14,
        vignette=0.20,
        accent_color="#00f5a0",
        secondary_color="#00d9f5",
        hud_style="broadcast_glass",
    ),
    "illustrated_comic": FilterStyleConfig(
        preset="illustrated_comic",
        label="Illustrated Comic / Anime",
        illustration_mode=True,
        contrast=1.22,
        saturation=1.35,
        vignette=0.15,
        accent_color="#ffbe0b",
        secondary_color="#ff006e",
        hud_style="comic_pop",
    ),
    "neon_cyber": FilterStyleConfig(
        preset="neon_cyber",
        label="iQOO Neon Esports",
        illustration_mode=False,
        contrast=1.24,
        saturation=1.28,
        vignette=0.35,
        accent_color="#38bdf8",
        secondary_color="#a855f7",
        hud_style="cyber_hud",
    ),
    "vintage_film": FilterStyleConfig(
        preset="vintage_film",
        label="16mm Cinema Grade",
        illustration_mode=False,
        contrast=1.06,
        saturation=0.82,
        vignette=0.40,
        accent_color="#f59e0b",
        secondary_color="#fde68a",
        hud_style="minimal_cinema",
    ),
    "guitar_chord_hud": FilterStyleConfig(
        preset="guitar_chord_hud",
        label="Guitar Studio & Chords",
        illustration_mode=False,
        contrast=1.12,
        saturation=1.10,
        vignette=0.28,
        accent_color="#fb7185",
        secondary_color="#38bdf8",
        hud_style="music_studio",
    ),
}


def build_initial_plan(analysis: AnalysisResult) -> DirectorPlan:
    """Create a sensible default DirectorPlan from CV/audio analysis."""
    dur = analysis.duration_seconds
    mode: ModeType = analysis.mode
    preset_key = "guitar_chord_hud" if mode == "guitar" else "espn_pro"
    filt = FILTER_PRESETS[preset_key].model_copy(deep=True)

    graphics: List[GraphicInstruction] = []
    highlights: List[HighlightClipPlan] = []

    if mode == "guitar":
        chords = [e for e in analysis.events if e.type == "chord_change"]
        for idx, ch in enumerate(chords, start=1):
            chord_name = ch.metadata.get("chord", ch.label.replace("Chord: ", ""))
            graphics.append(
                GraphicInstruction(
                    id=f"gfx-chord-{idx}",
                    type="chord_hud",
                    start_seconds=ch.start_seconds,
                    end_seconds=ch.end_seconds,
                    text=chord_name,
                    subtext=f"Strum detected · {int(ch.confidence * 100)}% FFT conf",
                    params={"chord": chord_name},
                )
            )
        graphics.append(
            GraphicInstruction(
                id="gfx-title",
                type="lower_third",
                start_seconds=0.4,
                end_seconds=min(dur, 4.2),
                text="LIVE ACOUSTIC SESSION",
                subtext="Shotz.ai Harmonic Chord Director",
            )
        )
        # Create 2 highlight sections
        mid = round(dur * 0.5, 2)
        highlights.append(
            HighlightClipPlan(
                clip_id="clip-01",
                title="Chord Progression Hook",
                start_seconds=0.0,
                end_seconds=min(dur, max(5.0, mid)),
                reason="Detected primary strum cadence",
                confidence=0.86,
            )
        )
        if dur > 7.0:
            highlights.append(
                HighlightClipPlan(
                    clip_id="clip-02",
                    title="Bridge & Finale Strums",
                    start_seconds=max(0.0, round(mid - 1.0, 2)),
                    end_seconds=dur,
                    reason="Sustained harmonic progression",
                    confidence=0.84,
                )
            )
    elif mode == "livestream":
        hcands = [e for e in analysis.events if e.type == "highlight_candidate"]
        for idx, hc in enumerate(hcands[:4], start=1):
            highlights.append(
                HighlightClipPlan(
                    clip_id=f"clip-{idx:02d}",
                    title=hc.label or f"Viral Peak #{idx}",
                    start_seconds=hc.start_seconds,
                    end_seconds=hc.end_seconds,
                    reason=f"Audio + motion peak ({int(hc.confidence * 100)}%)",
                    confidence=hc.confidence,
                    aspect_ratio="9:16",
                )
            )
            graphics.append(
                GraphicInstruction(
                    id=f"gfx-cap-{idx}",
                    type="viral_caption",
                    start_seconds=hc.start_seconds,
                    end_seconds=min(dur, round(hc.start_seconds + 3.2, 2)),
                    text=f"PEAK MOMENT #{idx}",
                    subtext="Auto-clipped by Shotz.ai",
                )
            )
        graphics.append(
            GraphicInstruction(
                id="gfx-stream-l3",
                type="lower_third",
                start_seconds=0.5,
                end_seconds=min(dur, 4.5),
                text="LIVESTREAM HIGHLIGHT CUT",
                subtext=f"{len(highlights)} viral peaks detected · Ready for 9:16",
            )
        )
        if dur > 4.0:
            graphics.append(
                GraphicInstruction(
                    id="gfx-endcard",
                    type="end_card",
                    start_seconds=max(0.0, round(dur - 1.6, 2)),
                    end_seconds=dur,
                    text="CLIPPED BY SHOTZ.AI",
                    subtext="Automated Stream Highlight Engine",
                )
            )
    else:
        # Scoreboard across match
        graphics.append(
            GraphicInstruction(
                id="gfx-scoreboard",
                type="scoreboard",
                start_seconds=0.0,
                end_seconds=dur,
                text=f"{analysis.score.label_a} vs {analysis.score.label_b}",
                subtext="PICKLEBALL DOUBLES · LIVE AI HUD"
                if mode == "pickleball"
                else "SHOTZ.AI BROADCAST HUD",
            )
        )

        rallies = [e for e in analysis.events if e.type == "rally"]
        for idx, r in enumerate(rallies, start=1):
            graphics.append(
                GraphicInstruction(
                    id=f"gfx-rally-{idx}",
                    type="rally_badge",
                    start_seconds=r.start_seconds,
                    end_seconds=r.end_seconds,
                    text=f"RALLY #{idx} LIVE",
                    subtext=r.label,
                )
            )
            graphics.append(
                GraphicInstruction(
                    id=f"gfx-l3-{idx}",
                    type="lower_third",
                    start_seconds=max(0.0, round(r.end_seconds - 0.5, 2)),
                    end_seconds=min(dur, round(r.end_seconds + 2.0, 2)),
                    text=f"POINT COMPLETE · RALLY #{idx}",
                    subtext=f"{r.metadata.get('hits', 2)} paddle hits detected · {round(r.end_seconds - r.start_seconds, 1)}s",
                )
            )

        # Pick top highlight candidates
        hcands = [e for e in analysis.events if e.type == "highlight_candidate"]
        for idx, hc in enumerate(hcands[:4], start=1):
            highlights.append(
                HighlightClipPlan(
                    clip_id=f"clip-{idx:02d}",
                    title=hc.label or f"Highlight Clip #{idx}",
                    start_seconds=hc.start_seconds,
                    end_seconds=hc.end_seconds,
                    reason=f"CV + audio onset score ({int(hc.confidence * 100)}%)",
                    confidence=hc.confidence,
                )
            )

        if not highlights:
            highlights.append(
                HighlightClipPlan(
                    clip_id="clip-01",
                    title="Full Match Cut",
                    start_seconds=0.0,
                    end_seconds=dur,
                    reason="Full source sequence",
                    confidence=0.80,
                )
            )

        # End card
        if dur > 4.0:
            graphics.append(
                GraphicInstruction(
                    id="gfx-endcard",
                    type="end_card",
                    start_seconds=max(0.0, round(dur - 1.8, 2)),
                    end_seconds=dur,
                    text="DIRECTED BY SHOTZ.AI",
                    subtext="Instant Mobile Broadcast & Highlight Engine",
                )
            )

    return DirectorPlan(
        project_id=analysis.video_id,
        mode=mode,
        title=(
            "Pickleball Doubles Showcase"
            if mode == "pickleball"
            else "Livestream Viral Clips"
            if mode == "livestream"
            else "Shotz.ai Director Cut"
        ),
        subtitle=f"{len(highlights)} auto-cut highlights · {filt.label}",
        aspect_ratio="9:16" if mode == "livestream" else "16:9",
        filter=filt,
        score=analysis.score.model_copy(deep=True),
        graphics=graphics,
        highlights=highlights,
        summary=(
            f"Detected {len(highlights)} viral peak clips over {dur:.1f}s."
            if mode == "livestream"
            else f"Detected {len([e for e in analysis.events if e.type == 'rally'])} rallies and "
            f"{len([e for e in analysis.events if e.type == 'shot_impact'])} paddle impacts over {dur:.1f}s."
            if mode != "guitar"
            else f"Detected {len([e for e in analysis.events if e.type == 'chord_change'])} chord transitions over {dur:.1f}s."
        ),
        assistant_reply="Initial DaVinci timeline assembled from CV motion tracks & audio transients. Tell me by voice or chat how you want to style or re-cut it!",
        applied_by="deterministic_director",
    )


def _apply_prompt_deterministic(
    prompt: str,
    analysis: AnalysisResult,
    plan: DirectorPlan,
) -> DirectorPlan:
    """Deterministic NLU fallback that translates natural language prompts into DirectorPlan edits."""
    p = prompt.lower().strip()
    updated = plan.model_copy(deep=True)
    changes: List[str] = []
    dur = analysis.duration_seconds

    # 1. Visual Filter / Illustration Styles
    if any(k in p for k in ["illustrat", "comic", "anime", "cartoon", "sketch", "drawn"]):
        updated.filter = FILTER_PRESETS["illustrated_comic"].model_copy(deep=True)
        changes.append("Activated Illustrated Comic / Anime edge-shader & pop HUD")
    elif any(k in p for k in ["neon", "cyber", "esports", "iqoo", "gaming", "glow"]):
        updated.filter = FILTER_PRESETS["neon_cyber"].model_copy(deep=True)
        changes.append("Switched to iQOO Neon Esports HUD & high-contrast color grade")
    elif any(k in p for k in ["vintage", "retro", "film", "16mm", "cinema", "warm"]):
        updated.filter = FILTER_PRESETS["vintage_film"].model_copy(deep=True)
        changes.append("Applied 16mm Vintage Cinema LUT & minimal HUD")
    elif any(k in p for k in ["espn", "pro", "broadcast", "tv", "sports", "clean"]):
        updated.filter = FILTER_PRESETS["espn_pro"].model_copy(deep=True)
        changes.append("Applied ESPN Pro Broadcast glass scoreboard & LUT")

    # 2. Guitar / Chord Overlay mode
    if any(k in p for k in ["guitar", "chord", "fretboard", "strum", "music"]):
        updated.mode = "guitar"
        if "illustrat" not in p and "neon" not in p:
            updated.filter = FILTER_PRESETS["guitar_chord_hud"].model_copy(deep=True)
        # Extract explicit chord sequence if user mentioned one, e.g. "Am F C G"
        explicit_chords = re.findall(r"\b(A#m|C#m|F#m|G#m|Am|Bm|Cm|Dm|Em|Fm|Gm|A|B|C|D|E|F|G)\b", prompt)
        chords = explicit_chords if len(explicit_chords) >= 2 else ["Am", "F", "C", "G"]
        updated.graphics = [g for g in updated.graphics if g.type != "chord_hud"]
        seg = dur / len(chords)
        for idx, ch in enumerate(chords):
            updated.graphics.append(
                GraphicInstruction(
                    id=f"gfx-chord-{idx+1}",
                    type="chord_hud",
                    start_seconds=round(idx * seg, 2),
                    end_seconds=round(min(dur, (idx + 1) * seg), 2),
                    text=ch,
                    subtext="Guitar Chord Overlay · Fretboard Map",
                    params={"chord": ch},
                )
            )
        changes.append(f"Added Guitar Chord HUD sequence ({' → '.join(chords)})")

    # 3. Aspect ratio / 9:16 Reels / Shorts
    if any(k in p for k in ["9:16", "vertical", "reel", "short", "tiktok", "portrait", "instagram", "youtube short"]):
        updated.aspect_ratio = "9:16"
        for h in updated.highlights:
            h.aspect_ratio = "9:16"
        changes.append("Reframed export pipeline to 9:16 Vertical Shorts/Reels")
    elif any(k in p for k in ["16:9", "landscape", "widescreen", "youtube"]):
        updated.aspect_ratio = "16:9"
        for h in updated.highlights:
            h.aspect_ratio = "16:9"
        changes.append("Set export aspect ratio to 16:9 Widescreen")

    # 4. Score parsing (e.g., "score 7-5" or "score to 11 9")
    score_match = re.search(r"score(?:\s+to|\s+is|\s*:)?\s*(\d{1,2})\s*[-:to\s]+\s*(\d{1,2})", p)
    if score_match:
        updated.score.player_a = int(score_match.group(1))
        updated.score.player_b = int(score_match.group(2))
        updated.score.source = "user_prompt"
        updated.score.verified = True
        changes.append(f"Updated scoreboard to {updated.score.player_a} - {updated.score.player_b}")

    # 5. Team / Player name parsing (e.g., "teams Yagna vs Rahul")
    vs_match = re.search(r"(?:teams?|players?|rename.*?to)\s+([a-z0-9 _]{2,18})\s+vs\.?\s+([a-z0-9 _]{2,18})", prompt, re.I)
    if vs_match:
        updated.score.label_a = vs_match.group(1).strip().title()
        updated.score.label_b = vs_match.group(2).strip().title()
        changes.append(f"Renamed teams to {updated.score.label_a} vs {updated.score.label_b}")

    # 6. Slow-mo / Speed Ramp / Zoom / Viral Captions
    if any(k in p for k in ["slow", "slow-mo", "slowmo", "speed ramp", "replay", "smash"]):
        impacts = [e for e in analysis.events if e.type == "shot_impact"]
        target_t = impacts[-1].timestamp_seconds if impacts else round(dur * 0.65, 2)
        updated.graphics.append(
            GraphicInstruction(
                id=f"gfx-slowmo-{len(updated.graphics)+1}",
                type="speed_ramp",
                start_seconds=max(0.0, round(target_t - 0.8, 2)),
                end_seconds=min(dur, round(target_t + 1.2, 2)),
                text="0.5x IMPACT SLOW-MO",
                subtext="AI Speed Ramp Keyframe",
                params={"rate": 0.5},
            )
        )
        changes.append(f"Inserted 0.5x AI Speed-Ramp at {target_t:.1f}s")

    if any(k in p for k in ["zoom", "punch", "dynamic", "camera", "track"]):
        impacts = [e for e in analysis.events if e.type == "shot_impact"]
        z_t = impacts[0].timestamp_seconds if impacts else round(dur * 0.4, 2)
        updated.graphics.append(
            GraphicInstruction(
                id=f"gfx-zoom-{len(updated.graphics)+1}",
                type="zoom_focus",
                start_seconds=max(0.0, round(z_t - 0.5, 2)),
                end_seconds=min(dur, round(z_t + 2.0, 2)),
                text="AUTO-TRACK ZOOM 1.28x",
                subtext="Dynamic Subject Follow",
                params={"zoom": 1.28},
            )
        )
        changes.append("Added AI Auto-Track Zoom punch-in on active exchange")

    if any(k in p for k in ["caption", "subtitle", "viral", "hype", "text", "hook"]):
        updated.graphics.append(
            GraphicInstruction(
                id=f"gfx-cap-{len(updated.graphics)+1}",
                type="viral_caption",
                start_seconds=0.5,
                end_seconds=min(dur, 4.0),
                text="WATCH THIS RALLY",
                subtext="WAIT FOR THE NET EXCHANGE",
            )
        )
        if dur > 9.0:
            updated.graphics.append(
                GraphicInstruction(
                    id=f"gfx-cap-{len(updated.graphics)+2}",
                    type="viral_caption",
                    start_seconds=round(dur * 0.52, 2),
                    end_seconds=min(dur, round(dur * 0.52 + 3.2, 2)),
                    text="INSANE REFLEXES!",
                    subtext="AUTO-HIGHLIGHTED BY SHOTZ.AI",
                )
            )
        changes.append("Added kinetic viral hook captions onto V3 timeline")

    # 7. Merge / Clip trimming instructions
    if any(k in p for k in ["merge", "single clip", "one full", "combine"]):
        updated.highlights = [
            HighlightClipPlan(
                clip_id="clip-01",
                title="Combined Master Rally Cut",
                start_seconds=round(max(0.0, min(h.start_seconds for h in updated.highlights)), 2),
                end_seconds=round(min(dur, max(h.end_seconds for h in updated.highlights)), 2),
                reason="Merged per user director command",
                confidence=0.92,
                aspect_ratio=updated.aspect_ratio,
            )
        ]
        changes.append("Merged highlight clips into one unified master cut")

    if not changes:
        # Generic creative polish if user gave open-ended prompt
        updated.filter = FILTER_PRESETS["neon_cyber"].model_copy(deep=True)
        updated.graphics.append(
            GraphicInstruction(
                id=f"gfx-custom-{len(updated.graphics)+1}",
                type="viral_caption",
                start_seconds=1.0,
                end_seconds=min(dur, 4.5),
                text=prompt[:34].upper(),
                subtext="Custom AI Director Directive",
            )
        )
        changes.append(f"Applied custom directive: '{prompt[:60]}'")

    updated.subtitle = f"{len(updated.highlights)} clips · {updated.filter.label} · {updated.aspect_ratio}"
    updated.prompt_history.append(prompt)
    updated.applied_by = "deterministic_director"
    updated.assistant_reply = "Done! " + " · ".join(changes) + ". Timeline & live preview updated."
    return updated


def run_director_prompt(
    prompt: str,
    analysis: AnalysisResult,
    current_plan: DirectorPlan,
) -> DirectorPlan:
    """Use Claude API when ANTHROPIC_API_KEY is configured, with automatic deterministic fallback."""
    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    model_name = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514").strip() or "claude-sonnet-4-20250514"

    if not api_key or anthropic is None:
        return _apply_prompt_deterministic(prompt, analysis, current_plan)

    system_prompt = (
        "You are Shotz.ai's AI Broadcast Director. You receive structured video telemetry "
        "(duration, detected rallies/chords/impacts, current scoreboard, current DirectorPlan JSON) "
        "and a user's voice or text instruction. Return ONLY valid JSON matching the requested schema updates.\n"
        "Allowed filter.preset values: espn_pro, illustrated_comic, neon_cyber, vintage_film, guitar_chord_hud.\n"
        "Allowed graphic types: scoreboard, lower_third, rally_badge, chord_hud, speed_ramp, zoom_focus, viral_caption, end_card.\n"
        "Clamp all start_seconds and end_seconds strictly within [0, duration_seconds]."
    )

    compact_events = [
        {
            "id": e.event_id,
            "type": e.type,
            "start": e.start_seconds,
            "end": e.end_seconds,
            "label": e.label,
            "conf": e.confidence,
        }
        for e in analysis.events[:16]
    ]

    user_msg = json.dumps(
        {
            "duration_seconds": analysis.duration_seconds,
            "mode": analysis.mode,
            "events": compact_events,
            "current_plan": current_plan.model_dump(),
            "user_instruction": prompt,
            "instructions": (
                "Return a JSON object with keys: title, subtitle, aspect_ratio ('16:9' or '9:16'), "
                "filter (with preset, label, illustration_mode, contrast, saturation, vignette, accent_color, secondary_color, hud_style), "
                "score (label_a, label_b, player_a, player_b, source, verified), "
                "graphics (array), highlights (array), summary, assistant_reply."
            ),
        }
    )

    try:
        client = anthropic.Anthropic(api_key=api_key, timeout=15.0)
        resp = client.messages.create(
            model=model_name,
            max_tokens=1600,
            system=system_prompt,
            messages=[{"role": "user", "content": user_msg}],
        )
        raw_text = "".join(
            block.text for block in resp.content if getattr(block, "type", "") == "text"
        ).strip()

        # Strip optional markdown fences
        if raw_text.startswith("```"):
            raw_text = re.sub(r"^```(?:json)?\s*", "", raw_text)
            raw_text = re.sub(r"\s*```$", "", raw_text)

        parsed = json.loads(raw_text)
        dur = analysis.duration_seconds

        # Validate & clamp timestamps safely
        merged = current_plan.model_copy(deep=True)
        merged.title = str(parsed.get("title", merged.title))
        merged.subtitle = str(parsed.get("subtitle", merged.subtitle))
        merged.aspect_ratio = "9:16" if parsed.get("aspect_ratio") == "9:16" else "16:9"
        if "filter" in parsed and isinstance(parsed["filter"], dict):
            merged.filter = FilterStyleConfig(**parsed["filter"])
        if "score" in parsed and isinstance(parsed["score"], dict):
            merged.score = merged.score.model_copy(update=parsed["score"])
        if "graphics" in parsed and isinstance(parsed["graphics"], list):
            clean_gfx: List[GraphicInstruction] = []
            for idx, g in enumerate(parsed["graphics"]):
                s = max(0.0, min(dur, float(g.get("start_seconds", 0.0))))
                e = max(s + 0.2, min(dur, float(g.get("end_seconds", dur))))
                g["id"] = str(g.get("id", f"gfx-claude-{idx+1}"))
                g["start_seconds"] = round(s, 2)
                g["end_seconds"] = round(e, 2)
                clean_gfx.append(GraphicInstruction(**g))
            merged.graphics = clean_gfx
        if "highlights" in parsed and isinstance(parsed["highlights"], list):
            clean_hl: List[HighlightClipPlan] = []
            for idx, h in enumerate(parsed["highlights"]):
                s = max(0.0, min(dur, float(h.get("start_seconds", 0.0))))
                e = max(s + 0.5, min(dur, float(h.end_seconds if hasattr(h, "end_seconds") else h.get("end_seconds", dur))))
                h["clip_id"] = str(h.get("clip_id", f"clip-{idx+1:02d}"))
                h["start_seconds"] = round(s, 2)
                h["end_seconds"] = round(e, 2)
                clean_hl.append(HighlightClipPlan(**h))
            if clean_hl:
                merged.highlights = clean_hl
        merged.summary = str(parsed.get("summary", merged.summary))
        merged.assistant_reply = str(
            parsed.get("assistant_reply", "Claude Director updated the production timeline.")
        )
        merged.applied_by = f"claude_api ({model_name})"
        merged.prompt_history.append(prompt)
        return merged
    except Exception:
        fallback = _apply_prompt_deterministic(prompt, analysis, current_plan)
        fallback.assistant_reply += " (Used local deterministic fallback.)"
        return fallback
