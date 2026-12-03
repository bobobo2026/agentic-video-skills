#!/usr/bin/env python3
"""
Reference 6-Stage + Independent <85 QA Bounce-Back Orchestration Example.

Shows how an orchestrator coordinates Stages 01..05 and Stage 06 (QA Gatekeeper)
using the deterministic MCP tools in `mcp_server.tools`.

Run a self-contained simulation locally:
    python3 examples/run_6stage_workflow.py --demo
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from mcp_server.tools import (
    audit_platform_copy,
    clean_build_debris,
    fetch_search_autocomplete,
    record_stage_evaluation,
)

SKILL_PATHS = {
    "agent-00-orchestrator": ".agents/skills/agent-00-orchestrator/SKILL.md",
    "agent-01-seo-research": ".agents/skills/agent-01-seo-research/SKILL.md",
    "agent-02-script-hook": ".agents/skills/agent-02-script-hook/SKILL.md",
    "agent-03-voice-sound": ".agents/skills/agent-03-voice-sound/SKILL.md",
    "agent-04-visual-cover": ".agents/skills/agent-04-visual-cover/SKILL.md",
    "agent-05-platform-copy": ".agents/skills/agent-05-platform-copy/SKILL.md",
    "agent-06-qa-eval": ".agents/skills/agent-06-qa-eval/SKILL.md",
}


def build_stage_prompt(agent_key: str, context: dict[str, Any]) -> str:
    """Build an isolated subagent prompt that loads only that stage's SKILL.md."""
    skill_path = SKILL_PATHS[agent_key]
    return (
        f"You are `{agent_key}`. Read `{skill_path}` before acting.\n"
        f"Context:\n{json.dumps(context, ensure_ascii=False, indent=2)}\n"
        "Stay strictly inside your stage responsibility boundary and emit your structured artifact."
    )


def run_demo() -> None:
    print("=== Agentic Video Skills · 6-Stage + <85 QA Bounce-Back Demo ===\n")

    with tempfile.TemporaryDirectory() as tmp:
        ep_dir = Path(tmp) / "EP-01_multi_agent_video"
        ep_dir.mkdir(parents=True)
        ledger = Path(tmp) / "data" / "agent_evals.jsonl"

        # Stage 01: Live search autocomplete grounding (gracefully falls back offline)
        print("[Stage 01 · agent-01-seo-research] Querying live search autocomplete...")
        seo = fetch_search_autocomplete(["ai video workflow"], lang="en", timeout=3.0)
        print(f"  -> Live suggestions fetched: {seo['total_suggestions']}")

        # Stage 04 mock artifacts (valid master video + render debris)
        (ep_dir / "EP-01_final_1080p.mp4").write_bytes(b"\x00" * (420 * 1024))
        (ep_dir / "render_scene.py").write_text("# reproducible source preserved\n", encoding="utf-8")
        (ep_dir / "timeline.json").write_text('{"duration_s": 51.4}\n', encoding="utf-8")
        frames_dir = ep_dir / "frames"
        frames_dir.mkdir()
        for idx in range(12):
            (frames_dir / f"frame_{idx:04d}.png").write_bytes(b"PNG" * 200)
        (ep_dir / "EP-01_v.mp4").write_bytes(b"TEMP" * 200)

        # Stage 05 Attempt 1: Deliberately flawed copy (brand leak + dead tag + YouTube '<')
        bad_copy = """
### Xiaohongshu
标题：多Agent视频自动化流水线搭建全攻略超长标题测试
正文：
去 github.com 搜一下源码。
标签：#这个自造的超长无人搜死标签真的太长了 #抖音同款 #AI视频

### Douyin
标题：多Agent怎么做爆款视频
正文：
小红书上大家都在问怎么搭流水线。
标签：#小红书同款 #AI视频

### YouTube
Title: Build a <Fast> Multi-Agent Video Pipeline
Description:
Score <85 triggers rework!
Tags: ai video, mcp
"""
        print("\n[Stage 06 · agent-06-qa-eval] Round 1 Audit (Athlete/Referee Separation)...")
        audit_r1 = audit_platform_copy(bad_copy)
        print(f"  -> Copy audit: {audit_r1['summary']}")

        eval_r1 = record_stage_evaluation(
            work_id="EP-01",
            scores={
                "agent-01-seo-research": 93,
                "agent-02-script-hook": 90,
                "agent-03-voice-sound": 94,
                "agent-04-visual-cover": 92,
                "agent-05-platform-copy": 68,
            },
            blocked_issues=[e["message"] for e in audit_r1["errors"][:3]],
            ledger_path=str(ledger),
            reworks=0,
        )
        print(f"  -> Verdict: {eval_r1['verdict']} | Bounce-back targets: {eval_r1['rework_targets']}")

        # Stage 05 Rework: Targeted fix only on Stage 05
        print("\n[Stage 05 · Rework] Fixing only agent-05-platform-copy per QA feedback...")
        fixed_copy = """
### Xiaohongshu
标题：单提示词做视频总翻车
正文：
为什么很多AI视频看着廉价又容易跑偏？把流程拆成六个专职角色和独立裁判，一次过稿率高得多。
你平时卡在哪一步？
标签：#AI视频 #工作流 #多智能体 #内容创作 #效率工具

### Douyin
标题：为什么单提示词视频总翻车？这套六环节分工方案一次讲透
正文：
把调研、脚本、配音、视觉、运营和独立审校彻底拆开，低于85分自动打回重做，出片质量立刻稳定下来。
标签：#人工智能 #短视频制作 #自动化 #剪辑技巧 #效率提升

### WeChat Channels
短标题：六环节AI视频拆解
正文：
最近把视频制作改成了六环节专职分工，最后加上独立裁判打分，明显少踩很多低级坑。
标签：#AI工具 #数字创作 #视频制作 #效率方法

### YouTube
Title: Why Single-Prompt Video Agents Fail (6-Stage Multi-Agent Architecture)
Description:
How to build a reliable agentic video pipeline using live search autocomplete, 3D focus motion, and an independent sub-85 QA bounce-back loop.
Chapters:
00:00 Why single-prompt video agents drift
01:10 Six specialized stage subagents
02:15 Self-evolving SKILL.md and MCP tools
Tags: ai video workflow, multi agent architecture, mcp server, agent skills
"""
        audit_r2 = audit_platform_copy(fixed_copy)
        print(f"  -> Re-audit: {audit_r2['summary']}")

        eval_r2 = record_stage_evaluation(
            work_id="EP-01",
            scores={
                "agent-01-seo-research": 93,
                "agent-02-script-hook": 90,
                "agent-03-voice-sound": 94,
                "agent-04-visual-cover": 92,
                "agent-05-platform-copy": 95,
            },
            blocked_issues=[],
            skill_upgraded=["agent-05-platform-copy"],
            ledger_path=str(ledger),
            reworks=1,
        )
        print(f"  -> Round 2 Verdict: {eval_r2['verdict']} (min={eval_r2['min_score']}, avg={eval_r2['avg_score']})")

        # Post-approval debris cleanup
        print("\n[Stage 06 · Post-Approval Cleanup] Purging temp frames/ and *_v.mp4 while preserving foundation...")
        cleaned = clean_build_debris(str(ep_dir), mode="run", min_age_minutes=0)
        print(f"  -> Removed {cleaned['matched_count']} debris items: {cleaned['removed_paths']}")
        print(f"  -> Master video intact: {(ep_dir / 'EP-01_final_1080p.mp4').exists()}")
        print(f"  -> Source code intact:  {(ep_dir / 'render_scene.py').exists()}")
        print("\nDemo complete!")


def main() -> int:
    parser = argparse.ArgumentParser(description="6-Stage Agentic Video Workflow Reference")
    parser.add_argument("--demo", action="store_true", help="Run a local end-to-end simulation")
    args = parser.parse_args()
    if args.demo:
        run_demo()
        return 0
    print("Tip: run with `--demo` to execute a local 6-stage + <85 bounce-back simulation.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
