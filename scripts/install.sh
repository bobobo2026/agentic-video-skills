#!/usr/bin/env bash
set -euo pipefail

# One-click installer for agentic-video-skills
# Usage:
#   bash scripts/install.sh /path/to/your-project
#   bash scripts/install.sh /path/to/your-project --with-claude-link

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SRC_SKILLS="${REPO_ROOT}/.agents/skills"

if [[ $# -lt 1 ]]; then
  echo "Usage: bash scripts/install.sh <target-project-dir> [--with-claude-link]"
  exit 1
fi

TARGET_DIR="$1"
WITH_CLAUDE_LINK=false
if [[ "${2:-}" == "--with-claude-link" ]]; then
  WITH_CLAUDE_LINK=true
fi

mkdir -p "${TARGET_DIR}/.agents/skills"
mkdir -p "${TARGET_DIR}/data"

echo "==> Installing all drop-in skills from ${SRC_SKILLS} into: ${TARGET_DIR}/.agents/skills/"
for skill_dir in "${SRC_SKILLS}"/*; do
  [[ -d "${skill_dir}" && -f "${skill_dir}/SKILL.md" ]] || continue
  name="$(basename "${skill_dir}")"
  mkdir -p "${TARGET_DIR}/.agents/skills/${name}"
  cp "${skill_dir}/SKILL.md" "${TARGET_DIR}/.agents/skills/${name}/SKILL.md"
  echo "  [OK] ${name}/SKILL.md"
done

if [[ "${WITH_CLAUDE_LINK}" == "true" ]]; then
  mkdir -p "${TARGET_DIR}/.claude/skills"
  for skill_dir in "${SRC_SKILLS}"/*; do
    [[ -d "${skill_dir}" && -f "${skill_dir}/SKILL.md" ]] || continue
    name="$(basename "${skill_dir}")"
    ln -sfn "../../.agents/skills/${name}" "${TARGET_DIR}/.claude/skills/${name}"
  done
  echo "==> Created .claude/skills/ symlinks for Claude Code compatibility."
fi

cat <<EOF

Installation complete!

Next step — add the zero-dependency MCP Server to your AI client config
(Claude Desktop / Claude Code .mcp.json / Cursor / Antigravity):

{
  "mcpServers": {
    "agentic-video-skills": {
      "command": "python3",
      "args": ["${REPO_ROOT}/mcp_server/server.py"]
    }
  }
}

Verify locally:
  python3 -m unittest discover -s "${REPO_ROOT}/tests" -v
EOF
