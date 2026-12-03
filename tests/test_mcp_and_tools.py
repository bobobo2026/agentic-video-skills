#!/usr/bin/env python3
"""
Automated test suite for agentic-video-skills MCP server and all 4 guardrail tools.
Run with: python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from mcp_server.tools import (
    advise_retro_and_kickoff,
    audit_platform_copy,
    clean_build_debris,
    fetch_search_autocomplete,
    record_stage_evaluation,
)


class TestPlatformCopyAudit(unittest.TestCase):
    def test_clean_multiplatform_copy_passes(self) -> None:
        sample = """
## Publish Copy

### Xiaohongshu
标题：为什么单提示词视频总翻车
正文：
很多创作者问为什么AI做视频总是前功尽弃，其实核心在于缺了独立裁判和分环节记忆。
你平时做短视频最头疼哪一步？
标签：#AI视频 #多智能体 #内容创作 #工作流 #效率工具

### Douyin
标题：一套多Agent视频流水线，如何把返工率压到最低
正文：
单会话写脚本又渲染，往往顾头不顾尾。拆成六个专职角色加独立审校，出片稳得多。
标签：#人工智能 #短视频制作 #自动化工具 #提示词工程 #效率提升

### WeChat Channels
短标题：六环节AI视频拆解
正文：
最近把视频制作拆成调研、脚本、配音、视觉、运营和审校六个独立步骤，明显少踩很多坑。
标签：#AI工具 #视频剪辑 #效率方法 #数字创作

### Bilibili
合集：AI 视频工程化实战
分区：知识区 · 科学科普
标题：为什么单Prompt视频Agent总翻车？6角色分工+自进化闭环实战拆解
正文：
- 00:00 单Prompt失败根因
- 01:15 六环节分工架构
- 02:30 独立裁判打分闭环
标签：#AI视频 #MCP #多智能体 #编程效率

### YouTube
Playlist: Agentic Video Production Systems
Category: Science & Technology
Title: Why Single-Prompt Video Agents Fail (6-Stage Multi-Agent Architecture)
Description:
Learn how to build an agentic video production pipeline with live autocomplete research and independent QA gating.
Chapters:
00:00 Why single-prompt video agents drift
01:10 Six specialized stage subagents
02:20 The <85 point bounce-back loop explained without angle brackets -> fixed below
Tags: ai video workflow, multi agent system, mcp server, agent skills
""".replace("The <85 point", "The sub-85 point").replace("-> fixed below", "in detail")

        res = audit_platform_copy(sample)
        self.assertTrue(res["passed"], f"Expected pass, got errors: {res['errors']}")
        self.assertEqual(res["error_count"], 0)
        self.assertEqual(len(res["platforms_audited"]), 5)

    def test_catches_cross_platform_leak_dead_tags_and_youtube_brackets(self) -> None:
        bad_copy = """
### 小红书
标题：这个标题故意写得超级超级长一定要超过二十个字的限制
正文：
大家可以去 github.com/example 搜一下，也可以加微看完整教程。总结一下非常好用！
标签：#这个自造的超长无人搜死标签真的太长了 #抖音同款 #AI工具 #工作流

### 抖音
标题：抖音上怎么做出爆款视频
正文：
其实小红书上很多博主也在用这套方法。
标签：#小红书爆款 #AI工具 #工作流 #效率提升 #短视频

### 视频号
短标题：为什么失败？
正文：
随便写点测试内容。
标签：#AI工具 #工作流 #效率提升 #短视频

### YouTube
Title: Build a <Fast> Multi-Agent Video Studio
Description:
Check out our <85 QA gate!
Tags: ai, video
"""
        res = audit_platform_copy(bad_copy)
        self.assertFalse(res["passed"])
        rules = {e["rule"] for e in res["errors"]}
        self.assertIn("title_too_long", rules)
        self.assertIn("cross_platform_tag_leak", rules)
        self.assertIn("cross_platform_copy_leak", rules)
        self.assertIn("fabricated_long_hashtag", rules)
        self.assertIn("outbound_traffic_violation", rules)
        self.assertIn("short_title_punctuation", rules)
        self.assertIn("youtube_angle_brackets", rules)
        self.assertIn("hashtag_overlap_too_high", rules)
        self.assertGreaterEqual(res["warning_count"], 1)


class TestStageEvaluationLedger(unittest.TestCase):
    def test_records_pass_and_reject_bounceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "data" / "agent_evals.jsonl"

            rejected = record_stage_evaluation(
                work_id="EP-01",
                scores={
                    "agent-01-seo-research": 92,
                    "agent-02-script-hook": 88,
                    "agent-03-voice-sound": 94,
                    "agent-04-visual-cover": 78,
                    "agent-05-platform-copy": 81,
                },
                blocked_issues=["Flat 2D card grid detected", "Douyin leaked Xiaohongshu tag"],
                ledger_path=str(ledger),
                reworks=0,
            )
            self.assertFalse(rejected["passed"])
            self.assertEqual(rejected["verdict"], "REJECTED_REWORK_REQUIRED")
            self.assertEqual(
                rejected["rework_targets"],
                ["agent-04-visual-cover", "agent-05-platform-copy"],
            )

            approved = record_stage_evaluation(
                work_id="EP-01",
                scores={
                    "agent-01-seo-research": 92,
                    "agent-02-script-hook": 88,
                    "agent-03-voice-sound": 94,
                    "agent-04-visual-cover": 91,
                    "agent-05-platform-copy": 93,
                },
                blocked_issues=[],
                skill_upgraded=["agent-04-visual-cover"],
                ledger_path=str(ledger),
                reworks=1,
            )
            self.assertTrue(approved["passed"])
            self.assertEqual(approved["verdict"], "APPROVED")
            self.assertEqual(approved["min_score"], 88.0)

            lines = ledger.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[1])["skill_upgraded"], ["agent-04-visual-cover"])


class TestCleanBuildDebris(unittest.TestCase):
    def test_plan_and_run_preserves_foundation_and_removes_debris(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ep = Path(tmp) / "EP-02_demo"
            ep.mkdir()

            # Protected foundation files
            master_mp4 = ep / "EP-02_final_1080p.mp4"
            master_mp4.write_bytes(b"\x00" * (400 * 1024))  # 400 KB valid master
            source_py = ep / "render.py"
            source_py.write_text("print('render')\n", encoding="utf-8")
            timeline = ep / "timeline.json"
            timeline.write_text('{"segments": []}\n', encoding="utf-8")
            cover = ep / "EP-02_cover_A.jpg"
            cover.write_bytes(b"JPEGDATA")

            # Debris to clean
            frames_dir = ep / "frames"
            frames_dir.mkdir()
            for idx in range(12):
                (frames_dir / f"frame_{idx:04d}.png").write_bytes(b"PNG" * 100)

            segs_dir = ep / "_segs"
            segs_dir.mkdir()
            (segs_dir / "seg0.mp4").write_bytes(b"SEG" * 100)

            silent_v = ep / "EP-02_v.mp4"
            silent_v.write_bytes(b"SILENT" * 100)

            tts_segs = ep / "audio" / "segments"
            tts_segs.mkdir(parents=True)
            (tts_segs / "line_01.wav").write_bytes(b"WAV" * 100)

            # Active directory should be skipped when min_age_minutes=30
            skipped_plan = clean_build_debris(str(ep), mode="plan", min_age_minutes=30)
            self.assertEqual(skipped_plan["matched_count"], 0)
            self.assertEqual(len(skipped_plan["skipped_active"]), 1)

            # Immediate post-QA plan (min_age_minutes=0)
            plan = clean_build_debris(str(ep), mode="plan", min_age_minutes=0)
            self.assertEqual(plan["matched_count"], 4)
            self.assertTrue(frames_dir.exists())  # plan must not delete anything

            # Execute cleanup
            run = clean_build_debris(str(ep), mode="run", min_age_minutes=0)
            self.assertEqual(run["matched_count"], 4)
            self.assertGreater(run["freed_bytes"], 0)

            # Verify debris gone and foundation 100% intact
            self.assertFalse(frames_dir.exists())
            self.assertFalse(segs_dir.exists())
            self.assertFalse(silent_v.exists())
            self.assertFalse(tts_segs.exists())
            self.assertTrue(master_mp4.exists())
            self.assertTrue(source_py.exists())
            self.assertTrue(timeline.exists())
            self.assertTrue(cover.exists())


class TestAutocompleteMockedAndMCPStdio(unittest.TestCase):
    def test_fetch_search_autocomplete_mocked(self) -> None:
        with mock.patch("mcp_server.tools._suggest_youtube", return_value=["ai video agent", "ai video workflow"]), \
             mock.patch("mcp_server.tools._suggest_bing", return_value=["how ai video agents work"]):
            res = fetch_search_autocomplete(["ai video"], lang="en")
            self.assertEqual(res["lang"], "en")
            self.assertGreaterEqual(res["total_suggestions"], 4)
            self.assertIn("youtube_en", res["results"]["ai video"])
            self.assertEqual(res["warnings"], [])

    def test_mcp_stdio_protocol_end_to_end(self) -> None:
        server_script = REPO_ROOT / "mcp_server" / "server.py"
        with tempfile.TemporaryDirectory() as tmp:
            ledger_path = str(Path(tmp) / "evals.jsonl")
            requests = [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {},
                        "clientInfo": {"name": "unittest", "version": "1.0"},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "method": "notifications/initialized",
                },
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/list",
                    "params": {},
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "record_stage_evaluation",
                        "arguments": {
                            "work_id": "EP-STDIO",
                            "scores": {
                                "agent-01-seo-research": 90,
                                "agent-02-script-hook": 91,
                            },
                            "ledger_path": ledger_path,
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "audit_platform_copy",
                        "arguments": {
                            "markdown_text": "### YouTube\nTitle: Clean Agentic Video Workflow\nDescription:\nReal keywords.\nTags: ai video, mcp\n",
                        },
                    },
                },
            ]

            stdin_payload = "\n".join(json.dumps(r) for r in requests) + "\n"
            proc = subprocess.run(
                [sys.executable, str(server_script)],
                input=stdin_payload,
                text=True,
                capture_output=True,
                timeout=15,
                check=True,
            )

            responses = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
            self.assertEqual(len(responses), 4)  # notification emits no response

            # 1. initialize
            self.assertEqual(responses[0]["id"], 1)
            self.assertEqual(responses[0]["result"]["serverInfo"]["name"], "agentic-video-skills")

            # 2. tools/list
            tool_names = [t["name"] for t in responses[1]["result"]["tools"]]
            self.assertEqual(
                tool_names,
                [
                    "fetch_search_autocomplete",
                    "audit_platform_copy",
                    "record_stage_evaluation",
                    "clean_build_debris",
                    "advise_retro_and_kickoff",
                ],
            )

            # 3. tools/call record_stage_evaluation
            eval_payload = json.loads(responses[2]["result"]["content"][0]["text"])
            self.assertTrue(eval_payload["passed"])
            self.assertEqual(eval_payload["verdict"], "APPROVED")

            # 4. tools/call audit_platform_copy
            audit_payload = json.loads(responses[3]["result"]["content"][0]["text"])
            self.assertTrue(audit_payload["passed"])

    def test_mcp_stdio_clean_debris_and_content_length_framing(self) -> None:
        server_script = REPO_ROOT / "mcp_server" / "server.py"
        with tempfile.TemporaryDirectory() as tmp:
            ep = Path(tmp) / "ep_clean"
            ep.mkdir()
            (ep / "master.mp4").write_bytes(b"\x00" * (350 * 1024))
            (ep / "draft_v.mp4").write_bytes(b"TEMP" * 100)

            msg = {
                "jsonrpc": "2.0",
                "id": 99,
                "method": "tools/call",
                "params": {
                    "name": "clean_build_debris",
                    "arguments": {
                        "project_dir": str(ep),
                        "mode": "plan",
                        "min_age_minutes": 0,
                    },
                },
            }
            body = json.dumps(msg).encode("utf-8")
            framed = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body
            proc = subprocess.run(
                [sys.executable, str(server_script)],
                input=framed,
                capture_output=True,
                timeout=15,
                check=True,
            )
            self.assertTrue(proc.stdout.startswith(b"Content-Length:"))
            _, resp_body = proc.stdout.split(b"\r\n\r\n", 1)
            parsed = json.loads(resp_body.decode("utf-8"))
            self.assertEqual(parsed["id"], 99)
            payload = json.loads(parsed["result"]["content"][0]["text"])
            self.assertEqual(payload["matched_count"], 1)
            self.assertEqual(payload["items"][0]["rel_path"], "draft_v.mp4")

    def test_advise_retro_and_kickoff_modes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            csv_p = Path(tmp) / "release_ledger.csv"
            csv_p.write_text(
                "episode_id,channel,style,series,duration_s,outro_type,published_at,snapshot_at,views,ctr,completion_rate,bounce_2s,saves,follows\n"
                "EP01,tech,3d_obsidian,ai_arch,52,question,2026-11-10 12:00,2026-11-15 12:00,5200,18.2%,48%,38%,310,42\n"
                "EP02,tech,3d_obsidian,ai_arch,54,question,2026-11-12 12:00,2026-11-16 12:00,4800,17.0%,46%,40%,280,35\n"
                "EP03,tech,3d_obsidian,ai_arch,50,summary,2026-11-14 12:00,2026-11-18 12:00,6100,19.5%,51%,35%,410,55\n"
                "EP04,tech,flat_blueprint,deep_dive,85,summary,2026-11-16 12:00,2026-11-21 12:00,1200,8.5%,49%,54%,40,1\n"
                "EP05,tech,flat_blueprint,deep_dive,88,summary,2026-11-18 12:00,2026-11-23 12:00,1100,9.0%,45%,52%,35,1\n"
                "EP06,tech,flat_blueprint,deep_dive,90,summary,2026-11-20 12:00,2026-11-25 12:00,1050,8.0%,44%,55%,30,1\n"
                "EP07,tech,kinetic_swiss,ai_arch,48,question,2026-12-03 12:00,2026-12-03 18:00,300,15.0%,50%,36%,20,4\n",
                encoding="utf-8",
            )
            ko = advise_retro_and_kickoff(str(csv_p), channel="tech", mode="kickoff")
            self.assertIn("kinetic_swiss", ko["anti_homogenization"]["forbidden_consecutive_styles"])
            self.assertEqual(ko["recommended_attributes"]["best_duration_bucket"]["key"], "45-60s_sweet_spot")

            rt = advise_retro_and_kickoff(str(csv_p), channel="tech", mode="retro")
            self.assertEqual(rt["matured_count"], 6)
            self.assertEqual(len(rt["maturing_excluded"]), 1)
            self.assertTrue(any("3d_obsidian" in law for law in rt["verified_laws"]))
            self.assertTrue(any(r["episode_id"] == "EP04" for r in rt["high_roi_thumbnail_reworks"]))


if __name__ == "__main__":
    unittest.main()
