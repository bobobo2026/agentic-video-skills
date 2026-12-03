#!/usr/bin/env python3
"""
Deterministic guardrail tools for the 1-Orchestrator + 6-Stage Video Pipeline.

Zero third-party dependencies — runs on Python 3.10+ standard library only.
Exposed via MCP over stdio (`mcp_server/server.py`) and importable directly in Python.
"""
from __future__ import annotations

import concurrent.futures
import datetime
import json
import os
import re
import shutil
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


# ---------------------------------------------------------------------------
# Tool 1: fetch_search_autocomplete
# ---------------------------------------------------------------------------

def _http_get(url: str, timeout: float = 4.5) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _suggest_youtube(query: str, timeout: float = 4.5) -> list[str]:
    try:
        url = (
            "https://suggestqueries.google.com/complete/search"
            f"?client=firefox&ds=yt&q={urllib.parse.quote(query)}"
        )
        data = json.loads(_http_get(url, timeout=timeout))
        raw = data[1] if isinstance(data, list) and len(data) > 1 else []
        return [str(x).strip() for x in raw if str(x).strip()][:10]
    except Exception:
        return []


def _suggest_bilibili(query: str, timeout: float = 4.5) -> list[str]:
    try:
        url = (
            "https://s.search.bilibili.com/main/suggest"
            f"?term={urllib.parse.quote(query)}&main_ver=v1"
        )
        data = json.loads(_http_get(url, timeout=timeout))
        tags = (data.get("result") or {}).get("tag") or []
        return [str(x.get("value") or "").strip() for x in tags if x.get("value")][:10]
    except Exception:
        return []


def _suggest_baidu(query: str, timeout: float = 4.5) -> list[str]:
    try:
        url = f"https://www.baidu.com/sugrec?prod=pc&wd={urllib.parse.quote(query)}"
        data = json.loads(_http_get(url, timeout=timeout))
        gs = data.get("g") or []
        return [str(x.get("q") or "").strip() for x in gs if x.get("q")][:10]
    except Exception:
        return []


def _suggest_bing(query: str, mkt: str = "zh-CN", timeout: float = 4.5) -> list[str]:
    try:
        url = (
            "https://api.bing.com/osjson.aspx"
            f"?query={urllib.parse.quote(query)}&mkt={urllib.parse.quote(mkt)}"
        )
        data = json.loads(_http_get(url, timeout=timeout))
        raw = data[1] if isinstance(data, list) and len(data) > 1 else []
        return [str(x).strip() for x in raw if str(x).strip()][:10]
    except Exception:
        return []


def _has_cjk(text: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in text)


def fetch_search_autocomplete(
    seeds: list[str] | str,
    lang: str = "zh",
    timeout: float = 4.5,
) -> dict[str, Any]:
    """
    Fetch real-time search autocomplete suggestions across YouTube, Bilibili, Baidu, and Bing,
    including natural pain-point expansions ("why/how" or "为什么/怎么").
    """
    if isinstance(seeds, str):
        seed_list = [s.strip() for s in seeds.split(",") if s.strip()]
    else:
        seed_list = [str(s).strip() for s in seeds if str(s).strip()]

    if not seed_list:
        raise ValueError("`seeds` must contain at least one non-empty keyword string.")

    norm_lang = (lang or "zh").strip().lower()
    if norm_lang not in ("zh", "en", "both", "auto"):
        raise ValueError("`lang` must be one of: 'zh', 'en', 'both', 'auto'.")

    results: dict[str, dict[str, list[str]]] = {}
    warnings: list[str] = []
    total_suggestions = 0

    for seed in seed_list:
        effective_lang = ("zh" if _has_cjk(seed) else "en") if norm_lang == "auto" else norm_lang
        tasks: dict[str, concurrent.futures.Future[list[str]]] = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            if effective_lang in ("en", "both"):
                tasks["youtube_en"] = ex.submit(_suggest_youtube, seed, timeout)
                tasks["youtube_how"] = ex.submit(_suggest_youtube, f"how {seed}", timeout)
                tasks["youtube_why"] = ex.submit(_suggest_youtube, f"why {seed}", timeout)
                tasks["bing_en"] = ex.submit(_suggest_bing, seed, "en-US", timeout)
            if effective_lang in ("zh", "both"):
                tasks["bilibili"] = ex.submit(_suggest_bilibili, seed, timeout)
                tasks["baidu"] = ex.submit(_suggest_baidu, seed, timeout)
                tasks["pain_why_zh"] = ex.submit(_suggest_baidu, f"{seed} 为什么", timeout)
                tasks["pain_how_zh"] = ex.submit(_suggest_baidu, f"{seed} 怎么", timeout)
                tasks["bing_zh"] = ex.submit(_suggest_bing, seed, "zh-CN", timeout)
                tasks["youtube_zh"] = ex.submit(_suggest_youtube, seed, timeout)

            seed_res = {k: fut.result() for k, fut in tasks.items()}

        seed_count = sum(len(v) for v in seed_res.values())
        total_suggestions += seed_count
        results[seed] = seed_res

        if seed_count == 0:
            warnings.append(
                f"Seed '{seed}' returned 0 live suggestions — likely too niche/academic or network-blocked. "
                "Try a shorter, colloquial 2-4 word root."
            )

    return {
        "lang": norm_lang,
        "seeds": seed_list,
        "total_suggestions": total_suggestions,
        "results": results,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Tool 2: audit_platform_copy
# ---------------------------------------------------------------------------

PLATFORM_ALIASES: dict[str, str] = {
    "小红书": "xiaohongshu",
    "xiaohongshu": "xiaohongshu",
    "rednote": "xiaohongshu",
    "xhs": "xiaohongshu",
    "抖音": "douyin",
    "douyin": "douyin",
    "视频号": "wechat_channels",
    "微信视频号": "wechat_channels",
    "wechat channels": "wechat_channels",
    "channels": "wechat_channels",
    "b站": "bilibili",
    "bilibili": "bilibili",
    "youtube": "youtube",
    "yt": "youtube",
}

FOREIGN_PLATFORM_TOKENS: dict[str, tuple[str, ...]] = {
    "xiaohongshu": ("抖音", "douyin", "视频号", "b站", "bilibili", "youtube", "油管"),
    "douyin": ("小红书", "xiaohongshu", "rednote", "视频号", "b站", "bilibili", "youtube", "油管"),
    "wechat_channels": ("小红书", "xiaohongshu", "rednote", "抖音", "douyin", "b站", "bilibili", "youtube", "油管"),
    "bilibili": ("小红书", "xiaohongshu", "抖音", "douyin", "视频号", "youtube", "油管"),
}

OUTBOUND_TRAFFIC_BAN: tuple[str, ...] = (
    "http://",
    "https://",
    "www.",
    ".com",
    "github",
    "gitee",
    "应用商店",
    "app store",
    "淘宝",
    "闲鱼",
    "微信号",
    "加微",
    "+v",
    "vx",
    "公众号",
    "去搜",
    "搜一下",
)

CROSS_SEARCH_RE = re.compile(
    r"(?:GitHub|B站|抖音|小红书|视频号|微信|百度|谷歌|YouTube)\s*(?:上)?搜",
    re.IGNORECASE,
)

AI_CLICHE_PHRASES: tuple[str, ...] = (
    "总结一下",
    "值得注意的是",
    "让我们来看看",
    "综上所述",
    "不可否认",
    "在这个飞速发展的时代",
    "众所周知",
    "in this fast-paced era",
    "it is worth noting",
    "let's dive in",
    "in conclusion",
    "delve into",
    "game-changer",
)

DOMESTIC_SHORT_PLATFORMS = ("xiaohongshu", "douyin", "wechat_channels")


def _normalize_platform(heading: str) -> str | None:
    cleaned = re.sub(r"[（(].*?[）)]", "", heading).strip().lower()
    for alias, canonical in PLATFORM_ALIASES.items():
        if cleaned == alias or alias in cleaned:
            return canonical
    return None


def _extract_field(body: str, keys: tuple[str, ...]) -> str | None:
    pattern = r"^(?:" + "|".join(re.escape(k) for k in keys) + r")[：:]\s*(.*)$"
    m = re.search(pattern, body, re.MULTILINE | re.IGNORECASE)
    return m.group(1).strip() if m else None


def _extract_multiline_body(body: str) -> str:
    m = re.search(
        r"^(?:正文|Body|Description)[：:]\s*\n(.*?)(?=^(?:标签|Tags|Hashtags|短标题|Short Title|标题|Title)[：:]|\Z)",
        body,
        re.MULTILINE | re.DOTALL | re.IGNORECASE,
    )
    if m:
        return m.group(1).strip()
    inline = _extract_field(body, ("正文", "Body", "Description"))
    return inline or ""


def _parse_platform_blocks(markdown_text: str) -> dict[str, dict[str, Any]]:
    text = markdown_text.replace("\r\n", "\n")
    for marker in ("## 发布用（直接复制）", "## 发布用", "## Publish Copy", "## Distribution Copy"):
        if marker in text:
            after = text.split(marker, 1)[1]
            text = re.split(r"\n##\s+", after, maxsplit=1)[0]
            break

    blocks: dict[str, dict[str, Any]] = {}
    parts = re.split(r"\n###\s+", "\n" + text)
    for part in parts[1:]:
        lines = part.split("\n", 1)
        heading = lines[0].strip()
        body = lines[1] if len(lines) > 1 else ""
        canonical = _normalize_platform(heading)
        if not canonical:
            continue
        blocks[canonical] = {
            "heading": heading,
            "title": _extract_field(body, ("标题", "Title")),
            "short_title": _extract_field(body, ("短标题", "Short Title")),
            "body": _extract_multiline_body(body),
            "tags": _extract_field(body, ("标签", "Tags", "Hashtags")),
            "collection": _extract_field(body, ("合集", "Playlist", "Collection")),
            "category": _extract_field(body, ("分类", "分区", "Category")),
            "raw": body,
        }
    return blocks


def _count_cjk(text: str) -> int:
    return sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")


def audit_platform_copy(markdown_text: str) -> dict[str, Any]:
    """
    Audit multi-platform video publish copy for:
      - Cross-platform brand/tag leakage (e.g., Douyin mentioning Xiaohongshu)
      - Fabricated long dead hashtags (>9 CJK chars)
      - Excessive cross-platform hashtag overlap (>3 shared tags or >50%)
      - Outbound traffic / solicitation redlines
      - Title length and WeChat Channels punctuation rules
      - YouTube forbidden angle brackets (< or >) and 500-char tag cap
      - AI-recitation cliché warnings
    """
    if not isinstance(markdown_text, str) or not markdown_text.strip():
        raise ValueError("`markdown_text` must be a non-empty markdown string.")

    blocks = _parse_platform_blocks(markdown_text)
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    if not blocks:
        errors.append({
            "platform": "global",
            "rule": "missing_sections",
            "message": "No recognized platform sections found (expected headings like ### YouTube, ### Bilibili, ### Xiaohongshu / ### 小红书, ### Douyin / ### 抖音, ### WeChat Channels / ### 视频号).",
        })
        return {
            "passed": False,
            "error_count": len(errors),
            "warning_count": 0,
            "platforms_audited": [],
            "errors": errors,
            "warnings": warnings,
            "hashtag_overlap": {},
            "summary": "FAILED: No recognized platform sections in markdown.",
        }

    platform_hashtags: dict[str, set[str]] = {}

    for plat, data in blocks.items():
        title = data["title"] or ""
        short_title = data["short_title"] or ""
        body = data["body"] or ""
        tags_str = data["tags"] or ""
        raw = data["raw"] or ""
        low_raw = raw.lower()

        # 1. Title & platform-specific structural checks
        if plat == "xiaohongshu":
            if not title:
                errors.append({"platform": plat, "rule": "missing_title", "message": "Xiaohongshu requires a title (标题 / Title)."})
            elif len(title) > 20:
                errors.append({"platform": plat, "rule": "title_too_long", "message": f"Xiaohongshu title is {len(title)} chars (max 20): '{title}'"})

        elif plat == "douyin":
            if not title:
                errors.append({"platform": plat, "rule": "missing_title", "message": "Douyin requires a title (标题 / Title)."})
            elif len(title) > 55:
                errors.append({"platform": plat, "rule": "title_too_long", "message": f"Douyin title is {len(title)} chars (exceeds 55-char cap): '{title}'"})

        elif plat == "wechat_channels":
            if not short_title:
                errors.append({"platform": plat, "rule": "missing_short_title", "message": "WeChat Channels requires Short Title (短标题, 6-10 chars, no punctuation)."})
            else:
                if re.search(r"[^0-9A-Za-z\u4e00-\u9fff 《》]", short_title):
                    errors.append({
                        "platform": plat,
                        "rule": "short_title_punctuation",
                        "message": f"WeChat Channels short title contains unsupported punctuation (allowed: CJK, letters, digits, spaces, 《》): '{short_title}'",
                    })
                if len(short_title) < 6 or len(short_title) > 16:
                    errors.append({
                        "platform": plat,
                        "rule": "short_title_length",
                        "message": f"WeChat Channels short title is {len(short_title)} chars (must be 6-16, recommended 6-10): '{short_title}'",
                    })
                elif len(short_title) > 10:
                    warnings.append({
                        "platform": plat,
                        "rule": "short_title_recommended_length",
                        "message": f"WeChat Channels short title is {len(short_title)} chars (recommended <= 10): '{short_title}'",
                    })

        elif plat == "bilibili":
            if not title:
                errors.append({"platform": plat, "rule": "missing_title", "message": "Bilibili requires a title (标题 / Title)."})
            elif len(title) > 80:
                errors.append({"platform": plat, "rule": "title_too_long", "message": f"Bilibili title is {len(title)} chars (max 80)."})

        elif plat == "youtube":
            if not title:
                errors.append({"platform": plat, "rule": "missing_title", "message": "YouTube requires a title."})
            elif len(title) > 100:
                errors.append({"platform": plat, "rule": "title_too_long", "message": f"YouTube title is {len(title)} chars (max 100)."})
            if tags_str and len(tags_str) > 500:
                errors.append({"platform": plat, "rule": "tags_too_long", "message": f"YouTube tags string is {len(tags_str)} chars (max 500)."})
            yt_combined = "\n".join(x for x in (title, body, tags_str) if x)
            if "<" in yt_combined or ">" in yt_combined:
                errors.append({
                    "platform": plat,
                    "rule": "youtube_angle_brackets",
                    "message": "YouTube title/description/tags forbid '<' and '>' characters (rejected by YouTube Studio).",
                })

        # 2. Cross-platform leakage & dead hashtag validation
        if plat in FOREIGN_PLATFORM_TOKENS:
            foreign_tokens = FOREIGN_PLATFORM_TOKENS[plat]
            tag_low = tags_str.lower()
            tag_leaks = [tok for tok in foreign_tokens if tok in tag_low]
            if tag_leaks:
                errors.append({
                    "platform": plat,
                    "rule": "cross_platform_tag_leak",
                    "message": f"{plat} hashtags contain foreign platform terms ({', '.join(tag_leaks)}). Replace with native platform tags.",
                })

            body_and_title_low = (title + "\n" + short_title + "\n" + body).lower()
            text_leaks = [tok for tok in foreign_tokens if tok in body_and_title_low]
            if text_leaks:
                errors.append({
                    "platform": plat,
                    "rule": "cross_platform_copy_leak",
                    "message": f"{plat} title/body mentions foreign platform terms ({', '.join(text_leaks)}).",
                })

            parsed_tags = re.findall(r"#([^\s#]+)", tags_str)
            platform_hashtags[plat] = {tg.lower() for tg in parsed_tags}

            long_tags = [
                tg for tg in parsed_tags
                if _count_cjk(tg) > 9 or (_has_cjk(tg) and len(tg) > 15) or (not _has_cjk(tg) and len(tg) > 28)
            ]
            if long_tags:
                errors.append({
                    "platform": plat,
                    "rule": "fabricated_long_hashtag",
                    "message": (
                        f"{plat} contains overly long fabricated hashtags (>9 CJK chars — move long-tail questions into title/opening paragraph): "
                        + ", ".join(f"#{t}" for t in long_tags)
                    ),
                })

        # 3. Outbound traffic / solicitation checks on strict domestic platforms
        if plat in DOMESTIC_SHORT_PLATFORMS:
            hits = [kw for kw in OUTBOUND_TRAFFIC_BAN if kw in low_raw]
            hits.extend(CROSS_SEARCH_RE.findall(raw))
            unique_hits = sorted(set(hits))
            if unique_hits:
                errors.append({
                    "platform": plat,
                    "rule": "outbound_traffic_violation",
                    "message": f"{plat} copy contains banned outbound/solicitation terms: {', '.join(unique_hits)}",
                })
        elif plat == "bilibili":
            b_ban = [kw for kw in OUTBOUND_TRAFFIC_BAN if kw not in ("github", "gitee")]
            hits = sorted(set(kw for kw in b_ban if kw in low_raw))
            if hits:
                warnings.append({
                    "platform": plat,
                    "rule": "outbound_traffic_warning",
                    "message": f"Bilibili copy contains potential outbound solicitation terms: {', '.join(hits)}",
                })

        # 4. AI-recitation clichés (warnings)
        cliche_hits = [p for p in AI_CLICHE_PHRASES if p in low_raw]
        if cliche_hits:
            warnings.append({
                "platform": plat,
                "rule": "ai_recitation_cliche",
                "message": f"{plat} copy contains AI cliché phrasing: {', '.join(cliche_hits)}",
            })

    # 5. Pairwise domestic hashtag overlap check (<= 3 shared tags and <= 50%)
    overlap_report: dict[str, dict[str, Any]] = {}
    present_domestic = [p for p in DOMESTIC_SHORT_PLATFORMS if p in platform_hashtags and platform_hashtags[p]]
    for i in range(len(present_domestic)):
        for j in range(i + 1, len(present_domestic)):
            p1, p2 = present_domestic[i], present_domestic[j]
            s1, s2 = platform_hashtags[p1], platform_hashtags[p2]
            shared = sorted(s1 & s2)
            denom = max(1, min(len(s1), len(s2)))
            ratio = round(len(shared) / denom, 2)
            pair_key = f"{p1}__vs__{p2}"
            overlap_report[pair_key] = {
                "shared_count": len(shared),
                "overlap_ratio": ratio,
                "shared_tags": shared,
            }
            if len(shared) > 3 or ratio > 0.50:
                errors.append({
                    "platform": f"{p1}/{p2}",
                    "rule": "hashtag_overlap_too_high",
                    "message": (
                        f"Hashtag overlap between {p1} and {p2} is too high "
                        f"({len(shared)} shared, {int(ratio * 100)}% > 50% or > 3 tags): "
                        + ", ".join(f"#{t}" for t in shared)
                    ),
                })

    passed = len(errors) == 0
    summary = (
        f"PASSED ({len(blocks)} platforms audited, 0 errors, {len(warnings)} warnings)"
        if passed
        else f"FAILED ({len(errors)} errors, {len(warnings)} warnings across {len(blocks)} platforms)"
    )

    return {
        "passed": passed,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "platforms_audited": list(blocks.keys()),
        "errors": errors,
        "warnings": warnings,
        "hashtag_overlap": overlap_report,
        "summary": summary,
    }


# ---------------------------------------------------------------------------
# Tool 3: record_stage_evaluation
# ---------------------------------------------------------------------------

def record_stage_evaluation(
    work_id: str,
    scores: dict[str, float | int],
    blocked_issues: list[str] | None = None,
    ledger_path: str = "data/agent_evals.jsonl",
    skill_upgraded: list[str] | None = None,
    threshold: int = 85,
    reworks: int = 0,
    task_id: str | None = None,
) -> dict[str, Any]:
    """
    Append an independent QA evaluation entry to a JSONL ledger and decide whether
    all stages meet the >=85 approval gate or require targeted bounce-back rework.
    """
    if not isinstance(work_id, str) or not work_id.strip():
        raise ValueError("`work_id` must be a non-empty string.")
    if not isinstance(scores, dict) or not scores:
        raise ValueError("`scores` must be a non-empty dict mapping stage/agent name to 0-100 score.")

    clean_scores: dict[str, float] = {}
    failed_agents: list[dict[str, Any]] = []

    for agent_name, raw_val in scores.items():
        if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
            raise ValueError(f"Score for '{agent_name}' must be a number between 0 and 100.")
        val = float(raw_val)
        if val < 0 or val > 100:
            raise ValueError(f"Score for '{agent_name}' ({val}) is out of valid range [0, 100].")
        clean_scores[str(agent_name)] = round(val, 2)
        if val < threshold:
            failed_agents.append({
                "agent": str(agent_name),
                "score": round(val, 2),
                "deficit": round(threshold - val, 2),
            })

    failed_agents.sort(key=lambda item: item["score"])
    passed = len(failed_agents) == 0
    min_score = min(clean_scores.values())
    avg_score = round(sum(clean_scores.values()) / len(clean_scores), 2)

    record: dict[str, Any] = {
        "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "work_id": work_id.strip(),
        "scores": clean_scores,
        "threshold": threshold,
        "passed": passed,
        "min_score": min_score,
        "avg_score": avg_score,
        "reworks": int(reworks),
        "blocked_issues": [str(x) for x in (blocked_issues or [])],
        "rework_targets": [item["agent"] for item in failed_agents],
        "skill_upgraded": [str(x) for x in (skill_upgraded or [])],
    }
    if task_id:
        record["task_id"] = str(task_id).strip()

    target_path = Path(ledger_path).expanduser()
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with target_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    return {
        "passed": passed,
        "verdict": "APPROVED" if passed else "REJECTED_REWORK_REQUIRED",
        "work_id": record["work_id"],
        "threshold": threshold,
        "min_score": min_score,
        "avg_score": avg_score,
        "failed_agents": failed_agents,
        "rework_targets": record["rework_targets"],
        "ledger_path": str(target_path),
        "record": record,
    }


# ---------------------------------------------------------------------------
# Tool 4: clean_build_debris
# ---------------------------------------------------------------------------

PROTECTED_DIR_NAMES = frozenset({
    ".git",
    ".agents",
    ".claude",
    ".venv",
    "venv",
    "models",
    "refs",
    "assets",
    "src",
    "scripts",
    "docs",
    "mcp_server",
    "tests",
})

PROTECTED_FILE_EXTS = (
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".html", ".css",
    ".json", ".md", ".srt", ".csv", ".sh", ".txt", ".yaml", ".yml",
)

TEMP_MEDIA_RE = re.compile(
    r"(_v\.mp4$|_silent\.mp4$|_nosound\.mp4$|^draft\d*\.mp4$|_preview\d*\.mp4$|_预览\d*\.mp4$|_tmp\.mp4$|_temp\.mp4$)",
    re.IGNORECASE,
)

FRAME_DIR_RE = re.compile(
    r"^(frames|frames_[a-z0-9_]+|_frames|raw_frames|render_frames)$",
    re.IGNORECASE,
)

FRAME_FILE_RE = re.compile(r"^(frame[_-]?)?\d+\.(png|jpg|jpeg|webp)$", re.IGNORECASE)

TTS_SEG_DIR_NAMES = frozenset({"segments", "segments_en", "segments_zh", "segments_backup", "segments_edgetts_backup"})
TTS_PARENT_NAMES = frozenset({"audio", "tts", "voice", "配音"})
INTERMEDIATE_WAV_RE = re.compile(r"^(master_(en|zh|raw)|audio_bgm_prepared|.*_raw)\.wav$", re.IGNORECASE)
TEMP_STAGE_DIRS = frozenset({"_segs", "_tmp", "_trash", "_待删除"})


def _dir_size(path: Path) -> int:
    if path.is_symlink():
        return 0
    if path.is_file():
        return path.stat().st_size
    total = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]
        for fn in files:
            fp = Path(root) / fn
            if not fp.is_symlink() and fp.exists():
                total += fp.stat().st_size
    return total


def _latest_mtime(path: Path) -> float:
    latest = 0.0
    for root, dirs, files in os.walk(path):
        dirs[:] = [
            d for d in dirs
            if d not in ("node_modules", ".venv", "venv", "__pycache__", ".git")
            and not (Path(root) / d).is_symlink()
        ]
        for fn in files:
            fp = Path(root) / fn
            if not fp.is_symlink() and fp.exists():
                latest = max(latest, fp.stat().st_mtime)
    return latest


def _has_valid_master_video(unit_dir: Path, min_bytes: int = 300 * 1024) -> bool:
    for root, dirs, files in os.walk(unit_dir):
        dirs[:] = [
            d for d in dirs
            if d not in ("node_modules", "_segs", "_tmp", "_trash", "frames", "_frames")
            and not (Path(root) / d).is_symlink()
        ]
        for fn in files:
            if not fn.lower().endswith((".mp4", ".mov")):
                continue
            if TEMP_MEDIA_RE.search(fn):
                continue
            fp = Path(root) / fn
            if not fp.is_symlink() and fp.exists() and fp.stat().st_size >= min_bytes:
                return True
    return False


def _is_pure_frame_sequence_dir(dp: Path) -> bool:
    files: list[str] = []
    for _, _, fs in os.walk(dp):
        for fn in fs:
            if not fn.startswith("."):
                files.append(fn)
    if len(files) < 10:
        return False
    numbered = sum(1 for fn in files if FRAME_FILE_RE.match(fn))
    return (numbered / len(files)) >= 0.80


def _discover_episode_units(root_dir: Path) -> list[Path]:
    """
    If `root_dir` itself directly contains a master video or temp build dirs, treat it as a single unit.
    Otherwise inspect child episode folders (up to depth 2) so batch workspace cleanup works safely.
    """
    direct_files = [p for p in root_dir.iterdir() if p.is_file() and not p.is_symlink()]
    direct_dirs = [p for p in root_dir.iterdir() if p.is_dir() and not p.is_symlink()]

    has_direct_master = any(
        p.suffix.lower() in (".mp4", ".mov")
        and not TEMP_MEDIA_RE.search(p.name)
        and p.stat().st_size >= 300 * 1024
        for p in direct_files
    )
    has_direct_debris_dir = any(
        d.name in TEMP_STAGE_DIRS or FRAME_DIR_RE.match(d.name) or d.name in TTS_PARENT_NAMES
        for d in direct_dirs
    )
    if has_direct_master or has_direct_debris_dir:
        return [root_dir]

    units: list[Path] = []
    for child in sorted(direct_dirs):
        if child.name in PROTECTED_DIR_NAMES or child.name.startswith("."):
            continue
        sub_dirs = [p for p in child.iterdir() if p.is_dir() and not p.is_symlink() and p.name not in PROTECTED_DIR_NAMES]
        child_has_direct_video = any(
            p.is_file() and p.suffix.lower() in (".mp4", ".mov") and not TEMP_MEDIA_RE.search(p.name)
            for p in child.iterdir()
        )
        if child_has_direct_video or not sub_dirs:
            units.append(child)
        else:
            for grand in sorted(sub_dirs):
                units.append(grand)

    return units or [root_dir]


def clean_build_debris(
    project_dir: str,
    mode: str = "plan",
    min_age_minutes: int = 30,
) -> dict[str, Any]:
    """
    Safely identify (mode='plan') or remove (mode='run') intermediate video render debris
    (frames/, _segs/, *_v.mp4, loose TTS segments/*.wav, duplicate node_modules/)
    while strictly preserving source code, timelines, covers, assets, and final master videos.
    """
    if mode not in ("plan", "run"):
        raise ValueError("`mode` must be 'plan' or 'run'.")
    if min_age_minutes < 0:
        raise ValueError("`min_age_minutes` must be >= 0.")

    root = Path(project_dir).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"`project_dir` does not exist or is not a directory: {project_dir}")

    home = Path.home().resolve()
    if root == root.anchor or str(root) in ("/", str(home)):
        raise ValueError(f"Refusing to run debris cleanup on unsafe root directory: {root}")

    now = time.time()
    candidates: list[dict[str, Any]] = []
    skipped_active: list[dict[str, Any]] = []

    for unit in _discover_episode_units(root):
        if min_age_minutes > 0:
            latest = _latest_mtime(unit)
            if latest > 0:
                age_min = (now - latest) / 60.0
                if age_min < min_age_minutes:
                    skipped_active.append({
                        "path": str(unit.relative_to(root)) if unit != root else ".",
                        "age_minutes": round(age_min, 1),
                    })
                    continue

        has_master = _has_valid_master_video(unit)

        for cur_root_str, dirs, files in os.walk(unit):
            cur_root = Path(cur_root_str)
            dirs[:] = [
                d for d in dirs
                if d not in PROTECTED_DIR_NAMES and not (cur_root / d).is_symlink()
            ]

            for d in list(dirs):
                dp = cur_root / d
                rel = str(dp.relative_to(root))

                # A. Explicit temp/segment directories
                if d in TEMP_STAGE_DIRS:
                    if d == "_segs" and not has_master:
                        continue
                    candidates.append({
                        "category": "temp_render_dir",
                        "path": str(dp),
                        "rel_path": rel,
                        "size_bytes": _dir_size(dp),
                        "reason": f"Intermediate render directory ({d}/)",
                    })
                    dirs.remove(d)
                    continue

                # B. Duplicate per-episode node_modules (preserve package.json + src)
                if has_master and d == "node_modules" and (cur_root / "package.json").exists():
                    candidates.append({
                        "category": "duplicate_node_modules",
                        "path": str(dp),
                        "rel_path": rel,
                        "size_bytes": _dir_size(dp),
                        "reason": "Reinstallable via package.json after master video is verified",
                    })
                    dirs.remove(d)
                    continue

                # C. Pure numbered frame sequence directory
                if has_master and FRAME_DIR_RE.match(d) and _is_pure_frame_sequence_dir(dp):
                    candidates.append({
                        "category": "frame_sequence_cache",
                        "path": str(dp),
                        "rel_path": rel,
                        "size_bytes": _dir_size(dp),
                        "reason": "Numbered PNG/JPG frame dump already encoded into master video",
                    })
                    dirs.remove(d)
                    continue

                # D. Loose TTS chunk directories under audio/tts
                if has_master and d in TTS_SEG_DIR_NAMES and cur_root.name.lower() in TTS_PARENT_NAMES:
                    audio_chunks = [
                        f for f in os.listdir(dp)
                        if f.lower().endswith((".wav", ".mp3"))
                    ]
                    if audio_chunks:
                        candidates.append({
                            "category": "loose_tts_segments",
                            "path": str(dp),
                            "rel_path": rel,
                            "size_bytes": _dir_size(dp),
                            "reason": "Per-line TTS chunks already mixed into master video (timeline.json preserved)",
                        })
                        dirs.remove(d)
                        continue

            # File-level debris checks (strictly skip protected source/timeline extensions)
            for fn in files:
                fp = cur_root / fn
                if fp.is_symlink() or fn.lower().endswith(PROTECTED_FILE_EXTS):
                    continue
                rel = str(fp.relative_to(root))
                if has_master and TEMP_MEDIA_RE.search(fn):
                    candidates.append({
                        "category": "temp_video_stream",
                        "path": str(fp),
                        "rel_path": rel,
                        "size_bytes": fp.stat().st_size,
                        "reason": "Silent/draft intermediate video stream",
                    })
                elif has_master and INTERMEDIATE_WAV_RE.match(fn):
                    candidates.append({
                        "category": "intermediate_master_wav",
                        "path": str(fp),
                        "rel_path": rel,
                        "size_bytes": fp.stat().st_size,
                        "reason": "Uncompressed intermediate mixdown already muxed into master video",
                    })

    total_bytes = sum(c["size_bytes"] for c in candidates)
    freed_bytes = 0
    removed_paths: list[str] = []

    if mode == "run":
        for item in candidates:
            target = Path(item["path"])
            if not target.exists():
                continue
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
            freed_bytes += item["size_bytes"]
            removed_paths.append(item["rel_path"])

    public_items = [
        {
            "category": c["category"],
            "rel_path": c["rel_path"],
            "size_bytes": c["size_bytes"],
            "reason": c["reason"],
        }
        for c in candidates
    ]

    return {
        "mode": mode,
        "project_dir": str(root),
        "min_age_minutes": min_age_minutes,
        "matched_count": len(public_items),
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 3),
        "freed_bytes": freed_bytes,
        "freed_mb": round(freed_bytes / (1024 * 1024), 3),
        "removed_paths": removed_paths,
        "skipped_active": skipped_active,
        "items": public_items,
        "protected_invariants": [
            "Source code (*.py, *.ts, *.tsx, *.js, *.html, *.css, *.json, *.md, *.srt)",
            "Final verified master videos (>=300KB non-temp *.mp4/*.mov)",
            "Cover art, assets/, models/, .git/, .agents/",
        ],
    }


# ---------------------------------------------------------------------------
# 5. Retro & Pre-Kickoff Strategy Advisor (Agent 07)
# ---------------------------------------------------------------------------

def _parse_float(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    is_pct = s.endswith("%")
    try:
        num = float(s.rstrip("%"))
        return num / 100.0 if is_pct else num
    except ValueError:
        return None


def _duration_bucket(sec: float | None) -> str:
    if sec is None:
        return "unspecified"
    if sec <= 45:
        return "<=45s"
    if sec <= 60:
        return "45-60s_sweet_spot"
    if sec <= 120:
        return "60-120s_mid"
    return ">120s_longform"


def advise_retro_and_kickoff(
    ledger_csv_path: str,
    channel: str = "default",
    mode: str = "kickoff",
    min_maturity_days: float = 3.0,
    wip_cap: int = 5,
) -> dict[str, Any]:
    """
    Analyze a CSV release ledger (columns: episode_id, channel, style, series, duration_s,
    outro_type, published_at, snapshot_at, views, ctr, completion_rate, bounce_2s, saves, follows)
    to either:
      - mode='kickoff': select optimal pre-production format attributes, enforce style deduplication
        against the last 3 episodes, check WIP cap, and pick the next single A/B variable;
      - mode='retro': run >=3-day matured post-publish review, surface high-completion/low-CTR
        thumbnail rework candidates, and attribute bottlenecks to Stages 01-05.
    """
    import csv
    import datetime as dt

    csv_file = Path(ledger_csv_path).expanduser().resolve()
    if not csv_file.is_file():
        raise FileNotFoundError(f"Release ledger CSV not found: {csv_file}")

    with csv_file.open("r", encoding="utf-8-sig", newline="") as f:
        raw_rows = list(csv.DictReader(f))

    chan_rows = [
        r for r in raw_rows
        if (not channel or channel == "all" or (r.get("channel") or "default") == channel)
    ]

    now = dt.datetime.now()
    matured: list[dict[str, Any]] = []
    maturing: list[str] = []
    unposted_ready: list[str] = []
    recent_episodes: list[dict[str, Any]] = []
    seen_ep: set[str] = set()

    for r in reversed(chan_rows):
        ep = (r.get("episode_id") or "").strip()
        if ep and ep not in seen_ep:
            seen_ep.add(ep)
            if len(recent_episodes) < 3:
                recent_episodes.append({
                    "episode_id": ep,
                    "style": (r.get("style") or "").strip(),
                    "series": (r.get("series") or "").strip(),
                    "duration_s": _parse_float(r.get("duration_s")),
                    "outro_type": (r.get("outro_type") or "").strip(),
                })

    for r in chan_rows:
        ep = (r.get("episode_id") or "").strip()
        pub_s = (r.get("published_at") or "").strip()
        snap_s = (r.get("snapshot_at") or "").strip()
        views = _parse_float(r.get("views"))
        if not pub_s:
            if ep and ep not in unposted_ready:
                unposted_ready.append(ep)
            continue
        try:
            pub_dt = dt.datetime.fromisoformat(pub_s[:16])
        except ValueError:
            continue
        try:
            snap_dt = dt.datetime.fromisoformat(snap_s[:16]) if snap_s else now
        except ValueError:
            snap_dt = now

        age_days = (snap_dt - pub_dt).total_seconds() / 86400.0
        if views is None or age_days < min_maturity_days:
            if ep:
                maturing.append(f"{ep} ({round(age_days, 1)}d)")
            continue

        dur = _parse_float(r.get("duration_s"))
        matured.append({
            "episode_id": ep,
            "style": (r.get("style") or "unspecified").strip() or "unspecified",
            "series": (r.get("series") or "unspecified").strip() or "unspecified",
            "duration_bucket": _duration_bucket(dur),
            "outro_type": (r.get("outro_type") or "unspecified").strip() or "unspecified",
            "views": views,
            "ctr": _parse_float(r.get("ctr")),
            "completion_rate": _parse_float(r.get("completion_rate")),
            "bounce_2s": _parse_float(r.get("bounce_2s")),
            "saves": _parse_float(r.get("saves")) or 0.0,
            "follows": _parse_float(r.get("follows")) or 0.0,
        })

    def _agg(field: str) -> list[dict[str, Any]]:
        buckets: dict[str, dict[str, Any]] = {}
        for item in matured:
            k = item[field]
            if k == "unspecified":
                continue
            b = buckets.setdefault(k, {"key": k, "episodes": set(), "rows": 0, "views": 0.0, "follows": 0.0, "ctrs": []})
            b["episodes"].add(item["episode_id"])
            b["rows"] += 1
            b["views"] += item["views"]
            b["follows"] += item["follows"]
            if item["ctr"] is not None:
                b["ctrs"].append(item["ctr"])
        ranked = []
        for b in buckets.values():
            vs = max(b["views"], 1.0)
            ranked.append({
                "key": b["key"],
                "n": len(b["episodes"]),
                "avg_views": round(b["views"] / b["rows"], 1),
                "avg_ctr_pct": round(sum(b["ctrs"]) / len(b["ctrs"]) * 100, 1) if b["ctrs"] else None,
                "follows_per_1k": round(b["follows"] / vs * 1000, 2),
                "episodes": sorted(b["episodes"]),
            })
        ranked.sort(key=lambda x: (-x["avg_views"], -x["follows_per_1k"]))
        return ranked

    styles_rank = _agg("style")
    dur_rank = _agg("duration_bucket")
    series_rank = _agg("series")
    outro_rank = _agg("outro_type")
    forbidden_styles = [x["style"] for x in recent_episodes[:2] if x.get("style")]

    if mode == "kickoff":
        dedup_styles = [g for g in styles_rank if g["key"] not in forbidden_styles]
        ab_candidates = [
            f"Complete 3rd sample for {dim_name}='{g['key']}' (current n=2, avg_views={g['avg_views']})"
            for dim_name, grp in (("style", styles_rank), ("series", series_rank), ("duration", dur_rank), ("outro", outro_rank))
            for g in grp
            if g["n"] == 2
        ]
        return {
            "mode": "kickoff",
            "channel": channel,
            "wip_gate": {
                "unposted_count": len(unposted_ready),
                "wip_cap": wip_cap,
                "over_cap": len(unposted_ready) > wip_cap,
                "unposted_episodes": unposted_ready,
            },
            "anti_homogenization": {
                "recent_3_episodes": recent_episodes,
                "forbidden_consecutive_styles": forbidden_styles,
            },
            "recommended_attributes": {
                "best_duration_bucket": dur_rank[0] if dur_rank else None,
                "recommended_styles_after_dedup": dedup_styles[:3],
                "top_series": series_rank[:3],
                "top_outro": outro_rank[0] if outro_rank else None,
            },
            "suggested_single_ab_variables": ab_candidates[:5] or ["Benchmark new high-contrast visual hook against channel baseline CTR (>=16%)"],
        }

    # mode == 'retro'
    rework_tickets: list[dict[str, Any]] = []
    stage_attributions: list[dict[str, Any]] = []
    for item in sorted(matured, key=lambda x: -x["views"]):
        if item["ctr"] is not None and item["ctr"] < 0.11 and (item["completion_rate"] or 0.0) >= 0.42:
            rework_tickets.append({
                "episode_id": item["episode_id"],
                "owner_agent": "agent-04-visual-cover",
                "reason": f"High completion ({round(item['completion_rate']*100,1)}%) but low CTR ({round(item['ctr']*100,1)}%) — prime thumbnail swap candidate",
            })
        if item["bounce_2s"] is not None and item["bounce_2s"] > 0.50:
            stage_attributions.append({
                "episode_id": item["episode_id"],
                "target_agent": "agent-02-script-hook",
                "issue": f"2s bounce rate {round(item['bounce_2s']*100,1)}% > 50% threshold — opening curiosity hook underperformed",
            })
        if item["views"] >= 1000 and (item["follows"] / item["views"] * 1000) < 1.5:
            stage_attributions.append({
                "episode_id": item["episode_id"],
                "target_agent": "agent-05-platform-copy",
                "issue": f"Views={int(item['views'])} but follows_per_1k={round(item['follows']/item['views']*1000,2)} — strengthen series follow CTA",
            })

    verified_laws: list[str] = []
    for dim_label, grp in (("style", styles_rank), ("duration_bucket", dur_rank), ("series", series_rank)):
        ok3 = [g for g in grp if g["n"] >= 3]
        if len(ok3) >= 2 and ok3[0]["avg_views"] >= ok3[1]["avg_views"] * 1.3:
            lead = round((ok3[0]["avg_views"] - ok3[1]["avg_views"]) / max(ok3[1]["avg_views"], 1.0) * 100)
            verified_laws.append(
                f"Verified ({dim_label}): '{ok3[0]['key']}' (n={ok3[0]['n']}, avg={ok3[0]['avg_views']}) outperforms '{ok3[1]['key']}' (+{lead}%)"
            )

    return {
        "mode": "retro",
        "channel": channel,
        "matured_count": len({x["episode_id"] for x in matured}),
        "maturing_excluded": sorted(set(maturing)),
        "verified_laws": verified_laws,
        "high_roi_thumbnail_reworks": rework_tickets,
        "stage_agent_attributions": stage_attributions,
    }
