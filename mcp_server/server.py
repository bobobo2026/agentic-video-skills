#!/usr/bin/env python3
"""
Zero-Dependency Standard MCP Server (JSON-RPC 2.0 over stdio).

Implements Model Context Protocol (`initialize`, `notifications/initialized`,
`ping`, `tools/list`, `tools/call`) using ONLY the Python 3.10+ standard library.

Supports both official MCP newline-delimited JSON-RPC framing and Content-Length
framing automatically. All diagnostics are written to stderr so stdout remains
strictly valid JSON-RPC.

Usage:
    python3 mcp_server/server.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# Allow running both as `python3 mcp_server/server.py` and `python3 -m mcp_server.server`
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp_server import __version__
from mcp_server.tools import (
    advise_retro_and_kickoff,
    audit_platform_copy,
    clean_build_debris,
    fetch_search_autocomplete,
    record_stage_evaluation,
)

SERVER_NAME = "agentic-video-skills"
SUPPORTED_PROTOCOL_VERSIONS = ("2025-03-26", "2024-11-05")

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "fetch_search_autocomplete",
        "description": (
            "Query real-time search autocomplete suggestions from YouTube, Bilibili, Baidu, and Bing "
            "(including 'why/how' pain-point expansions) so Stage 01 & Stage 05 ground keywords in real human demand."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "seeds": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of short colloquial seed terms (e.g. ['fatty liver fruit', 'ai video workflow']).",
                },
                "lang": {
                    "type": "string",
                    "enum": ["zh", "en", "both", "auto"],
                    "default": "zh",
                    "description": "Language mode: 'zh' (Bilibili/Baidu/Bing/YouTube), 'en' (YouTube/Bing + how/why), 'both', or 'auto'.",
                },
            },
            "required": ["seeds"],
        },
    },
    {
        "name": "audit_platform_copy",
        "description": (
            "Audit multi-platform publish copy markdown for cross-platform brand/tag leaks "
            "(e.g. Douyin mentioning Xiaohongshu), fabricated >9-char dead hashtags, "
            "excessive cross-platform hashtag overlap, outbound traffic violations, title limits, "
            "WeChat Channels punctuation rules, and YouTube forbidden angle brackets."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown_text": {
                    "type": "string",
                    "description": "Full markdown copy containing ### Platform sections (YouTube, Bilibili, Xiaohongshu, Douyin, WeChat Channels).",
                },
            },
            "required": ["markdown_text"],
        },
    },
    {
        "name": "record_stage_evaluation",
        "description": (
            "Record independent 0-100 stage scores into an append-only JSONL ledger (agent_evals.jsonl) "
            "and automatically determine whether all stages pass >=85 approval or which subagents must rework."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "work_id": {
                    "type": "string",
                    "description": "Unique episode or project identifier (e.g. 'EP-07').",
                },
                "scores": {
                    "type": "object",
                    "additionalProperties": {"type": "number"},
                    "description": "Map of stage agent name to 0-100 score (e.g. {'agent-01-seo-research': 92, ...}).",
                },
                "blocked_issues": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of issues caught and blocked during QA review.",
                },
                "ledger_path": {
                    "type": "string",
                    "default": "data/agent_evals.jsonl",
                    "description": "Relative or absolute path to the JSONL evaluation ledger.",
                },
                "skill_upgraded": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of SKILL.md names upgraded as a result of this QA cycle.",
                },
                "threshold": {
                    "type": "integer",
                    "default": 85,
                    "description": "Minimum passing score required per stage (default 85).",
                },
                "reworks": {
                    "type": "integer",
                    "default": 0,
                    "description": "Number of rework bounce-back cycles executed before this record.",
                },
                "task_id": {
                    "type": "string",
                    "description": "Optional orchestrator task ID.",
                },
            },
            "required": ["work_id", "scores"],
        },
    },
    {
        "name": "clean_build_debris",
        "description": (
            "Preserve source code, timelines, assets, covers, and verified master videos while safely "
            "previewing (mode='plan') or removing (mode='run') intermediate render debris such as "
            "frames/, _segs/, *_v.mp4, loose TTS segments/*.wav, and duplicate node_modules/."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_dir": {
                    "type": "string",
                    "description": "Path to the episode folder or studio workspace directory.",
                },
                "mode": {
                    "type": "string",
                    "enum": ["plan", "run"],
                    "default": "plan",
                    "description": "'plan' for dry-run preview (default), 'run' to execute cleanup.",
                },
                "min_age_minutes": {
                    "type": "integer",
                    "default": 30,
                    "description": "Skip directories modified within this many minutes (use 0 for immediate post-QA cleanup).",
                },
            },
            "required": ["project_dir"],
        },
    },
    {
        "name": "advise_retro_and_kickoff",
        "description": (
            "Agent 07 closed-loop data advisor: in 'kickoff' mode, selects highest-win-rate format attributes, "
            "deduplicates visual styles against the last 3 episodes, checks WIP caps, and picks a single A/B variable "
            "before Stage 01 begins; in 'retro' mode, reviews >=3-day matured releases and attributes bottlenecks to Stages 01-05."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ledger_csv_path": {
                    "type": "string",
                    "description": "Path to the CSV release ledger.",
                },
                "channel": {
                    "type": "string",
                    "default": "default",
                    "description": "Channel name filter (or 'all').",
                },
                "mode": {
                    "type": "string",
                    "enum": ["kickoff", "retro"],
                    "default": "kickoff",
                    "description": "'kickoff' for pre-production attribute selection, 'retro' for >=3-day post-publish review.",
                },
                "min_maturity_days": {
                    "type": "number",
                    "default": 3.0,
                    "description": "Minimum days since publish before an episode is included in matured statistics.",
                },
                "wip_cap": {
                    "type": "integer",
                    "default": 5,
                    "description": "Maximum ready-unposted episodes allowed before pausing routine production.",
                },
            },
            "required": ["ledger_csv_path"],
        },
    },
]


def _dispatch_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "fetch_search_autocomplete":
        return fetch_search_autocomplete(
            seeds=arguments.get("seeds", []),
            lang=arguments.get("lang", "zh"),
        )
    if name == "audit_platform_copy":
        return audit_platform_copy(
            markdown_text=arguments.get("markdown_text", ""),
        )
    if name == "record_stage_evaluation":
        return record_stage_evaluation(
            work_id=arguments.get("work_id", ""),
            scores=arguments.get("scores", {}),
            blocked_issues=arguments.get("blocked_issues"),
            ledger_path=arguments.get("ledger_path", "data/agent_evals.jsonl"),
            skill_upgraded=arguments.get("skill_upgraded"),
            threshold=arguments.get("threshold", 85),
            reworks=arguments.get("reworks", 0),
            task_id=arguments.get("task_id"),
        )
    if name == "clean_build_debris":
        return clean_build_debris(
            project_dir=arguments.get("project_dir", ""),
            mode=arguments.get("mode", "plan"),
            min_age_minutes=arguments.get("min_age_minutes", 30),
        )
    if name == "advise_retro_and_kickoff":
        return advise_retro_and_kickoff(
            ledger_csv_path=arguments.get("ledger_csv_path", ""),
            channel=arguments.get("channel", "default"),
            mode=arguments.get("mode", "kickoff"),
            min_maturity_days=arguments.get("min_maturity_days", 3.0),
            wip_cap=arguments.get("wip_cap", 5),
        )
    raise KeyError(f"Unknown tool: {name}")


def handle_jsonrpc_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process one parsed JSON-RPC 2.0 request/notification and return a response dict (or None for notifications)."""
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    # Notifications have no `id` and must not emit a response
    if msg_id is None and method and method.startswith("notifications/"):
        return None

    def _ok(result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def _err(code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}

    if method == "initialize":
        requested_version = params.get("protocolVersion")
        negotiated = (
            requested_version
            if requested_version in SUPPORTED_PROTOCOL_VERSIONS
            else SUPPORTED_PROTOCOL_VERSIONS[0]
        )
        return _ok({
            "protocolVersion": negotiated,
            "capabilities": {
                "tools": {"listChanged": False},
            },
            "serverInfo": {
                "name": SERVER_NAME,
                "version": __version__,
            },
        })

    if method == "ping":
        return _ok({})

    if method == "tools/list":
        return _ok({"tools": TOOL_DEFINITIONS})

    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(arguments, dict):
            return _err(-32602, "Tool `arguments` must be a JSON object.")
        try:
            result = _dispatch_tool(str(tool_name), arguments)
            return _ok({
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(result, ensure_ascii=False, indent=2),
                    }
                ],
                "structuredContent": result,
                "isError": False,
            })
        except KeyError as exc:
            return _err(-32601, str(exc))
        except Exception as exc:
            return _ok({
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps({"error": str(exc)}, ensure_ascii=False),
                    }
                ],
                "isError": True,
            })

    if msg_id is None:
        return None
    return _err(-32601, f"Method not found: {method}")


def _read_message(stdin_buf: Any) -> tuple[dict[str, Any] | None, str]:
    """Read one JSON-RPC message supporting both newline-delimited JSON and Content-Length framing."""
    while True:
        raw_line = stdin_buf.readline()
        if not raw_line:
            return None, "ndjson"
        line = raw_line.strip()
        if not line:
            continue

        # LSP-style Content-Length framing fallback
        if line.lower().startswith(b"content-length:"):
            length = int(line.split(b":", 1)[1].strip())
            while True:
                hdr = stdin_buf.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stdin_buf.read(length)
            return json.loads(body.decode("utf-8")), "lsp"

        # Official MCP stdio newline-delimited JSON
        return json.loads(line.decode("utf-8")), "ndjson"


def _write_message(stdout_buf: Any, payload: dict[str, Any], framing: str) -> None:
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if framing == "lsp":
        header = f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii")
        stdout_buf.write(header + encoded)
    else:
        stdout_buf.write(encoded + b"\n")
    stdout_buf.flush()


def serve_stdio() -> int:
    stdin_buf = sys.stdin.buffer
    stdout_buf = sys.stdout.buffer

    while True:
        try:
            msg, framing = _read_message(stdin_buf)
        except json.JSONDecodeError as exc:
            _write_message(
                stdout_buf,
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}},
                "ndjson",
            )
            continue
        except Exception as exc:
            sys.stderr.write(f"[agentic-video-skills] fatal read error: {exc}\n")
            sys.stderr.flush()
            return 1

        if msg is None:
            return 0

        response = handle_jsonrpc_message(msg)
        if response is not None:
            _write_message(stdout_buf, response, framing)


def main() -> int:
    if "--version" in sys.argv:
        sys.stderr.write(f"{SERVER_NAME} {__version__}\n")
        return 0
    return serve_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
