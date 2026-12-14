"""Lightweight Model Context Protocol (MCP) server for Shotz.ai.

Supports both:
1. HTTP JSON-RPC 2.0 via FastAPI (`POST /mcp`)
2. Stdio transport (`python -m server.mcp_server`) for Claude Desktop / Antigravity
"""

from __future__ import annotations

import json
import sys
import time
from typing import Any, Dict, List

from server.analysis.cv_pipeline import analyze_video
from server.director.claude_director import build_initial_plan, run_director_prompt
from server.ingestion.stream_ingestor import ingest_livestream_url
from server.rendering.video_renderer import render_project_outputs


MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "list_projects",
        "description": "List active Shotz.ai projects, modes, and rendered video URLs.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "analyze_video_or_stream",
        "description": (
            "Create a Shotz.ai project from the built-in pickleball sample or a live stream/video URL "
            "(.m3u8, .mp4, Twitch, or YouTube when unblocked/configured), run OpenCV + audio transient "
            "detection, and return detected rallies, chords, or viral highlight peaks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Project title"},
                "mode": {
                    "type": "string",
                    "enum": ["pickleball", "guitar", "livestream", "general"],
                    "default": "pickleball",
                },
                "stream_url": {
                    "type": "string",
                    "description": "Optional .m3u8, .mp4, Twitch, or YouTube URL. Omit to use built-in pickleball match sample.",
                },
                "max_seconds": {
                    "type": "integer",
                    "default": 25,
                    "description": "Max seconds to capture when ingesting a stream URL.",
                },
            },
        },
    },
    {
        "name": "direct_video_edit",
        "description": (
            "Send a natural-language direction instruction (e.g. 'illustrated comic style, score 7-5, "
            "0.5x slow-mo, 9:16 reels' or 'guitar mode Am F C G') to update the project's DirectorPlan."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "prompt": {"type": "string"},
            },
            "required": ["project_id", "prompt"],
        },
    },
    {
        "name": "export_broadcast_and_clips",
        "description": "Render the processed H.264 broadcast MP4 and extract 16:9 and 9:16 highlight clips.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_id": {"type": "string"},
                "export_vertical_clips": {"type": "boolean", "default": True},
                "include_overlays": {"type": "boolean", "default": True},
            },
            "required": ["project_id"],
        },
    },
]


def _call_tool_sync(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Execute an MCP tool synchronously against Shotz.ai core state & pipelines."""
    from server.app import PROJECTS, _create_project_record, _project_dir, _save_project_snapshot

    if name == "list_projects":
        items = [
            {
                "project_id": p["project_id"],
                "name": p["name"],
                "mode": p["mode"],
                "source_type": p["source_type"],
                "source_video_url": p.get("source_video_url"),
                "outputs": p.get("outputs"),
            }
            for p in PROJECTS.values()
        ]
        return {"projects": items}

    if name == "analyze_video_or_stream":
        stream_url = (args.get("stream_url") or "").strip() or None
        mode = args.get("mode") or ("livestream" if stream_url else "pickleball")
        proj_name = args.get("name") or ("Stream Clip" if stream_url else "Pickleball Match")
        max_sec = int(args.get("max_seconds") or 25)

        rec = _create_project_record(
            name=proj_name,
            mode=mode,
            source_type="livestream" if stream_url else "sample",
            livestream_url=stream_url,
            max_seconds=max_sec,
        )
        pid = rec["project_id"]

        if stream_url:
            dest = _project_dir(pid) / "input.mp4"
            meta = ingest_livestream_url(stream_url, str(dest), max_seconds=max_sec)
            rec["source_video_path"] = str(dest)
            rec["source_video_url"] = f"/api/projects/{pid}/media/input.mp4"
            rec["stream_meta"] = meta
            rec["name"] = str(meta.get("title") or proj_name)[:54]

        analysis = analyze_video(str(rec["source_video_path"]), video_id=pid, mode=mode)
        plan = build_initial_plan(analysis)
        if rec.get("stream_meta") and rec["stream_meta"].get("title"):
            plan.title = str(rec["stream_meta"]["title"])[:48]

        rec["analysis"] = analysis
        rec["plan"] = plan
        rec["status"] = {
            "phase": "analyzed",
            "stage": "complete",
            "percent": 100,
            "message": "Analyzed via MCP.",
            "partial": {"source_video_url": rec.get("source_video_url")},
        }
        _save_project_snapshot(pid)

        return {
            "project_id": pid,
            "title": plan.title,
            "duration_seconds": analysis.duration_seconds,
            "events_count": len(analysis.events),
            "highlights": [h.model_dump() for h in plan.highlights],
            "source_video_url": rec.get("source_video_url"),
        }

    if name == "direct_video_edit":
        pid = str(args.get("project_id") or "")
        prompt = str(args.get("prompt") or "")
        proj = PROJECTS.get(pid)
        if not proj or not proj.get("analysis") or not proj.get("plan"):
            raise ValueError(f"Analyzed project '{pid}' not found")

        updated = run_director_prompt(prompt, proj["analysis"], proj["plan"])
        proj["plan"] = updated
        proj["analysis"].score = updated.score
        _save_project_snapshot(pid)
        return {
            "project_id": pid,
            "applied_by": updated.applied_by,
            "assistant_reply": updated.assistant_reply,
            "filter": updated.filter.model_dump(),
            "aspect_ratio": updated.aspect_ratio,
            "score": updated.score.model_dump(),
            "highlights": [h.model_dump() for h in updated.highlights],
        }

    if name == "export_broadcast_and_clips":
        pid = str(args.get("project_id") or "")
        proj = PROJECTS.get(pid)
        if not proj or not proj.get("analysis") or not proj.get("plan"):
            raise ValueError(f"Analyzed project '{pid}' not found")
        src = proj.get("source_video_path")
        if not src:
            raise ValueError("Project has no source video")

        out_dir = str(_project_dir(pid) / "output")
        outputs = render_project_outputs(
            source_video=src,
            output_dir=out_dir,
            analysis=proj["analysis"],
            plan=proj["plan"],
            include_overlays=bool(args.get("include_overlays", True)),
            export_vertical_clips=bool(args.get("export_vertical_clips", True)),
        )
        proj["outputs"] = outputs
        proj["status"] = {
            "phase": "rendered",
            "stage": "complete",
            "percent": 100,
            "message": "Exported via MCP.",
            "partial": {},
        }
        _save_project_snapshot(pid)
        return outputs

    raise ValueError(f"Unknown MCP tool: {name}")


def handle_mcp_jsonrpc(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Process a single JSON-RPC 2.0 MCP message."""
    req_id = payload.get("id")
    method = payload.get("method", "")
    params = payload.get("params") or {}

    try:
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "shotz-ai-mcp", "version": "0.1.0"},
                },
            }

        if method == "notifications/initialized":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": MCP_TOOLS},
            }

        if method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            result_data = _call_tool_sync(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(result_data, indent=2),
                        }
                    ],
                    "isError": False,
                },
            }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }
    except Exception as exc:
        if method == "tools/call":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32000, "message": str(exc)},
        }


def run_stdio() -> None:
    """Run MCP server over line-delimited JSON-RPC stdin/stdout."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
            continue

        if "id" not in msg:
            # Notification — no response required unless caller expects one
            handle_mcp_jsonrpc(msg)
            continue

        resp = handle_mcp_jsonrpc(msg)
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    run_stdio()
