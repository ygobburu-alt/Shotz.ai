"""OpenCV + FFmpeg H.264 rendering engine for Shotz.ai."""

from __future__ import annotations

import os
import subprocess
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import imageio_ffmpeg
import numpy as np

from server.models import AnalysisResult, DirectorPlan, HighlightClipPlan


RenderProgressCb = Optional[Callable[[int, str], None]]


def _hex_to_bgr(hex_str: str, fallback: Tuple[int, int, int] = (160, 245, 0)) -> Tuple[int, int, int]:
    s = (hex_str or "").lstrip("#")
    if len(s) != 6:
        return fallback
    try:
        r = int(s[0:2], 16)
        g = int(s[2:4], 16)
        b = int(s[4:6], 16)
        return (b, g, r)
    except ValueError:
        return fallback


def _apply_filter(frame: np.ndarray, plan: DirectorPlan) -> np.ndarray:
    """Apply selected broadcast/illustration/cinema LUT to a BGR frame."""
    f = plan.filter
    out = frame

    if f.illustration_mode:
        # Fast comic / anime edge-ink shader
        h, w = out.shape[:2]
        small = cv2.resize(out, (max(160, w // 2), max(90, h // 2)))
        color = cv2.bilateralFilter(small, d=7, sigmaColor=65, sigmaSpace=65)
        color = cv2.resize(color, (w, h), interpolation=cv2.INTER_LINEAR)
        # Posterize slightly for illustrated feel
        color = (color // 24) * 24 + 12

        gray = cv2.cvtColor(out, cv2.COLOR_BGR2GRAY)
        gray = cv2.medianBlur(gray, 5)
        edges = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 9, 7
        )
        edges_bgr = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
        out = cv2.bitwise_and(color, edges_bgr)
    elif f.preset == "neon_cyber":
        # Boost contrast & cool cyan/purple shadows
        out = cv2.convertScaleAbs(out, alpha=1.18, beta=-8)
        b, g, r = cv2.split(out)
        b = np.clip(b.astype(np.int16) + 18, 0, 255).astype(np.uint8)
        r = np.clip(r.astype(np.int16) + 8, 0, 255).astype(np.uint8)
        out = cv2.merge((b, g, r))
    elif f.preset == "vintage_film":
        # Warm film grade
        out = cv2.convertScaleAbs(out, alpha=1.04, beta=4)
        b, g, r = cv2.split(out)
        r = np.clip(r.astype(np.int16) + 16, 0, 255).astype(np.uint8)
        g = np.clip(g.astype(np.int16) + 6, 0, 255).astype(np.uint8)
        b = np.clip(b.astype(np.int16) - 12, 0, 255).astype(np.uint8)
        out = cv2.merge((b, g, r))
    else:
        # Crisp ESPN / Studio broadcast boost
        out = cv2.convertScaleAbs(out, alpha=f.contrast, beta=2)

    return out


def _draw_alpha_rect(
    img: np.ndarray,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    color: Tuple[int, int, int],
    alpha: float = 0.78,
) -> None:
    h, w = img.shape[:2]
    x1c, y1c = max(0, x1), max(0, y1)
    x2c, y2c = min(w, x2), min(h, y2)
    if x2c <= x1c or y2c <= y1c:
        return
    roi = img[y1c:y2c, x1c:x2c]
    overlay = np.full_like(roi, color)
    cv2.addWeighted(overlay, alpha, roi, 1.0 - alpha, 0, roi)


def _draw_overlays(
    frame: np.ndarray,
    t_sec: float,
    plan: DirectorPlan,
    include_overlays: bool = True,
) -> np.ndarray:
    """Compose scoreboard, lower-thirds, rally badges, chord HUD, and captions."""
    if not include_overlays:
        return frame

    h, w = frame.shape[:2]
    accent = _hex_to_bgr(plan.filter.accent_color, (160, 245, 0))
    secondary = _hex_to_bgr(plan.filter.secondary_color, (245, 217, 0))

    active_gfx = [
        g for g in plan.graphics if g.start_seconds <= t_sec <= g.end_seconds
    ]

    # Dynamic zoom punch-in if zoom_focus active
    for g in active_gfx:
        if g.type == "zoom_focus":
            zf = float(g.params.get("zoom", 1.22))
            zf = max(1.05, min(1.5, zf))
            nw, nh = int(w / zf), int(h / zf)
            x0, y0 = (w - nw) // 2, (h - nh) // 2
            cropped = frame[y0 : y0 + nh, x0 : x0 + nw]
            frame = cv2.resize(cropped, (w, h), interpolation=cv2.INTER_LINEAR)
            break

    # 1. Scoreboard (top-left title-safe)
    if any(g.type == "scoreboard" for g in active_gfx):
        box_w = min(int(w * 0.44), 390)
        _draw_alpha_rect(frame, 18, 16, 18 + box_w, 64, (14, 18, 28), 0.84)
        cv2.rectangle(frame, (18, 16), (23, 64), accent, -1)

        score_txt = f"{plan.score.label_a[:11]}  {plan.score.player_a} - {plan.score.player_b}  {plan.score.label_b[:11]}"
        cv2.putText(
            frame,
            score_txt,
            (32, 41),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.54,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            f"SHOTZ.AI | {plan.filter.label.upper()}",
            (32, 57),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.36,
            accent,
            1,
            cv2.LINE_AA,
        )

    # 2. Rally badge (top-right)
    rally_gfx = [g for g in active_gfx if g.type == "rally_badge"]
    if rally_gfx:
        rg = rally_gfx[0]
        rx1 = max(20, w - 185)
        _draw_alpha_rect(frame, rx1, 16, w - 18, 48, (18, 22, 34), 0.85)
        cv2.circle(frame, (rx1 + 16, 32), 5, (60, 75, 255), -1)
        cv2.putText(
            frame,
            rg.text[:16],
            (rx1 + 28, 37),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

    # 3. Guitar Chord HUD
    chord_gfx = [g for g in active_gfx if g.type == "chord_hud"]
    if chord_gfx:
        cg = chord_gfx[0]
        _draw_alpha_rect(frame, w - 190, 62, w - 18, 146, (16, 20, 32), 0.86)
        cv2.rectangle(frame, (w - 190, 62), (w - 18, 66), secondary, -1)
        cv2.putText(
            frame,
            "CHORD DETECTED",
            (w - 178, 84),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.38,
            secondary,
            1,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            cg.text[:6],
            (w - 172, 128),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.25,
            (255, 255, 255),
            3,
            cv2.LINE_AA,
        )

    # 4. Viral Caption (upper-center / lower-center)
    cap_gfx = [g for g in active_gfx if g.type == "viral_caption"]
    if cap_gfx:
        cg = cap_gfx[-1]
        txt = cg.text.upper()[:28]
        (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.72, 2)
        cx = max(20, (w - tw) // 2)
        _draw_alpha_rect(frame, cx - 14, int(h * 0.74), cx + tw + 14, int(h * 0.74) + th + 18, (10, 12, 20), 0.78)
        cv2.putText(
            frame,
            txt,
            (cx, int(h * 0.74) + th + 8),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.72,
            accent,
            2,
            cv2.LINE_AA,
        )

    # 5. Lower-third callout
    l3_gfx = [g for g in active_gfx if g.type == "lower_third"]
    if l3_gfx:
        lg = l3_gfx[-1]
        y1 = h - 78
        _draw_alpha_rect(frame, 18, y1, min(w - 18, 430), h - 18, (14, 18, 28), 0.88)
        cv2.rectangle(frame, (18, y1), (24, h - 18), secondary, -1)
        cv2.putText(
            frame,
            lg.text.replace("·", "|")[:32],
            (34, y1 + 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            lg.subtext.replace("·", "|")[:44],
            (34, y1 + 46),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.39,
            (205, 215, 230),
            1,
            cv2.LINE_AA,
        )

    # 6. End card
    end_gfx = [g for g in active_gfx if g.type == "end_card"]
    if end_gfx:
        eg = end_gfx[-1]
        _draw_alpha_rect(frame, 0, h - 64, w, h, (8, 10, 18), 0.85)
        cv2.putText(
            frame,
            eg.text,
            (24, h - 34),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.62,
            accent,
            2,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            eg.subtext,
            (24, h - 14),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.40,
            (225, 230, 240),
            1,
            cv2.LINE_AA,
        )

    return frame


def render_project_outputs(
    source_video: str,
    output_dir: str,
    analysis: AnalysisResult,
    plan: DirectorPlan,
    include_overlays: bool = True,
    export_vertical_clips: bool = True,
    on_progress: RenderProgressCb = None,
) -> Dict[str, object]:
    """Render full processed H.264 broadcast video and extract highlight clips."""
    os.makedirs(output_dir, exist_ok=True)
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    main_mp4 = os.path.join(output_dir, "processed_broadcast.mp4")

    cap = cv2.VideoCapture(source_video)
    if not cap.isOpened():
        raise RuntimeError(f"Unable to open source video: {source_video}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 848)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 478)
    # Ensure even dimensions for yuv420p libx264
    even_w = width if width % 2 == 0 else width - 1
    even_h = height if height % 2 == 0 else height - 1

    if on_progress:
        on_progress(10, "Starting OpenCV + FFmpeg H.264 broadcast render...")

    # Pipe raw BGR frames into ffmpeg, muxing audio from source_video if present
    import tempfile
    err_log = tempfile.NamedTemporaryFile(suffix=".log", delete=False)
    err_log_path = err_log.name
    err_log.close()

    cmd = [
        ffmpeg_exe,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{even_w}x{even_h}",
        "-r",
        f"{fps:.3f}",
        "-i",
        "-",
    ]
    if analysis.has_audio:
        cmd += ["-i", source_video, "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "128k"]
    else:
        cmd += ["-map", "0:v:0"]

    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-shortest",
        main_mp4,
    ]

    with open(err_log_path, "wb") as err_f:
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=err_f,
        )

        idx = 0
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            if frame.shape[1] != even_w or frame.shape[0] != even_h:
                frame = cv2.resize(frame, (even_w, even_h))

            t_sec = idx / fps
            styled = _apply_filter(frame, plan)
            composited = _draw_overlays(styled, t_sec, plan, include_overlays=include_overlays)

            try:
                if proc.stdin:
                    proc.stdin.write(composited.tobytes())
            except BrokenPipeError:
                break

            idx += 1
            if on_progress and idx % max(1, total_frames // 8) == 0:
                pct = 15 + int(55 * (idx / max(1, total_frames)))
                on_progress(min(70, pct), f"Compositing frame {idx}/{total_frames}...")

        cap.release()
        if proc.stdin:
            proc.stdin.close()
        proc.wait(timeout=120)

    err_text = ""
    if os.path.exists(err_log_path):
        try:
            err_text = open(err_log_path, "r", errors="ignore").read()
            os.remove(err_log_path)
        except OSError:
            pass

    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg render failed: {err_text[-400:]}")

    if on_progress:
        on_progress(76, "Slicing highlight clips & 9:16 social reels...")

    clips_meta: List[HighlightClipPlan] = []
    for c_idx, hc in enumerate(plan.highlights, start=1):
        start = max(0.0, round(hc.start_seconds, 2))
        end = min(analysis.duration_seconds, round(hc.end_seconds, 2))
        if end - start < 0.8:
            end = min(analysis.duration_seconds, start + 2.0)

        clip_name = f"{hc.clip_id}.mp4"
        clip_path = os.path.join(output_dir, clip_name)
        slice_cmd = [
            ffmpeg_exe,
            "-y",
            "-ss",
            f"{start:.2f}",
            "-to",
            f"{end:.2f}",
            "-i",
            main_mp4,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            clip_path,
        ]
        subprocess.run(slice_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45)

        vert_name: Optional[str] = None
        if export_vertical_clips:
            v_file = f"{hc.clip_id}_9x16.mp4"
            v_path = os.path.join(output_dir, v_file)
            v_cmd = [
                ffmpeg_exe,
                "-y",
                "-ss",
                f"{start:.2f}",
                "-to",
                f"{end:.2f}",
                "-i",
                main_mp4,
                "-vf",
                "crop=ih*9/16:ih:(iw-ih*9/16)/2:0,scale=720:1280",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "24",
                "-c:a",
                "aac",
                "-movflags",
                "+faststart",
                v_path,
            ]
            res_v = subprocess.run(v_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45)
            if res_v.returncode == 0 and os.path.exists(v_path):
                vert_name = v_file

        updated_hc = hc.model_copy(deep=True)
        updated_hc.exported_url = f"/api/projects/{plan.project_id}/media/{clip_name}"
        if vert_name:
            updated_hc.exported_vertical_url = f"/api/projects/{plan.project_id}/media/{vert_name}"
        clips_meta.append(updated_hc)

        if on_progress:
            on_progress(
                min(96, 76 + int(20 * (c_idx / max(1, len(plan.highlights))))),
                f"Exported highlight {c_idx}/{len(plan.highlights)}...",
            )

    if on_progress:
        on_progress(100, "Broadcast render & highlight clips ready!")

    return {
        "main_video_url": f"/api/projects/{plan.project_id}/media/processed_broadcast.mp4",
        "clips": [c.model_dump() for c in clips_meta],
    }
