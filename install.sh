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

download_file() {
  local url="$1"
  local destination="$2"
  local curl_bin=""
  curl_bin="$(command -v curl 2>/dev/null || true)"
  if [[ -z "$curl_bin" && -x /usr/bin/curl ]]; then
    curl_bin=/usr/bin/curl
  fi
  if [[ -n "$curl_bin" ]]; then
    "$curl_bin" -4 --http1.1 -fsSL --connect-timeout 15 --retry 3 \
      "$url" -o "$destination"
    return
  fi
  python3 - "$url" "$destination" <<'PY'
import shutil
import sys
import urllib.request

url, destination = sys.argv[1:]
request = urllib.request.Request(
    url,
    headers={"User-Agent": "codex-github-onboarding"},
)
with urllib.request.urlopen(request, timeout=60) as response:
    with open(destination, "wb") as target:
        shutil.copyfileobj(response, target)
PY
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
  mkdir -p "$TEMP_ROOT/download"
  log "Downloading $REPOSITORY..."
  download_file "$DOWNLOAD_URL" "$TEMP_ROOT/repository.tar.gz"
  tar -xzf "$TEMP_ROOT/repository.tar.gz" \
    -C "$TEMP_ROOT/download" --strip-components=1
  SOURCE_DIR="$TEMP_ROOT/download"
fi

[[ -f "$SOURCE_DIR/SKILL.md" ]] || fail "downloaded archive does not contain SKILL.md"
[[ -d "$SOURCE_DIR/scripts" ]] || fail "downloaded archive does not contain scripts/"

mkdir -p "$SKILLS_ROOT"
STAGED_SKILL="$(mktemp -d "$SKILLS_ROOT/.github-repository.XXXXXX")"
trap 'rm -rf "$TEMP_ROOT" "$STAGED_SKILL"' EXIT

tar -C "$SOURCE_DIR" -cf - SKILL.md agents scripts references \
  | tar -C "$STAGED_SKILL" -xf -
chmod 755 \
  "$STAGED_SKILL/scripts/setup_github.py" \
  "$STAGED_SKILL/scripts/install_gh.py" \
  "$STAGED_SKILL/scripts/create_repo.py"

BACKUP=""
if [[ -e "$DESTINATION" ]]; then
  BACKUP="${DESTINATION}.backup.$(date '+%Y%m%d-%H%M%S').$$"
  mv "$DESTINATION" "$BACKUP"
  log "Existing installation backed up to $BACKUP"
fi

mv "$STAGED_SKILL" "$DESTINATION"
log "Installed skill to $DESTINATION"

log "Checking Git and GitHub CLI..."
set +e
python3 "$DESTINATION/scripts/setup_github.py"
SETUP_STATUS=$?
set -e

if [[ "$SETUP_STATUS" -eq 2 ]]; then
  log ""
  log "GitHub login is still needed on this computer. Run these once:"
  log "  python3 \"$DESTINATION/scripts/setup_github.py\" --login-web"
elif [[ "$SETUP_STATUS" -ne 0 ]]; then
  fail "Git/GitHub setup failed"
fi

log ""
log "Installation complete. If Codex does not discover the skill immediately, start a new conversation."
