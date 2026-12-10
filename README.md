<div align="center">

# Agentic Video Skills

**1 Orchestrator + 7 Specialized Stage Subagents + Closed-Loop Retro Flywheel + Self-Evolving `SKILL.md` + Zero-Dependency Python MCP Server**

[![License: MIT](https://img.shields.io/badge/License-MIT-38BDF8.svg?style=flat-square)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-34D399.svg?style=flat-square)](https://www.python.org/)
[![MCP Compatible](https://img.shields.io/badge/MCP-stdio%20JSON--RPC%202.0-A855F7.svg?style=flat-square)](https://modelcontextprotocol.io/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero%20(Stdlib%20Only)-F59E0B.svg?style=flat-square)](#-zero-dependency-mcp-server)

**English** · [简体中文](./README_ZH.md)

<br />

<img src="./assets/l3-hero-demo.webp" alt="Agentic Video Skills 3D Multi-Agent Pipeline Demo" width="100%" />

</div>

---

## Why Single-Prompt Video Agents Fail

Asking a single monolithic AI session to *"research a topic, write a script, generate TTS, render 1080p motion graphics, design a thumbnail, and publish across 5 platforms"* reliably fails in production:

1. **Context Drift & Forgotten Rules**: By the time the agent finishes rendering video frames, it forgets the SEO constraints, aspect-ratio safe zones, or platform-specific title rules you gave it 40 turns ago.
2. **Hallucinated Keywords & Dead Hashtags**: Without live search tooling, models invent academic jargon hashtags (`#PostQuantumCryptographyPQC`) that zero real humans search, and copy-paste identical captions across YouTube, Bilibili, Xiaohongshu, Douyin, and WeChat Channels (even leaking competitor brand names!).
3. **Flat, Generic "2D Card Grid" Visuals**: Left unchecked, coding agents default to static rounded boxes with linear fade-ins instead of focal hierarchy, true camera motion, and tactile spring physics.
4. **Grading Its Own Homework**: When the same agent that rendered the video also "reviews" it, it rationalizes clipped text, missing glyphs (`□`), bad audio loudness, and disk-bloating temp frame dumps.

**`agentic-video-skills` fixes this at the architecture level**: it splits production into **1 Control-Plane Orchestrator + 7 isolated Stage Subagents** (including `agent-07` as the Stage-0 kickoff & post-publish retro strategist), enforces **Athlete/Referee separation** with a hard **`<85` score bounce-back loop**, pairs evolving **`SKILL.md` muscle memory** with a **zero-dependency MCP Server**, and automatically writes newly caught bugs back into the responsible skill so the studio gets permanently sharper with every episode.

---

## MCP (Hands) vs. Skills (Muscle Memory)

Most AI repos pick only one side of the equation. Production video engineering needs **both**:

| Layer | Role in Studio | What It Provides | Included Here |
| :--- | :--- | :--- | :--- |
| **MCP Server** (`mcp_server/`) | **The Hands (Deterministic Tools)** | Pre-kickoff data-driven format selection & `>=3-day` post-publish retro, live search autocomplete, strict copy compliance audits, JSONL QA ledger writes, safe debris pruning | 5 stdlib-only Python tools over JSON-RPC 2.0 `stdio` |
| **Agent Skills** (`.agents/skills/`) | **Muscle Memory & Evolving Playbooks** | Stage boundaries, pre-kickoff retro strategy, anti-flatness visual direction, 2-second hook math, GPU safety rails, and **battle-tested pitfall checklists upgraded by QA** | 8 drop-in `SKILL.md` playbooks (`agent-00` .. `agent-07`) |

> **Compatibility**: Works out of the box with **Claude Code**, **Antigravity**, **Cursor**, **Codex**, and **Claude Desktop**.

---

## The 1 + 7 Closed-Loop Agent Roster

<p align="center">
  <img src="./assets/architecture-banner.svg" alt="Agentic Video Skills Architecture" width="100%" />
</p>

| Agent | Skill Path | Core Mandate | Key Guardrails |
| :--- | :--- | :--- | :--- |
| **00 · Orchestrator** | [`agent-00-orchestrator/SKILL.md`](./.agents/skills/agent-00-orchestrator/SKILL.md) | Control Plane only — aligns the single core **Soul**, enforces WIP cap, dispatches briefs | Never edits frames/copy directly; never accepts self-graded work |
| **07 · Retro & Kickoff Strategy** | [`agent-07-retro-strategy/SKILL.md`](./.agents/skills/agent-07-retro-strategy/SKILL.md) | Dual-end flywheel strategist — runs **Stage 0 pre-kickoff attribute selection** & **`>=3-day` post-publish retro attribution** | Bans judging `<3-day` data; enforces last-3 style dedup; picks 1 falsifiable A/B variable; flags high-retention/low-CTR thumbnail reworks |
| **01 · SEO & Research** | [`agent-01-seo-research/SKILL.md`](./.agents/skills/agent-01-seo-research/SKILL.md) | Primary-source fact verification, compliance redlines, and live search autocomplete mining | Mandatory `fetch_search_autocomplete`; zero hallucinated keywords; 2-layer search phrase vs `#hashtag` split |
| **02 · Script & Hook** | [`agent-02-script-hook/SKILL.md`](./.agents/skills/agent-02-script-hook/SKILL.md) | Translates the Soul into high-retention conversational scripts + TTS-ready tracks | 2-second curiosity gap; exact sweet-spot word counts; zero AI clichés; acronym TTS tokenization |
| **03 · Voice & Sound** | [`agent-03-voice-sound/SKILL.md`](./.agents/skills/agent-03-voice-sound/SKILL.md) | Neural TTS synthesis, genre-matched tempo/emotion curves, procedural Foley, mastering | Exclusive GPU mutex lock (prevents OOM/crashes with Chromium); `-16.0 ± 0.4 LUFS` two-pass `loudnorm` |
| **04 · Visual & Cover** | [`agent-04-visual-cover/SKILL.md`](./.agents/skills/agent-04-visual-cover/SKILL.md) | Cinema-grade motion direction (v1.4) + high-contrast thumbnails targeting `>= 16% CTR` | Bans flat 2D card grids; enforces `10:1` hero scale hierarchy, Z-axis dolly/whip-pan, 2nd-order spring physics, safe zones & light-canvas alpha compositing |
| **05 · Platform Copy** | [`agent-05-platform-copy/SKILL.md`](./.agents/skills/agent-05-platform-copy/SKILL.md) | Algorithm-native packaging for YouTube, Bilibili, Xiaohongshu, Douyin, and WeChat Channels | Strict platform isolation; `<= 50%` tag overlap; zero competitor brand leaks; WeChat Channels zero-punctuation short title |
| **06 · QA Gatekeeper** | [`agent-06-qa-eval/SKILL.md`](./.agents/skills/agent-06-qa-eval/SKILL.md) | Independent referee & evolution officer — scores Stages `01–05` on a 100-pt rubric | Any stage `< 85` triggers targeted bounce-back; new failure modes auto-upgrade `SKILL.md`; purges build debris on approval |

---

## Standalone Production Kits & Drop-in Skills

Battle-tested single-file Python stdlib modules + matching `SKILL.md` playbooks extracted from real production incidents (zero third-party dependencies):

| Kit | Skill Playbook | Runnable Tool | What Pain It Kills |
| :--- | :--- | :--- | :--- |
| **Apple Silicon MLX Guard** | [`mlx-apple-silicon-guard/SKILL.md`](./.agents/skills/mlx-apple-silicon-guard/SKILL.md) | [`tools/mlx_guard.py`](./tools/mlx_guard.py) | Stops 24 GiB Mac `watchdogd` kernel panics & 20-swapfile OOMs when running local MLX TTS/LLM alongside headless Chromium (`fcntl.flock` GPU mutex + safe memory/cache/wired caps + preflight checks) |
| **Zero-Popup Silent Upload** | [`silent-browser-upload/SKILL.md`](./.agents/skills/silent-browser-upload/SKILL.md) | [`tools/silent_browser_upload.py`](./tools/silent_browser_upload.py) | Zero-OAuth, zero-`NSOpenPanel` background Chrome file upload (`HTMLInputElement.prototype.click` interceptor + 2 MiB chunked `DataTransfer` across Shadow DOM/iframes + React controlled-input readback guard + `PIT-025` macOS lock-screen pre-gate) |

---

## Zero-Dependency MCP Server

`mcp_server/server.py` implements standard **MCP JSON-RPC 2.0 over `stdio`** (`initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call`) using **Python 3.10+ standard library only** — no `pip install`, no fragile SDK version mismatches, instant cold start.

### Exposed Tools

1. **`fetch_search_autocomplete(seeds, lang)`**
   - Concurrently queries live autocomplete endpoints across **YouTube, Bilibili, Baidu, and Bing**, automatically expanding `"how / why"` (English) or `"怎么 / 为什么"` (Chinese) pain-point queries.
   - Flags zero-hit academic seeds immediately so agents pivot to real human search phrasing.

2. **`audit_platform_copy(markdown_text)`**
   - Deterministically catches cross-platform brand leaks (e.g., Douyin copy/tags mentioning Xiaohongshu), fabricated `>9`-character dead hashtags, pairwise hashtag overlap `> 50%` or `> 3` tags, outbound URL/solicitation violations, title length overflows, WeChat Channels disallowed punctuation, YouTube `<`/`>` angle brackets, and AI cliché phrases.

3. **`record_stage_evaluation(work_id, scores, blocked_issues, ledger_path)`**
   - Appends structured QA verdicts to `data/agent_evals.jsonl`, computes `min_score` and `avg_score`, and returns `"APPROVED"` (all `>= 85`) or `"REJECTED_REWORK_REQUIRED"` with exact `rework_targets` sorted by lowest score.

4. **`clean_build_debris(project_dir, mode, min_age_minutes)`**
   - Protects all reproducible foundations (`*.py`, `*.ts`, `*.tsx`, `*.json`, `*.srt`, `assets/`, covers, verified master `.mp4`/`.mov` `>= 300 KB`) while safely previewing (`mode="plan"`) or removing (`mode="run"`) `frames/`, `_segs/`, `*_v.mp4`, loose TTS `audio/segments/*.wav`, and per-episode duplicate `node_modules/`.

5. **`advise_retro_and_kickoff(ledger_csv_path, channel, mode, min_maturity_days, wip_cap)`**
   - **`mode="kickoff"` (Before Stage 01)**: Reads historical matured episodes to select optimal duration buckets, deduplicate visual styles against the last 3 episodes, enforce WIP inventory caps, and pick the highest-leverage single A/B variable (`n=2` cohorts one sample away from `n>=3` statistical significance).
   - **`mode="retro"` (Post-Publish Review)**: Filters out `< 3-day` maturing videos, extracts verified laws (`n >= 3` and `>= 30%` lead), flags high-completion / low-CTR episodes for fast thumbnail swaps, and attributes metric drops back to Stages `01–05`.

---

## 30-Second Quick Start

### 1. Clone & One-Click Install Skills into Your Video Project

```bash
git clone https://github.com/bobobo2026/agentic-video-skills.git
cd agentic-video-skills

# Install all 8 SKILL.md playbooks (agent-00 .. agent-07) into your project's .agents/skills/
./scripts/install.sh /path/to/your-project

# Optional: also create .claude/skills/ symlinks for Claude Code
./scripts/install.sh /path/to/your-project --with-claude-link
```

### 2. Mount the Zero-Dependency MCP Server

Add this to your **Claude Desktop**, **Claude Code** (`.mcp.json`), **Cursor**, or **Antigravity** MCP configuration (also available at [`examples/mcp-config.json`](./examples/mcp-config.json)):

```json
{
  "mcpServers": {
    "agentic-video-skills": {
      "command": "python3",
      "args": ["/path/to/agentic-video-skills/mcp_server/server.py"]
    }
  }
}
```

### 3. One-Line Local Self-Check & Workflow Demo

```bash
# 1) Run the full unit test suite (all 5 tools + end-to-end MCP stdio JSON-RPC handshake)
python3 -m unittest discover -s tests -v

# 2) One-line MCP stdio `tools/list` smoke check (should list all 5 tools)
printf '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}\n' \
  | python3 mcp_server/server.py \
  | python3 -c 'import json,sys; print([t["name"] for t in json.load(sys.stdin)["result"]["tools"]])'

# 3) Try the runnable multi-stage + <85 bounce-back workflow demo
python3 examples/run_6stage_workflow.py --demo
```

---

## Repository Structure

```text
agentic-video-skills/
├── .agents/skills/
│   ├── agent-00-orchestrator/SKILL.md   # Control-plane router, soul alignment & WIP cap
│   ├── agent-01-seo-research/SKILL.md   # Fact-checking & live autocomplete mining
│   ├── agent-02-script-hook/SKILL.md    # 2s hook, duration math & TTS tokenization
│   ├── agent-03-voice-sound/SKILL.md    # GPU mutex lock, Foley & -16 LUFS mastering
│   ├── agent-04-visual-cover/SKILL.md   # v1.4 3D focus camera, springs & 16% CTR cover
│   ├── agent-05-platform-copy/SKILL.md  # 5-platform native packaging & tag isolation
│   ├── agent-06-qa-eval/SKILL.md        # Independent <85 gatekeeper & skill evolution
│   └── agent-07-retro-strategy/SKILL.md # Stage-0 kickoff & >=3-day retro strategist
├── assets/
│   ├── l3-hero-demo.webp                # 3D multi-agent pipeline animated hero demo
│   └── architecture-banner.svg          # Vector system architecture diagram
├── examples/
│   ├── mcp-config.json                  # Drop-in MCP client config snippet
│   └── run_6stage_workflow.py           # Multi-stage pipeline + <85 bounce-back example
├── mcp_server/
│   ├── server.py                        # Zero-dep JSON-RPC 2.0 over stdio MCP server
│   └── tools.py                         # 5 deterministic guardrail tools
├── scripts/
│   └── install.sh                       # 30-second one-click project installer
├── tests/
│   └── test_mcp_and_tools.py            # Automated tests for all 5 tools + MCP stdio
├── LICENSE                              # MIT
├── README.md
└── README_ZH.md
```

---

## License

MIT License — see [LICENSE](./LICENSE) for details.
