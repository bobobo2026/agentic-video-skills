<div align="center">

# Agentic Video Skills（多智能体视频生产技能与 MCP 套件）

**1 个主控路由大脑 + 7 个专职闭环子 Agent（含首尾复盘立项军师）+ 独立裁判 `<85 分` 驳回重做 + `SKILL.md` 自进化 + 零依赖 Python MCP Server**

[![License: MIT](https://img.shields.io/badge/License-MIT-38BDF8.svg?style=flat-square)](./LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-34D399.svg?style=flat-square)](https://www.python.org/)
[![MCP Compatible](https://img.shields.io/badge/MCP-stdio%20JSON--RPC%202.0-A855F7.svg?style=flat-square)](https://modelcontextprotocol.io/)
[![Zero Dependencies](https://img.shields.io/badge/依赖-零第三方包(纯标准库)-F59E0B.svg?style=flat-square)](#-零依赖-python-mcp-server)

[English](./README.md) · **简体中文**

<br />

<img src="./assets/l3-hero-demo.webp" alt="Agentic Video Skills 3D Multi-Agent Pipeline Demo" width="100%" />

</div>

---

## 为什么「单 Prompt 视频 Agent」在实战中总是翻车？

如果你试图让一个单一会话、单一 Prompt 的 AI 一次性完成 *“查资料 → 写脚本 → 配音 → 渲染 1080p 动效 → 做封面 → 写 5 个平台文案”*，几乎必然在 4 大顽疾上崩盘：

1. **上下文漂移与规则失忆**：写到第 40 轮渲染画面时，AI 早就忘了开头交代的字数甜点区间、竖屏安全区或平台违禁词。
2. **拍脑袋生造「死标签」与跨平台串味**：没有真实搜索工具时，模型会自造 12 个字没人搜的学术假标签，甚至把小红书文案原封不动复制进抖音、视频号（带着 `#小红书` 标签直接限流）。
3. **平庸扁平的「2D 卡片平铺」画面**：缺乏强约束的视觉导演规则，AI 会惯性画出满屏等大的静态圆角框 + 匀速淡入，毫无焦点重心与物理质感。
4. **既当运动员又当裁判员**：同一个上下文自己生成、自己验收，永远会替自己漏掉缺字方块（`□`）、字幕压边、响度超标和几 GB 的序列帧磁盘垃圾。

**`agentic-video-skills` 从架构层面根治这 4 个问题**：将视频流水线拆解为 **1 个控制面主控 + 7 个上下文隔离的专职子 Agent（含 `agent-07` 首尾复盘与立项军师）**，强制执行 **运动员与裁判员彻底分离（任一环节 `<85 分` 精准驳回返工）**，用 **MCP 工具（手脚）** 补齐实时联网与硬规则校验，并把每次拦截到的新坑写回对应 `SKILL.md`，让整条生产线越拍越强。

---

## MCP（手脚工具） vs Skills（肌肉记忆与自进化错题本）

只给工具没有方法论，Agent 依然会做出平庸内容；只写长 Prompt 没有确定性校验，Agent 依然会幻觉违规。本仓库采用 **Skills + MCP 双模协同**：

| 层次 | 定位 | 解决什么问题 | 本仓库内置 |
| :--- | :--- | :--- | :--- |
| **MCP Server** (`mcp_server/`) | **确定性手脚（Tools）** | 开片前历史胜率选型与满 3 天复盘归因、实时拉取搜索下拉框、正则硬审计跨平台串味、记录 `agent_evals.jsonl` 台账、安全清理构建杂物 | 5 个纯 Python 标准库工具（JSON-RPC 2.0 over `stdio`） |
| **Agent Skills** (`.agents/skills/`) | **肌肉记忆与进化错题本** | 严格角色边界、开片复盘选型策略、焦点视觉导演 v1.4、前 2 秒黄金钩子、GPU 互斥防死机护栏，以及 **QA 与复盘持续回写的历史踩坑铁律** | 8 套即插即用 `SKILL.md`（`agent-00` ~ `agent-07`） |

> **全面兼容**：原生支持 **Claude Code**、**Antigravity**、**Cursor**、**Codex** 及 **Claude Desktop**。

---

## 1 + 7 闭环专职 Agent 矩阵

<p align="center">
  <img src="./assets/architecture-banner.svg" alt="Agentic Video Skills 架构图" width="100%" />
</p>

| 角色 | Skill 文件 | 核心职责 | 必守硬护栏 |
| :--- | :--- | :--- | :--- |
| **00 · 主控大脑** | [`agent-00-orchestrator/SKILL.md`](./.agents/skills/agent-00-orchestrator/SKILL.md) | 纯控制面：先对齐唯一「灵魂」、管 WIP 限产、派发精简任务单 | 绝不越俎代庖改画面/文案；绝不接受运动员自评 |
| **07 · 复盘与立项军师** | [`agent-07-retro-strategy/SKILL.md`](./.agents/skills/agent-07-retro-strategy/SKILL.md) | 首尾双栖数据军师：**开片第 0 棒**选定高胜率题材/片长/排重风格/实验变量；**盘后满 3 天**复盘归因驱动 `01–05` 进化 | 严禁对 `<3 天` 未成熟数据下定论；强制近 3 条风格排重；锁定高完播低 CTR 旧片换封宝藏 |
| **01 · 调研与 SEO** | [`agent-01-seo-research/SKILL.md`](./.agents/skills/agent-01-seo-research/SKILL.md) | 一手文献/古籍/论文核查、敏感词排雷、多平台实时搜索下拉框长尾词挖掘 | 强制调用 `fetch_search_autocomplete`；严禁脑补假词；搜索短句与 `#话题池` 严格分层 |
| **02 · 脚本与钩子** | [`agent-02-script-hook/SKILL.md`](./.agents/skills/agent-02-script-hook/SKILL.md) | 将确认的「灵魂」转译为高留存口播稿与 TTS 标注稿 | 前 2 秒反差好奇缺口；精确甜点档字数控制；清零 AI 朗诵套话；英文缩写防吞字分词 |
| **03 · 配音与声学** | [`agent-03-voice-sound/SKILL.md`](./.agents/skills/agent-03-voice-sound/SKILL.md) | 本地拟真 TTS 合成、按题材定制微情绪与变速、物理建模 Foley 拟音、母带响度校准 | GPU 文件排他锁（防止与无头浏览器并发 OOM）；FFmpeg 两遍 `loudnorm` 锁死 `-16.0 ± 0.4 LUFS` |
| **04 · 视觉与封面** | [`agent-04-visual-cover/SKILL.md`](./.agents/skills/agent-04-visual-cover/SKILL.md) | 焦点视觉导演（v1.4）+ 瞄准 `>= 16% CTR` 的高反差封面体系 | 禁用扁平 2D 卡片平铺；强制 `10:1` 主次尺度差、真 Z 轴推拉甩镜、二阶弹簧碰撞震感、1080p 预览与浅底真 Alpha 合成 |
| **05 · 多平台运营** | [`agent-05-platform-copy/SKILL.md`](./.agents/skills/agent-05-platform-copy/SKILL.md) | YouTube / B站 / 小红书 / 抖音 / 微信视频号五平台独立原生包装 | 各平台词库完全隔离；国内平台 `#标签` 重合率 `<= 50%`；视频号短标题 6–10 字零标点；YouTube 禁 `<` `>` |
| **06 · 独立总审校** | [`agent-06-qa-eval/SKILL.md`](./.agents/skills/agent-06-qa-eval/SKILL.md) | 独立铁面裁判 & 能力进化官：逐帧审查成片/封面/文案，给前 5 个 Agent 百分制打分 | 任一环节 `< 85 分` 定向驳回返工；新坑自动写回对应 `SKILL.md` 升级版本；准出自动清理构建杂物 |

---

## 独立工程避坑套件（单文件零依赖工具 + 专属 Skill）

直接从一线生产事故抽离出来的即插即用套件（纯 Python 标准库，零第三方依赖，可单独拷贝使用）：

| 套件名称 | 专属 Skill 规则卡 | 可直接运行的工具代码 | 根治什么真实惨案 |
| :--- | :--- | :--- | :--- |
| **Apple Silicon MLX 硬件锁** | [`mlx-apple-silicon-guard/SKILL.md`](./.agents/skills/mlx-apple-silicon-guard/SKILL.md) | [`tools/mlx_guard.py`](./tools/mlx_guard.py) | 根治 24GB Mac 跑本地 MLX 语音/模型叠加无头 Chrome 触发 `watchdogd` 整机重启与 20 个 swap 爆盘（`fcntl.flock` GPU 排他锁 + 安全显存/缓存/常驻上限 + 磁盘/swap 预检） |
| **零弹窗静默浏览器上传器** | [`silent-browser-upload/SKILL.md`](./.agents/skills/silent-browser-upload/SKILL.md) | [`tools/silent_browser_upload.py`](./tools/silent_browser_upload.py) | 零 OAuth、零 macOS `NSOpenPanel` 弹窗的后台 Chrome 静默传片与定时守卫（拦截 `prototype.click` + 2MB 分块 `DataTransfer` 穿透 Shadow DOM/iframe + 受控时间框离焦回读防呆 + `PIT-025` 锁屏前置门禁） |

---

## 零依赖 Python MCP Server

`mcp_server/server.py` 仅依赖 **Python 3.10+ 标准库**（无需安装任何第三方依赖，无环境冲突），原生实现标准 MCP 协议（`initialize`、`notifications/initialized`、`ping`、`tools/list`、`tools/call`），直接暴露 5 个高价值工具：

1. **`fetch_search_autocomplete(seeds, lang)`**
   - 并发拉取 **YouTube / B站 / 百度 / Bing** 实时搜索下拉框联想词，自动展开「为什么 / 怎么」或「why / how」痛点问句。
   - 若词根过于书面生僻返回 0 联想，立即告警提示换大众口语词根。

2. **`audit_platform_copy(markdown_text)`**
   - 自动扫描跨平台标签/正文串味（如抖音出现小红书词）、`> 9` 字自造无人搜死标签、跨平台标签重合度超标（`> 3` 个或 `> 50%`）、外链导流违规词、各平台标题字数与视频号短标题标点越界、YouTube 禁用的 `<` / `>` 尖括号，以及 AI 朗诵腔套话。

3. **`record_stage_evaluation(work_id, scores, blocked_issues, ledger_path)`**
   - 追加写入 `agent_evals.jsonl` 评分台账，自动计算最低分与均分，直接判定 `APPROVED`（全员 `>= 85`）或 `REJECTED_REWORK_REQUIRED` 并点名需要返工的子 Agent。

4. **`clean_build_debris(project_dir, mode, min_age_minutes)`**
   - 严格保护源码（`*.py`/`*.ts`/`*.tsx`/`*.json`/`*.srt`）、时间轴、素材、封面与有效成片基座，支持 `mode="plan"` 预览或 `mode="run"` 安全清理 `frames/`、`_segs/`、`*_v.mp4`、散碎配音 `audio/segments/*.wav` 与单集重复 `node_modules/`。

5. **`advise_retro_and_kickoff(ledger_csv_path, channel, mode, min_maturity_days, wip_cap)`**
   - **`mode="kickoff"`（开片第 0 棒）**：读取满 3 天成熟历史作品，自动选出高胜率片长档位、对最近 3 条视觉风格做强制排重、检查 WIP 库存上限，并自动推荐本条最值得验证的唯一 A/B 变量（优先补齐 `n=2` 差 1 条满 3 条定论的分组）。
   - **`mode="retro"`（盘后复盘归因）**：自动剥离 `< 3 天` 爬坡期样本，提炼显著达标规律（`n >= 3` 且领先 `>= 30%`），筛出高完播低 CTR 的旧片换封宝藏，并将流量短板精准归因至 `01–05` 号子 Agent。

---

## 快速开始（30 秒一键安装与自检）

### 1. 克隆并将 8 套 Skill（`agent-00` ~ `agent-07`）安装到你的视频项目

```bash
git clone https://github.com/bobobo2026/agentic-video-skills.git
cd agentic-video-skills

# 一键安装全部 8 套 Skill 到目标项目 .agents/skills/
./scripts/install.sh /path/to/your-project

# 可选：同步创建 .claude/skills/ 软链以适配 Claude Code
./scripts/install.sh /path/to/your-project --with-claude-link
```

### 2. 在 Claude Desktop / Cursor / Claude Code / Antigravity 中挂载 MCP

将以下配置粘贴到你的 MCP 配置文件中（示例见 [`examples/mcp-config.json`](./examples/mcp-config.json)）：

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

### 3. 一行本地自检与工作流演示

```bash
# 1）运行完整自动化单测（覆盖 5 个 MCP 工具 + 真实 stdio JSON-RPC 端到端握手）
python3 -m unittest discover -s tests -v

# 2）一行 MCP `tools/list` 冒烟自检（正常应返回全部 5 个工具名）
printf '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}\n' \
  | python3 mcp_server/server.py \
  | python3 -c 'import json,sys; print([t["name"] for t in json.load(sys.stdin)["result"]["tools"]])'

# 3）运行多环节 + <85 分驳回闭环演示脚本
python3 examples/run_6stage_workflow.py --demo
```

---

## 开源协议

本项目基于 [MIT License](./LICENSE) 开源，欢迎 Fork、魔改并贡献更多平台规则与视觉导演配方！
