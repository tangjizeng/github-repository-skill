#!/usr/bin/env bash
set -euo pipefail

REPOSITORY="tangjizeng/github-repository-skill"
BRANCH="main"
SKILL_NAME="github-repository"
CODEX_ROOT="${CODEX_HOME:-$HOME/.codex}"
SKILLS_ROOT="$CODEX_ROOT/skills"
DESTINATION="$SKILLS_ROOT/$SKILL_NAME"
DOWNLOAD_URL="https://codeload.github.com/$REPOSITORY/tar.gz/refs/heads/$BRANCH"

log() {
  printf '%s\n' "$*"
}

fail() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

command -v python3 >/dev/null 2>&1 || fail "python3 is required"
command -v tar >/dev/null 2>&1 || fail "tar is required"

SOURCE_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
  SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
  if [[ -f "$SCRIPT_DIR/SKILL.md" ]]; then
    SOURCE_DIR="$SCRIPT_DIR"
  fi
fi

TEMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/github-repository-skill.XXXXXX")"
trap 'rm -rf "$TEMP_ROOT"' EXIT

if [[ -z "$SOURCE_DIR" ]]; then
  command -v curl >/dev/null 2>&1 || fail "curl is required for remote installation"
  mkdir -p "$TEMP_ROOT/download"
  log "Downloading $REPOSITORY..."
  curl -4 --http1.1 -fsSL --connect-timeout 15 --retry 3 \
    "$DOWNLOAD_URL" -o "$TEMP_ROOT/repository.tar.gz"
  tar -xzf "$TEMP_ROOT/repository.tar.gz" \
    -C "$TEMP_ROOT/download" --strip-components=1
  SOURCE_DIR="$TEMP_ROOT/download"
fi

[[ -f "$SOURCE_DIR/SKILL.md" ]] || fail "downloaded archive does not contain SKILL.md"
[[ -d "$SOURCE_DIR/scripts" ]] || fail "downloaded archive does not contain scripts/"

mkdir -p "$SKILLS_ROOT"
STAGED_SKILL="$(mktemp -d "$SKILLS_ROOT/.github-repository.XXXXXX")"
trap 'rm -rf "$TEMP_ROOT" "$STAGED_SKILL"' EXIT

tar -C "$SOURCE_DIR" -cf - SKILL.md agents scripts \
  | tar -C "$STAGED_SKILL" -xf -
chmod 755 "$STAGED_SKILL/scripts/install_gh.py" "$STAGED_SKILL/scripts/create_repo.py"

BACKUP=""
if [[ -e "$DESTINATION" ]]; then
  BACKUP="${DESTINATION}.backup.$(date '+%Y%m%d-%H%M%S').$$"
  mv "$DESTINATION" "$BACKUP"
  log "Existing installation backed up to $BACKUP"
fi

mv "$STAGED_SKILL" "$DESTINATION"
log "Installed skill to $DESTINATION"

log "Checking GitHub CLI..."
python3 "$DESTINATION/scripts/install_gh.py"

GH_BIN="$(command -v gh 2>/dev/null || true)"
if [[ -z "$GH_BIN" && -x "$HOME/.local/bin/gh" ]]; then
  GH_BIN="$HOME/.local/bin/gh"
fi

if [[ -n "$GH_BIN" ]] && "$GH_BIN" auth status --hostname github.com >/dev/null 2>&1; then
  GH_USER="$("$GH_BIN" api user --jq .login 2>/dev/null || true)"
  log "GitHub CLI is authenticated${GH_USER:+ as $GH_USER}."
  if "$GH_BIN" auth setup-git --hostname github.com >/dev/null 2>&1; then
    log "Git HTTPS authentication is configured."
  else
    log "Warning: could not configure Git HTTPS authentication."
  fi
else
  log ""
  log "GitHub login is still needed on this computer. Run these once:"
  log "  ${GH_BIN:-$HOME/.local/bin/gh} auth login --hostname github.com --git-protocol https --web"
  log "  ${GH_BIN:-$HOME/.local/bin/gh} auth setup-git --hostname github.com"
fi

log ""
log "Installation complete. If Codex does not discover the skill immediately, start a new conversation."
