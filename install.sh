#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/hrantm400/nanovideobananoskill.git"
SKILL_DIR="${HOME}/.gemini/config/skills/nanovideobananoskill"

echo "==> Checking prerequisites..."
command -v python3 >/dev/null 2>&1 || { echo "Error: python3 is required."; exit 1; }
command -v git >/dev/null 2>&1 || { echo "Error: git is required."; exit 1; }
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  echo "Warning: ffmpeg/ffprobe not found on PATH. Install ffmpeg before rendering MP4s."
fi

mkdir -p "$(dirname "${SKILL_DIR}")"
if [ -d "${SKILL_DIR}/.git" ]; then
  echo "==> Updating existing skill at ${SKILL_DIR}..."
  git -C "${SKILL_DIR}" pull --ff-only
elif [ -e "${SKILL_DIR}" ]; then
  echo "==> Existing installation detected at ${SKILL_DIR} (skipping clone)."
else
  echo "==> Cloning ${REPO_URL} -> ${SKILL_DIR}..."
  git clone "${REPO_URL}" "${SKILL_DIR}"
fi

echo "==> Installing Python requirements..."
python3 -m pip install --user -r "${SKILL_DIR}/requirements.txt" || \
  python3 -m pip install --user --break-system-packages -r "${SKILL_DIR}/requirements.txt"

echo "==> Done! Skill installed to ${SKILL_DIR}"
echo "    Launch Studio UI: python3 \"${SKILL_DIR}/scripts/studio_ui.py\" --project <dir> --port 8765"
