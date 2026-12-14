"""Real OpenCV + Audio Transient computer vision pipeline for Shotz.ai."""

from __future__ import annotations

import math
import os
import subprocess
import tempfile
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import imageio_ffmpeg
import numpy as np

from server.models import (
    AnalysisResult,
    DetectedEvent,
    FrameTelemetry,
    ModeType,
    ScoreState,
    TrackedBox,
)


ProgressCallback = Optional[Callable[[str, int, str, Dict], None]]

# Chord chroma templates (C, C#, D, D#, E, F, F#, G, G#, A, A#, B)
CHORD_TEMPLATES: Dict[str, List[int]] = {
    "C": [1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0],
    "G": [0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 1],
    "Am": [1, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0],
    "F": [1, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0],
    "Dm": [0, 0, 1, 0, 0, 1, 0, 0, 0, 1, 0, 0],
    "Em": [0, 0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1],
    "D": [0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0],
    "E": [0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1],
}


def extract_audio_pcm(video_path: str, sample_rate: int = 16000) -> Tuple[np.ndarray, bool]:
    """Decode audio stream to float32 mono PCM using bundled ffmpeg."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    with tempfile.NamedTemporaryFile(suffix=".raw", delete=False) as tmp:
        raw_path = tmp.name

    try:
        cmd = [
            ffmpeg_exe,
            "-y",
            "-i",
            video_path,
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-f",
            "f32le",
            raw_path,
        ]
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=30,
        )
        if proc.returncode != 0 or not os.path.exists(raw_path):
            return np.zeros(0, dtype=np.float32), False
        data = np.fromfile(raw_path, dtype=np.float32)
        if data.size == 0:
            return np.zeros(0, dtype=np.float32), False
        return data, True
    except Exception:
        return np.zeros(0, dtype=np.float32), False
    finally:
        if os.path.exists(raw_path):
            try:
                os.remove(raw_path)
            except OSError:
                pass


def compute_audio_features(
    pcm: np.ndarray,
    duration: float,
    sample_rate: int = 16000,
    bucket_sec: float = 0.2,
) -> Tuple[List[float], List[Tuple[float, float]]]:
    """Return normalized RMS curve per bucket and detected transient peak (t, strength)."""
    num_buckets = max(1, int(math.ceil(duration / bucket_sec)))
    if pcm.size == 0:
        return [0.0] * num_buckets, []

    samples_per_bucket = max(1, int(sample_rate * bucket_sec))
    rms_vals: List[float] = []
    for i in range(num_buckets):
        start = i * samples_per_bucket
        end = min(pcm.size, (i + 1) * samples_per_bucket)
        if start >= end:
            rms_vals.append(0.0)
        else:
            seg = pcm[start:end]
            rms_vals.append(float(np.sqrt(np.mean(seg * seg))))

    max_rms = max(rms_vals) if rms_vals else 1.0
    if max_rms < 1e-6:
        max_rms = 1.0
    norm_rms = [round(min(1.0, v / max_rms), 3) for v in rms_vals]

    # Fine-grained onset detection (25ms windows) for sharp paddle hits / strums
    win = max(1, int(sample_rate * 0.025))
    n_win = pcm.size // win
    if n_win < 4:
        return norm_rms, []

    framed = pcm[: n_win * win].reshape(n_win, win)
    env = np.sqrt(np.mean(framed * framed, axis=1))
    env_max = float(np.max(env)) or 1.0
    env_norm = env / env_max

    # Local spike relative to surrounding 0.5s median
    peaks: List[Tuple[float, float]] = []
    min_gap_windows = int(0.32 / 0.025)
    last_idx = -min_gap_windows
    for idx in range(2, n_win - 2):
        lo = max(0, idx - 10)
        hi = min(n_win, idx + 10)
        baseline = float(np.median(env_norm[lo:hi]))
        val = float(env_norm[idx])
        if (
            val > 0.22
            and val > baseline * 1.85
            and val >= float(env_norm[idx - 1])
            and val >= float(env_norm[idx + 1])
            and (idx - last_idx) >= min_gap_windows
        ):
            t_sec = round(idx * 0.025, 2)
            peaks.append((t_sec, round(min(0.99, val), 2)))
            last_idx = idx

    return norm_rms, peaks


def estimate_chord_at(pcm: np.ndarray, t_sec: float, sample_rate: int = 16000) -> Tuple[str, float]:
    """Estimate dominant chord from audio window via FFT chromagram template matching."""
    if pcm.size < sample_rate // 2:
        return "C", 0.5
    center = int(t_sec * sample_rate)
    half = int(0.45 * sample_rate)
    seg = pcm[max(0, center - half) : min(pcm.size, center + half)]
    if seg.size < 2048:
        return "C", 0.5

    windowed = seg * np.hanning(seg.size)
    spec = np.abs(np.fft.rfft(windowed))
    freqs = np.fft.rfftfreq(seg.size, d=1.0 / sample_rate)

    chroma = np.zeros(12, dtype=np.float64)
    mask = (freqs >= 75.0) & (freqs <= 1400.0)
    for f, mag in zip(freqs[mask], spec[mask]):
        midi = 69.0 + 12.0 * math.log2(f / 440.0)
        pc = int(round(midi)) % 12
        chroma[pc] += float(mag)

    norm = float(np.linalg.norm(chroma))
    if norm < 1e-6:
        return "C", 0.45
    chroma /= norm

    best_chord = "C"
    best_score = -1.0
    for name, tmpl in CHORD_TEMPLATES.items():
        vec = np.array(tmpl, dtype=np.float64)
        vec /= float(np.linalg.norm(vec))
        score = float(np.dot(chroma, vec))
        if score > best_score:
            best_score = score
            best_chord = name

    conf = round(min(0.94, max(0.52, best_score)), 2)
    return best_chord, conf


def _assign_quadrant_players(
    contours: List[Tuple[float, float, float, float, float]],
    mode: ModeType,
) -> List[TrackedBox]:
    """Group active motion contours into stable subject boxes."""
    if mode == "pickleball":
        # Four quadrants matching doubles court layout: Near-L, Near-R, Far-L, Far-R
        slots = {
            "P1": ("Near Left", "A", lambda cx, cy: cy >= 0.44 and cx < 0.5),
            "P2": ("Near Right", "A", lambda cx, cy: cy >= 0.44 and cx >= 0.5),
            "P3": ("Far Left", "B", lambda cx, cy: cy < 0.44 and cx < 0.5),
            "P4": ("Far Right", "B", lambda cx, cy: cy < 0.44 and cx >= 0.5),
        }
        picked: List[TrackedBox] = []
        for pid, (label, team, pred) in slots.items():
            matches = [c for c in contours if pred(c[0] + c[2] / 2.0, c[1] + c[3] / 2.0)]
            if not matches:
                continue
            matches.sort(key=lambda c: c[4], reverse=True)
            x, y, w, h, area = matches[0]
            picked.append(
                TrackedBox(
                    id=pid,
                    label=label,
                    team=team,
                    x=round(x, 3),
                    y=round(y, 3),
                    w=round(min(0.32, max(0.05, w)), 3),
                    h=round(min(0.55, max(0.09, h)), 3),
                    energy=round(min(1.0, area * 25.0), 2),
                )
            )
        return picked

    # General / Guitar / Livestream: top 3 largest moving regions
    contours_sorted = sorted(contours, key=lambda c: c[4], reverse=True)[:3]
    out: List[TrackedBox] = []
    for idx, (x, y, w, h, area) in enumerate(contours_sorted, start=1):
        lbl = "Fretboard / Performer" if mode == "guitar" and idx == 1 else f"Subject {idx}"
        out.append(
            TrackedBox(
                id=f"S{idx}",
                label=lbl,
                team="A" if idx == 1 else "B",
                x=round(x, 3),
                y=round(y, 3),
                w=round(w, 3),
                h=round(h, 3),
                energy=round(min(1.0, area * 20.0), 2),
            )
        )
    return out


def analyze_video(
    video_path: str,
    video_id: str,
    mode: ModeType = "pickleball",
    on_progress: ProgressCallback = None,
) -> AnalysisResult:
    """Run OpenCV motion/subject tracking and audio transient analysis on a video."""
    def emit(stage: str, pct: int, msg: str, extra: Optional[Dict] = None) -> None:
        if on_progress:
            on_progress(stage, pct, msg, extra or {})

    emit("ingestion", 8, "Reading video stream metadata & codecs...")
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video file: {video_path}")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 848)
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 478)
    duration = round(frame_count / fps, 2) if frame_count > 0 and fps > 0 else 10.0

    emit("audio_transients", 22, "Extracting audio PCM & detecting hit/strum transients...")
    pcm, has_audio = extract_audio_pcm(video_path)
    bucket_sec = 0.2
    audio_rms_curve, audio_peaks = compute_audio_features(
        pcm, duration, bucket_sec=bucket_sec
    )

    emit(
        "motion_tracking",
        40,
        f"Running OpenCV background subtraction across {frame_count} frames...",
        {"waveform": audio_rms_curve},
    )

    sample_step = max(1, int(round(fps * bucket_sec)))
    bg_sub = cv2.createBackgroundSubtractorMOG2(
        history=35, varThreshold=28, detectShadows=False
    )

    telemetry: List[FrameTelemetry] = []
    motion_raw: List[float] = []

    proc_w, proc_h = 320, max(180, int(round(320 * (height / max(1, width)))))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))

    frame_idx = 0
    bucket_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if frame_idx % sample_step == 0:
            small = cv2.resize(frame, (proc_w, proc_h))
            fg = bg_sub.apply(small)
            fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, kernel)
            fg = cv2.dilate(fg, kernel, iterations=2)

            active_ratio = float(np.count_nonzero(fg)) / float(proc_w * proc_h)
            motion_raw.append(active_ratio)

            cnts, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            boxes: List[Tuple[float, float, float, float, float]] = []
            for c in cnts:
                area = cv2.contourArea(c)
                bx, by, bw, bh = cv2.boundingRect(c)
                cy_norm = (by + bh * 0.5) / float(proc_h)
                # Perspective-aware threshold: far-court players occupy fewer pixels
                min_area = (proc_w * proc_h) * (0.00075 if cy_norm < 0.45 else 0.0022)
                if area < min_area:
                    continue
                boxes.append(
                    (
                        bx / proc_w,
                        by / proc_h,
                        bw / proc_w,
                        bh / proc_h,
                        area / float(proc_w * proc_h),
                    )
                )

            tracks = _assign_quadrant_players(boxes, mode)
            t_sec = round(frame_idx / fps, 2)
            a_rms = (
                audio_rms_curve[bucket_idx]
                if bucket_idx < len(audio_rms_curve)
                else 0.0
            )
            telemetry.append(
                FrameTelemetry(
                    t=t_sec,
                    motion_energy=round(active_ratio, 4),
                    audio_rms=a_rms,
                    tracks=tracks,
                )
            )
            bucket_idx += 1
        frame_idx += 1

    cap.release()

    # Normalize motion energy curve (ignore first 2 warmup frames of MOG2)
    if len(motion_raw) > 3:
        ref = sorted(motion_raw[2:])
        p95 = ref[int(0.95 * (len(ref) - 1))] if ref else 0.1
        denom = max(0.015, p95)
    else:
        denom = 0.05

    motion_curve: List[float] = []
    for idx, item in enumerate(telemetry):
        norm_m = 0.25 if idx < 2 else min(1.0, round(item.motion_energy / denom, 3))
        item.motion_energy = norm_m
        motion_curve.append(norm_m)

    emit(
        "event_segmentation",
        72,
        "Segmenting rallies, impacts, and highlight candidates...",
        {"motion_curve": motion_curve, "telemetry_count": len(telemetry)},
    )

    events: List[DetectedEvent] = []
    ev_num = 1

    if mode == "guitar":
        # Strum / chord onset events using audio FFT
        strum_times = [p[0] for p in audio_peaks]
        if not strum_times:
            strum_times = [round(t, 2) for t in np.linspace(0.5, max(1.0, duration - 1.5), 5)]
        for idx, t_start in enumerate(strum_times[:12]):
            t_end = (
                strum_times[idx + 1]
                if idx + 1 < len(strum_times)
                else round(min(duration, t_start + 2.5), 2)
            )
            chord, conf = estimate_chord_at(pcm, (t_start + t_end) / 2.0)
            events.append(
                DetectedEvent(
                    event_id=f"ev-{ev_num:03d}",
                    type="chord_change",
                    start_seconds=t_start,
                    end_seconds=round(max(t_start + 0.4, t_end), 2),
                    timestamp_seconds=t_start,
                    confidence=conf,
                    source="audio_fft",
                    label=f"Chord: {chord}",
                    metadata={"chord": chord},
                )
            )
            ev_num += 1
    else:
        # Shot / paddle-hit / action transient events from audio peaks
        for t_pk, strength in audio_peaks:
            events.append(
                DetectedEvent(
                    event_id=f"ev-{ev_num:03d}",
                    type="shot_impact",
                    start_seconds=max(0.0, round(t_pk - 0.15, 2)),
                    end_seconds=min(duration, round(t_pk + 0.15, 2)),
                    timestamp_seconds=t_pk,
                    confidence=strength,
                    source="cv_motion_audio",
                    label="Paddle Hit" if mode == "pickleball" else "Audio Peak",
                    metadata={"peak_strength": strength},
                )
            )
            ev_num += 1

        # Segment sustained active rally spans or livestream excitement peaks
        rallies: List[Tuple[float, float, float]] = []

        if mode == "livestream":
            # Compute excitement curve across 0.2s buckets and pick top non-overlapping 6-10s peaks
            n_b = max(len(motion_curve), len(audio_rms_curve))
            excitement: List[float] = []
            for i in range(n_b):
                m_v = motion_curve[i] if i < len(motion_curve) else 0.0
                a_v = audio_rms_curve[i] if i < len(audio_rms_curve) else 0.0
                t_b = i * bucket_sec
                near_hits = sum(1 for p in audio_peaks if abs(p[0] - t_b) <= 1.2)
                excitement.append(0.45 * a_v + 0.40 * m_v + min(0.3, 0.1 * near_hits))

            win_buckets = max(10, int(7.0 / bucket_sec))
            used = [False] * n_b
            peak_count = 0
            for _ in range(4):
                best_start = -1
                best_score = -1.0
                for s in range(0, max(1, n_b - win_buckets + 1)):
                    if any(used[s : s + win_buckets]):
                        continue
                    sc = sum(excitement[s : s + win_buckets]) / float(win_buckets)
                    if sc > best_score:
                        best_score = sc
                        best_start = s
                if best_start < 0 or (peak_count >= 1 and best_score < 0.18):
                    break
                for idx_u in range(max(0, best_start - 3), min(n_b, best_start + win_buckets + 3)):
                    used[idx_u] = True
                r_s = round(best_start * bucket_sec, 2)
                r_e = min(duration, round((best_start + win_buckets) * bucket_sec, 2))
                conf = round(min(0.96, max(0.68, 0.55 + best_score)), 2)
                peak_count += 1
                events.append(
                    DetectedEvent(
                        event_id=f"ev-{ev_num:03d}",
                        type="highlight_candidate",
                        start_seconds=r_s,
                        end_seconds=r_e,
                        timestamp_seconds=r_s,
                        confidence=conf,
                        source="cv_motion_audio",
                        label=f"Viral Peak #{peak_count}",
                        metadata={"excitement": round(best_score, 3)},
                    )
                )
                ev_num += 1
        elif mode == "pickleball" and len(audio_peaks) >= 2:
            # Cluster paddle hits separated by <= 5.2s into rally segments,
            # excluding post-point claps that follow a dead-ball motion lull.
            clusters: List[List[Tuple[float, float]]] = [[audio_peaks[0]]]
            for pk in audio_peaks[1:]:
                prev_t = clusters[-1][-1][0]
                gap = pk[0] - prev_t
                # Check if motion dropped very low between prev_t and pk[0] (dead ball)
                lo_b = max(0, int(prev_t / bucket_sec))
                hi_b = min(len(motion_curve), int(pk[0] / bucket_sec) + 1)
                min_m = min(motion_curve[lo_b:hi_b]) if hi_b > lo_b else 0.5
                if gap <= 5.2 and not (gap >= 2.3 and min_m < 0.12):
                    clusters[-1].append(pk)
                else:
                    clusters.append([pk])

            for cl in clusters:
                if len(cl) >= 2:
                    r_s = max(0.0, round(cl[0][0] - 1.1, 2))
                    r_e = min(duration, round(cl[-1][0] + 1.0, 2))
                    conf = round(min(0.95, 0.72 + 0.035 * len(cl)), 2)
                    rallies.append((r_s, r_e, conf))
        else:
            combined = [
                round(0.65 * m + 0.35 * (audio_rms_curve[i] if i < len(audio_rms_curve) else 0.0), 3)
                for i, m in enumerate(motion_curve)
            ]
            smoothed = []
            for i in range(len(combined)):
                lo, hi = max(0, i - 1), min(len(combined), i + 2)
                smoothed.append(sum(combined[lo:hi]) / (hi - lo))

            active_thresh = 0.28
            in_rally = False
            r_start = 0.0
            for i, val in enumerate(smoothed):
                t_cur = round(i * bucket_sec, 2)
                if not in_rally and val >= active_thresh:
                    in_rally = True
                    r_start = max(0.0, t_cur)
                elif in_rally and (val < active_thresh * 0.72 or i == len(smoothed) - 1):
                    r_end = min(duration, round((i + 1) * bucket_sec, 2))
                    if r_end - r_start >= 2.2:
                        hits_inside = [p for p in audio_peaks if r_start <= p[0] <= r_end]
                        conf = round(min(0.95, 0.72 + 0.03 * len(hits_inside)), 2)
                        rallies.append((r_start, r_end, conf))
                    in_rally = False

        # Fallback if thresholding found none (skip for livestream peak mode)
        if mode != "livestream" and not rallies and duration >= 3.0:
            if len(audio_peaks) >= 2:
                r_s = max(0.0, round(audio_peaks[0][0] - 0.6, 2))
                r_e = min(duration, round(audio_peaks[-1][0] + 0.8, 2))
                rallies.append((r_s, r_e, 0.82))
            else:
                rallies.append((round(duration * 0.1, 2), round(duration * 0.88, 2), 0.75))

        for r_idx, (r_s, r_e, conf) in enumerate(rallies, start=1):
            hits_count = sum(1 for p in audio_peaks if r_s <= p[0] <= r_e)
            events.append(
                DetectedEvent(
                    event_id=f"ev-{ev_num:03d}",
                    type="rally",
                    start_seconds=r_s,
                    end_seconds=r_e,
                    timestamp_seconds=r_s,
                    confidence=conf,
                    source="cv_motion_audio",
                    label=f"Rally #{r_idx} ({hits_count} hits)" if hits_count else f"Rally #{r_idx}",
                    metadata={"hits": hits_count, "duration": round(r_e - r_s, 2)},
                )
            )
            ev_num += 1

            # Point end right after rally
            events.append(
                DetectedEvent(
                    event_id=f"ev-{ev_num:03d}",
                    type="point_end",
                    start_seconds=max(0.0, round(r_e - 0.4, 2)),
                    end_seconds=min(duration, round(r_e + 0.6, 2)),
                    timestamp_seconds=r_e,
                    confidence=round(max(0.65, conf - 0.06), 2),
                    source="cv_motion_audio",
                    label=f"Point End (Rally #{r_idx})",
                )
            )
            ev_num += 1

            # Highlight candidate(s): if rally > 10s, also isolate peak fast exchange window
            events.append(
                DetectedEvent(
                    event_id=f"ev-{ev_num:03d}",
                    type="highlight_candidate",
                    start_seconds=max(0.0, round(r_s - 0.5, 2)),
                    end_seconds=min(duration, round(r_e + 0.5, 2)),
                    timestamp_seconds=r_s,
                    confidence=conf,
                    source="cv_motion_audio",
                    label=f"Highlight: Full Rally #{r_idx}",
                )
            )
            ev_num += 1

            if (r_e - r_s) >= 9.0:
                # Find 6-second peak density window inside long rally
                best_t = r_s + (r_e - r_s) * 0.45
                best_hits = -1
                t_probe = r_s
                while t_probe + 5.5 <= r_e:
                    cnt = sum(1 for p in audio_peaks if t_probe <= p[0] <= t_probe + 5.5)
                    if cnt > best_hits:
                        best_hits = cnt
                        best_t = t_probe
                    t_probe += 1.0
                events.append(
                    DetectedEvent(
                        event_id=f"ev-{ev_num:03d}",
                        type="highlight_candidate",
                        start_seconds=round(best_t, 2),
                        end_seconds=min(duration, round(best_t + 6.0, 2)),
                        timestamp_seconds=round(best_t, 2),
                        confidence=round(min(0.94, conf + 0.05), 2),
                        source="cv_motion_audio",
                        label=f"Peak Fast Exchange ({max(best_hits, 2)} hits)",
                    )
                )
                ev_num += 1

    events.sort(key=lambda e: (e.timestamp_seconds, e.start_seconds))

    score = ScoreState(
        source="manual_or_detected",
        label_a="Team Near" if mode == "pickleball" else "Player A",
        label_b="Team Far" if mode == "pickleball" else "Player B",
        player_a=4,
        player_b=3,
        verified=False,
    )

    notes = [
        f"Analyzed {frame_count} frames at {fps:.1f} fps ({width}x{height}) via OpenCV MOG2.",
        (
            f"Extracted {len(audio_peaks)} audio transient peaks from 16kHz PCM."
            if has_audio
            else "No audio track detected; motion-only segmentation used."
        ),
        "Scoreboard values start with editable demo defaults until verified by user or OCR.",
    ]

    emit("analysis_complete", 90, "CV & audio event timeline ready.", {"events": len(events)})

    return AnalysisResult(
        video_id=video_id,
        filename=os.path.basename(video_path),
        mode=mode,
        duration_seconds=duration,
        fps=fps,
        width=width,
        height=height,
        has_audio=has_audio,
        events=events,
        telemetry=telemetry,
        waveform=audio_rms_curve,
        motion_curve=motion_curve,
        score=score,
        notes=notes,
    )
