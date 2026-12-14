"""Real livestream & video URL ingestion via yt-dlp + FFmpeg."""

from __future__ import annotations

import base64
import os
import re
import subprocess
import tempfile
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

import imageio_ffmpeg

try:
    import yt_dlp  # type: ignore
except Exception:
    yt_dlp = None


IngestProgressCb = Optional[Callable[[int, str], None]]


def _parse_start_seconds(url: str) -> float:
    """Extract ?t=120 or &t=1m30s start offset from URL if present."""
    try:
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        raw = (qs.get("t") or qs.get("start") or [""])[0].strip().lower()
        if not raw:
            return 0.0
        if raw.isdigit():
            return float(raw)
        m = re.match(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?", raw)
        if m:
            h = int(m.group(1) or 0)
            mi = int(m.group(2) or 0)
            s = int(m.group(3) or 0)
            return float(h * 3600 + mi * 60 + s)
    except Exception:
        pass
    return 0.0


def _is_direct_media_url(url: str) -> bool:
    path = urlparse(url).path.lower()
    return path.endswith((".mp4", ".mov", ".webm", ".m3u8", ".ts", ".mkv", ".flv"))


def _ffmpeg_capture_segment(
    ffmpeg_exe: str,
    video_url: str,
    audio_url: Optional[str],
    dest_mp4: str,
    start_sec: float = 0.0,
    max_seconds: int = 35,
    http_headers: Optional[Dict[str, str]] = None,
) -> None:
    """Capture a bounded segment directly from a stream URL into a clean H.264 MP4."""
    headers = dict(http_headers or {})
    if not any(k.lower() == "user-agent" for k in headers):
        headers["User-Agent"] = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        )
    header_str = "".join(f"{k}: {v}\r\n" for k, v in headers.items())

    cmd = [ffmpeg_exe, "-y", "-user_agent", headers["User-Agent"]]
    if header_str:
        cmd += ["-headers", header_str]
    if start_sec > 0:
        cmd += ["-ss", f"{start_sec:.2f}"]
    cmd += ["-i", video_url]

    if audio_url and audio_url != video_url:
        if header_str:
            cmd += ["-headers", header_str]
        if start_sec > 0:
            cmd += ["-ss", f"{start_sec:.2f}"]
        cmd += ["-i", audio_url, "-map", "0:v:0", "-map", "1:a:0"]

    cmd += [
        "-t",
        str(max_seconds),
        "-vf",
        "scale='min(854,iw)':-2",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "24",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        dest_mp4,
    ]

    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=95,
    )
    if proc.returncode != 0 or not os.path.exists(dest_mp4) or os.path.getsize(dest_mp4) < 5000:
        err = proc.stderr.decode(errors="ignore")[-400:]
        raise RuntimeError(f"FFmpeg stream capture failed: {err}")


def ingest_livestream_url(
    url: str,
    dest_mp4: str,
    max_seconds: int = 35,
    on_progress: IngestProgressCb = None,
) -> Dict[str, Any]:
    """Resolve and capture a bounded clip from a live stream or VOD URL."""
    clean_url = (url or "").strip()
    if not clean_url.startswith(("http://", "https://")):
        raise ValueError("URL must start with http:// or https://")

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    start_sec = _parse_start_seconds(clean_url)

    if _is_direct_media_url(clean_url):
        if on_progress:
            on_progress(15, f"Capturing up to {max_seconds}s from direct stream...")
        _ffmpeg_capture_segment(
            ffmpeg_exe=ffmpeg_exe,
            video_url=clean_url,
            audio_url=None,
            dest_mp4=dest_mp4,
            start_sec=start_sec,
            max_seconds=max_seconds,
        )
        return {
            "title": os.path.basename(urlparse(clean_url).path) or "Direct Stream Clip",
            "uploader": urlparse(clean_url).netloc,
            "is_live": clean_url.lower().endswith(".m3u8"),
            "source_url": clean_url,
            "captured_seconds": max_seconds,
        }

    if yt_dlp is None:
        raise RuntimeError("yt-dlp is not installed on the server.")

    if on_progress:
        on_progress(10, "Resolving livestream / video manifest via yt-dlp...")

    proxy_url = os.getenv("YT_DLP_PROXY", "").strip() or None
    cookies_b64 = os.getenv("YT_COOKIES_B64", "").strip()
    cookie_file_path: Optional[str] = None
    if cookies_b64:
        try:
            raw_cookies = base64.b64decode(cookies_b64)
            tmp_c = tempfile.NamedTemporaryFile(suffix=".txt", delete=False)
            tmp_c.write(raw_cookies)
            tmp_c.close()
            cookie_file_path = tmp_c.name
        except Exception:
            cookie_file_path = None

    client_profiles: List[List[str]] = [
        ["android_vr", "ios"],
        ["tv", "mweb"],
        ["default"],
    ]

    info: Optional[Dict[str, Any]] = None
    last_err: Optional[Exception] = None

    try:
        for clients in client_profiles:
            ydl_opts: Dict[str, Any] = {
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "skip_download": True,
                "format": "best[height<=720][vcodec!=none][acodec!=none]/bestvideo[height<=720]+bestaudio/best",
                "extractor_args": {"youtube": {"player_client": clients}},
            }
            if proxy_url:
                ydl_opts["proxy"] = proxy_url
            if cookie_file_path:
                ydl_opts["cookiefile"] = cookie_file_path

            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(clean_url, download=False)
                if info:
                    break
            except Exception as exc:
                last_err = exc
    finally:
        if cookie_file_path and os.path.exists(cookie_file_path):
            try:
                os.remove(cookie_file_path)
            except OSError:
                pass

    if not info:
        err_str = str(last_err or "Could not extract stream metadata from URL.")
        if "Failed to extract any player response" in err_str or "Sign in to confirm" in err_str:
            raise RuntimeError(
                "YouTube blocked cloud datacenter extraction for this link. "
                "Run Shotz.ai locally (python run.py), use a direct .m3u8/.mp4/Twitch link, "
                "or set YT_DLP_PROXY / YT_COOKIES_B64 in Render/Railway environment variables."
            )
        raise RuntimeError(err_str)

    title = str(info.get("title") or "Livestream Capture")
    uploader = str(info.get("uploader") or info.get("channel") or urlparse(clean_url).netloc)
    is_live = bool(info.get("is_live"))
    duration = float(info.get("duration") or 0.0)

    # Determine video + audio stream URLs
    video_url: Optional[str] = None
    audio_url: Optional[str] = None
    http_headers: Optional[Dict[str, str]] = info.get("http_headers")

    req_formats = info.get("requested_formats")
    if isinstance(req_formats, list) and len(req_formats) >= 2:
        video_url = req_formats[0].get("url")
        audio_url = req_formats[1].get("url")
        http_headers = req_formats[0].get("http_headers") or http_headers
    elif info.get("url"):
        video_url = info.get("url")
    else:
        # Fallback: pick best combined format from formats list
        formats = info.get("formats") or []
        combined = [
            f for f in formats
            if f.get("url") and f.get("vcodec") != "none" and f.get("acodec") != "none"
        ]
        if combined:
            combined.sort(key=lambda f: f.get("height") or 0)
            chosen = [f for f in combined if (f.get("height") or 0) <= 720]
            pick = chosen[-1] if chosen else combined[-1]
            video_url = pick["url"]
            http_headers = pick.get("http_headers") or http_headers

    if not video_url:
        raise RuntimeError("No playable video stream URL found for this link.")

    # For live streams, do not seek with -ss
    effective_start = 0.0 if is_live else min(start_sec, max(0.0, duration - 5.0)) if duration > 0 else start_sec

    if on_progress:
        mode_lbl = "LIVE STREAM" if is_live else "VOD"
        on_progress(
            24,
            f"Ingesting {max_seconds}s from {mode_lbl}: {title[:42]}...",
        )

    _ffmpeg_capture_segment(
        ffmpeg_exe=ffmpeg_exe,
        video_url=video_url,
        audio_url=audio_url,
        dest_mp4=dest_mp4,
        start_sec=effective_start,
        max_seconds=max_seconds,
        http_headers=http_headers,
    )

    return {
        "title": title,
        "uploader": uploader,
        "is_live": is_live,
        "source_url": clean_url,
        "captured_seconds": max_seconds,
    }
