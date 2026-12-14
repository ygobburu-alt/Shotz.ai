"""FastAPI backend for Shotz.ai — AI Broadcast & Viral Director Engine."""

from __future__ import annotations

import json
import os
import shutil
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from server.analysis.cv_pipeline import analyze_video
from server.director.claude_director import build_initial_plan, run_director_prompt
from server.ingestion.stream_ingestor import ingest_livestream_url
from server.mcp_server import MCP_TOOLS, handle_mcp_jsonrpc
from server.models import (
    AnalysisResult,
    CreateProjectRequest,
    DirectorPlan,
    DirectorPromptRequest,
    EventUpdateRequest,
    ModeType,
    RenderRequest,
)
from server.rendering.video_renderer import render_project_outputs


ROOT_DIR = Path(__file__).resolve().parent.parent
SAMPLES_DIR = ROOT_DIR / "samples"
STORAGE_DIR = ROOT_DIR / "server" / "storage" / "projects"
WEB_DIR = ROOT_DIR / "web"

STORAGE_DIR.mkdir(parents=True, exist_ok=True)


def _load_dotenv() -> None:
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


_load_dotenv()

app = FastAPI(title="Shotz.ai API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory project registry backed by JSON snapshots on disk
PROJECTS: Dict[str, Dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()


def _project_dir(project_id: str) -> Path:
    d = STORAGE_DIR / project_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _save_project_snapshot(project_id: str) -> None:
    p = PROJECTS.get(project_id)
    if not p:
        return
    pdir = _project_dir(project_id)
    meta = {
        "project_id": project_id,
        "name": p["name"],
        "mode": p["mode"],
        "source_type": p["source_type"],
        "livestream_url": p.get("livestream_url"),
        "source_video_path": p.get("source_video_path"),
        "source_video_url": p.get("source_video_url"),
        "status": p.get("status"),
        "outputs": p.get("outputs"),
    }
    (pdir / "project.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    if p.get("analysis"):
        (pdir / "analysis.json").write_text(
            p["analysis"].model_dump_json(indent=2), encoding="utf-8"
        )
    if p.get("plan"):
        (pdir / "plan.json").write_text(
            p["plan"].model_dump_json(indent=2), encoding="utf-8"
        )


def _create_project_record(
    name: str,
    mode: ModeType,
    source_type: str,
    livestream_url: Optional[str] = None,
    max_seconds: int = 35,
) -> Dict[str, Any]:
    pid = f"proj-{uuid.uuid4().hex[:8]}"
    pdir = _project_dir(pid)
    (pdir / "output").mkdir(parents=True, exist_ok=True)

    sample_file = SAMPLES_DIR / "pickleball-demo.mp4"
    source_video_path: Optional[str] = None
    source_video_url: Optional[str] = None

    has_real_stream_url = bool((livestream_url or "").strip())
    if source_type == "sample" and sample_file.exists():
        dest = pdir / "input.mp4"
        shutil.copyfile(sample_file, dest)
        source_video_path = str(dest)
        source_video_url = f"/api/projects/{pid}/media/input.mp4"
    elif source_type == "livestream" and not has_real_stream_url and sample_file.exists():
        dest = pdir / "input.mp4"
        shutil.copyfile(sample_file, dest)
        source_video_path = str(dest)
        source_video_url = f"/api/projects/{pid}/media/input.mp4"

    record: Dict[str, Any] = {
        "project_id": pid,
        "name": name,
        "mode": mode,
        "source_type": source_type,
        "livestream_url": (livestream_url or "").strip() or None,
        "max_seconds": max_seconds,
        "stream_meta": None,
        "source_video_path": source_video_path,
        "source_video_url": source_video_url,
        "status": {
            "phase": "idle",
            "stage": "ready",
            "percent": 0,
            "message": "Project created. Ready to analyze.",
            "partial": {},
        },
        "analysis": None,
        "plan": None,
        "outputs": None,
    }
    PROJECTS[pid] = record
    _save_project_snapshot(pid)
    return record


@app.get("/api/health")
def health() -> Dict[str, Any]:
    claude_key = bool(os.getenv("ANTHROPIC_API_KEY", "").strip())
    return {
        "status": "ok",
        "app": "Shotz.ai",
        "claude_configured": claude_key,
        "claude_model": os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514"),
        "sample_available": (SAMPLES_DIR / "pickleball-demo.mp4").exists(),
        "architecture_note": (
            "Prototype runs WebGL/Canvas overlays & Web Speech voice capture in-browser, "
            "and OpenCV CV + FFmpeg rendering + optional Claude API on server. "
            "On-device quantized deployment is a planned validation step."
        ),
    }


@app.get("/api/projects")
def list_projects() -> List[Dict[str, Any]]:
    return [
        {
            "project_id": p["project_id"],
            "name": p["name"],
            "mode": p["mode"],
            "source_type": p["source_type"],
            "source_video_url": p["source_video_url"],
            "status": p["status"],
        }
        for p in PROJECTS.values()
    ]


@app.post("/api/projects")
def create_project(req: CreateProjectRequest) -> Dict[str, Any]:
    rec = _create_project_record(
        name=req.name,
        mode=req.mode,
        source_type=req.source_type,
        livestream_url=req.livestream_url,
        max_seconds=req.max_seconds,
    )
    return {
        "project_id": rec["project_id"],
        "name": rec["name"],
        "mode": rec["mode"],
        "source_type": rec["source_type"],
        "livestream_url": rec["livestream_url"],
        "source_video_url": rec["source_video_url"],
        "status": rec["status"],
    }


@app.post("/api/projects/{project_id}/upload")
async def upload_video(
    project_id: str,
    file: UploadFile = File(...),
    mode: Optional[str] = Form(None),
) -> Dict[str, Any]:
    proj = PROJECTS.get(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    pdir = _project_dir(project_id)
    ext = Path(file.filename or "video.mp4").suffix.lower() or ".mp4"
    if ext not in (".mp4", ".mov", ".webm", ".mkv", ".avi"):
        ext = ".mp4"
    dest_name = f"input{ext}"
    dest = pdir / dest_name

    with dest.open("wb") as f:
        while chunk := await file.read(1024 * 1024):
            f.write(chunk)

    if mode in ("pickleball", "guitar", "livestream", "general"):
        proj["mode"] = mode

    proj["source_video_path"] = str(dest)
    proj["source_video_url"] = f"/api/projects/{project_id}/media/{dest_name}"
    proj["analysis"] = None
    proj["plan"] = None
    proj["outputs"] = None
    proj["status"] = {
        "phase": "idle",
        "stage": "uploaded",
        "percent": 0,
        "message": f"Uploaded {file.filename}. Ready to analyze.",
        "partial": {},
    }
    _save_project_snapshot(project_id)
    return {
        "project_id": project_id,
        "filename": file.filename,
        "source_video_url": proj["source_video_url"],
    }


@app.post("/api/projects/{project_id}/analyze")
def start_analysis(project_id: str, mode: Optional[ModeType] = None) -> Dict[str, Any]:
    proj = PROJECTS.get(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    src = proj.get("source_video_path")
    stream_url = proj.get("livestream_url")
    if (not src or not os.path.exists(src)) and not stream_url:
        raise HTTPException(status_code=400, detail="No video or stream URL attached to project")

    if mode:
        proj["mode"] = mode

    with JOBS_LOCK:
        proj["status"] = {
            "phase": "analyzing",
            "stage": "stream_ingest" if (stream_url and not src) else "queued",
            "percent": 4,
            "message": (
                "Connecting to livestream / video URL..."
                if (stream_url and not src)
                else "Initializing CV & audio pipeline..."
            ),
            "partial": {},
        }

    def _run() -> None:
        try:
            video_path = proj.get("source_video_path")

            if stream_url and (not video_path or not os.path.exists(video_path)):
                dest = _project_dir(project_id) / "input.mp4"

                def on_ingest(pct: int, msg: str) -> None:
                    with JOBS_LOCK:
                        proj["status"] = {
                            "phase": "analyzing",
                            "stage": "stream_ingest",
                            "percent": pct,
                            "message": msg,
                            "partial": {},
                        }

                meta = ingest_livestream_url(
                    stream_url,
                    str(dest),
                    max_seconds=int(proj.get("max_seconds") or 35),
                    on_progress=on_ingest,
                )
                video_path = str(dest)
                media_url = f"/api/projects/{project_id}/media/input.mp4"
                with JOBS_LOCK:
                    proj["source_video_path"] = video_path
                    proj["source_video_url"] = media_url
                    proj["stream_meta"] = meta
                    proj["name"] = str(meta.get("title") or proj["name"])[:54]
                    proj["status"] = {
                        "phase": "analyzing",
                        "stage": "stream_captured",
                        "percent": 36,
                        "message": f"Captured stream ({meta.get('captured_seconds')}s). Analyzing peaks...",
                        "partial": {"source_video_url": media_url, "stream_meta": meta},
                    }

            def on_prog(stage: str, pct: int, msg: str, extra: Dict[str, Any]) -> None:
                # Scale CV progress into 38..95 if stream ingestion ran first
                scaled_pct = 38 + int(pct * 0.57) if stream_url else pct
                merged_extra = dict(extra or {})
                if proj.get("source_video_url"):
                    merged_extra.setdefault("source_video_url", proj["source_video_url"])
                with JOBS_LOCK:
                    proj["status"] = {
                        "phase": "analyzing",
                        "stage": stage,
                        "percent": scaled_pct,
                        "message": msg,
                        "partial": merged_extra,
                    }

            analysis = analyze_video(
                str(video_path),
                video_id=project_id,
                mode=proj["mode"],
                on_progress=on_prog,
            )
            if proj.get("stream_meta"):
                sm = proj["stream_meta"]
                analysis.notes.insert(
                    0,
                    f"Ingested {'LIVE stream' if sm.get('is_live') else 'stream/VOD'}: {sm.get('title')} ({sm.get('uploader')}).",
                )
            plan = build_initial_plan(analysis)
            if proj.get("stream_meta") and proj["stream_meta"].get("title"):
                plan.title = str(proj["stream_meta"]["title"])[:48]

            with JOBS_LOCK:
                proj["analysis"] = analysis
                proj["plan"] = plan
                proj["status"] = {
                    "phase": "analyzed",
                    "stage": "complete",
                    "percent": 100,
                    "message": "CV detections & viral clips ready.",
                    "partial": {"source_video_url": proj.get("source_video_url")},
                }
            _save_project_snapshot(project_id)
        except Exception as exc:
            with JOBS_LOCK:
                proj["status"] = {
                    "phase": "error",
                    "stage": "failed",
                    "percent": 0,
                    "message": f"Pipeline failed: {exc}",
                    "partial": {},
                }

    threading.Thread(target=_run, daemon=True).start()
    return {"project_id": project_id, "status": "started"}


@app.get("/api/projects/{project_id}/status")
def get_status(project_id: str) -> Dict[str, Any]:
    proj = PROJECTS.get(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    return proj["status"]


@app.get("/api/projects/{project_id}/events")
def get_events(project_id: str) -> Dict[str, Any]:
    proj = PROJECTS.get(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    analysis: Optional[AnalysisResult] = proj.get("analysis")
    plan: Optional[DirectorPlan] = proj.get("plan")
    return {
        "project_id": project_id,
        "source_video_url": proj.get("source_video_url"),
        "analysis": analysis.model_dump() if analysis else None,
        "plan": plan.model_dump() if plan else None,
        "outputs": proj.get("outputs"),
    }


@app.patch("/api/projects/{project_id}/events")
def update_events_or_score(project_id: str, req: EventUpdateRequest) -> Dict[str, Any]:
    proj = PROJECTS.get(project_id)
    if not proj or not proj.get("analysis"):
        raise HTTPException(status_code=404, detail="Analyzed project not found")

    analysis: AnalysisResult = proj["analysis"]
    plan: DirectorPlan = proj["plan"]

    if req.events is not None:
        analysis.events = req.events
    if req.score is not None:
        req.score.source = "user_correction"
        req.score.verified = True
        analysis.score = req.score
        plan.score = req.score

    _save_project_snapshot(project_id)
    return {"analysis": analysis.model_dump(), "plan": plan.model_dump()}


@app.post("/api/projects/{project_id}/director")
def prompt_director(project_id: str, req: DirectorPromptRequest) -> Dict[str, Any]:
    proj = PROJECTS.get(project_id)
    if not proj or not proj.get("analysis") or not proj.get("plan"):
        raise HTTPException(status_code=404, detail="Analyzed project not found")

    analysis: AnalysisResult = proj["analysis"]
    if req.mode and req.mode != analysis.mode:
        analysis.mode = req.mode
        proj["mode"] = req.mode

    updated_plan = run_director_prompt(req.prompt, analysis, proj["plan"])
    proj["plan"] = updated_plan
    analysis.score = updated_plan.score
    _save_project_snapshot(project_id)
    return {"plan": updated_plan.model_dump()}


@app.post("/api/projects/{project_id}/produce")
def start_render(project_id: str, req: RenderRequest) -> Dict[str, Any]:
    proj = PROJECTS.get(project_id)
    if not proj or not proj.get("analysis") or not proj.get("plan"):
        raise HTTPException(status_code=404, detail="Analyzed project not found")

    src = proj.get("source_video_path")
    if not src or not os.path.exists(src):
        raise HTTPException(status_code=400, detail="Missing source video")

    out_dir = str(_project_dir(project_id) / "output")

    with JOBS_LOCK:
        proj["status"] = {
            "phase": "rendering",
            "stage": "render_init",
            "percent": 5,
            "message": "Starting FFmpeg + OpenCV render job...",
            "partial": {},
        }

    def _run_render() -> None:
        try:
            def on_r_prog(pct: int, msg: str) -> None:
                with JOBS_LOCK:
                    proj["status"] = {
                        "phase": "rendering",
                        "stage": "compositing",
                        "percent": pct,
                        "message": msg,
                        "partial": {},
                    }

            outputs = render_project_outputs(
                source_video=src,
                output_dir=out_dir,
                analysis=proj["analysis"],
                plan=proj["plan"],
                include_overlays=req.include_overlays,
                export_vertical_clips=req.export_vertical_clips,
                on_progress=on_r_prog,
            )
            with JOBS_LOCK:
                proj["outputs"] = outputs
                proj["status"] = {
                    "phase": "rendered",
                    "stage": "complete",
                    "percent": 100,
                    "message": "Broadcast MP4 & highlight clips ready!",
                    "partial": {},
                }
            _save_project_snapshot(project_id)
        except Exception as exc:
            with JOBS_LOCK:
                proj["status"] = {
                    "phase": "error",
                    "stage": "render_failed",
                    "percent": 0,
                    "message": f"Render failed: {exc}",
                    "partial": {},
                }

    threading.Thread(target=_run_render, daemon=True).start()
    return {"project_id": project_id, "status": "rendering_started"}


@app.get("/api/projects/{project_id}/outputs")
def get_outputs(project_id: str) -> Dict[str, Any]:
    proj = PROJECTS.get(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    return {"outputs": proj.get("outputs"), "status": proj["status"]}


@app.get("/api/projects/{project_id}/media/{filename}")
def serve_media(project_id: str, filename: str) -> FileResponse:
    safe_name = os.path.basename(filename)
    pdir = _project_dir(project_id)
    candidates = [pdir / safe_name, pdir / "output" / safe_name]
    for c in candidates:
        if c.exists() and c.is_file():
            media_type = "video/mp4" if c.suffix.lower() == ".mp4" else "application/octet-stream"
            return FileResponse(str(c), media_type=media_type, filename=safe_name)
    raise HTTPException(status_code=404, detail="Media file not found")


@app.get("/api/mcp/info")
def mcp_info() -> Dict[str, Any]:
    return {
        "name": "shotz-ai-mcp",
        "protocolVersion": "2024-11-05",
        "http_endpoint": "/mcp",
        "stdio_command": "python -m server.mcp_server",
        "tools": [t["name"] for t in MCP_TOOLS],
    }


@app.post("/mcp")
def mcp_rpc(payload: Dict[str, Any] = Body(...)) -> Dict[str, Any]:
    return handle_mcp_jsonrpc(payload)


if SAMPLES_DIR.exists():
    app.mount("/samples", StaticFiles(directory=str(SAMPLES_DIR)), name="samples")

if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    index_file = WEB_DIR / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>Shotz.ai</h1><p>Frontend not found in web/index.html</p>")
    return HTMLResponse(index_file.read_text(encoding="utf-8"))
