#!/usr/bin/env python3
"""Install and validate the Git and GitHub CLI toolchain."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Sequence


GITHUB_API = "https://api.github.com"
USER_AGENT = "codex-github-onboarding"
WINDOWS_SHA256 = "sha256sums.txt"


class SetupError(RuntimeError):
    pass


class Reporter:
    def __init__(self, json_output: bool) -> None:
        self.json_output = json_output
        self.actions: list[str] = []

    def info(self, message: str) -> None:
        print(message, file=sys.stderr if self.json_output else sys.stdout)

    def action(self, message: str) -> None:
        self.actions.append(message)
        self.info(message)


def run(
    command: Sequence[str | Path],
    *,
    capture: bool = True,
    timeout: int = 600,
) -> subprocess.CompletedProcess[str]:
    rendered = [str(part) for part in command]
    try:
        return subprocess.run(
            rendered,
            check=False,
            capture_output=capture,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        raise SetupError(f"command timed out after {timeout}s: {rendered[0]}") from error


def executable(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    suffix = ".exe" if platform.system() == "Windows" else ""
    local = Path.home() / ".local" / "bin" / f"{name}{suffix}"
    if local.is_file():
        return str(local)
    return None


def command_version(path: str, *args: str) -> str:
    result = run([path, *args], timeout=30)
    output = (result.stdout or result.stderr).strip().splitlines()
    return output[0] if output else "unknown"


def download(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        with destination.open("wb") as target:
            shutil.copyfileobj(response, target)


def github_json(path: str) -> dict[str, object]:
    request = urllib.request.Request(
        f"{GITHUB_API}{path}",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        value = json.load(response)
    if not isinstance(value, dict):
        raise SetupError(f"unexpected GitHub API response for {path}")
    return value


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def checksum_for(checksum_file: Path, filename: str) -> str:
    for line in checksum_file.read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1].lstrip("*") == filename:
            return fields[0]
    raise SetupError(f"checksum entry not found for {filename}")


def install_portable_git_windows(reporter: Reporter) -> str:
    release = github_json("/repos/git-for-windows/git/releases/latest")
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise SetupError("Git for Windows release did not include assets")
    asset_by_name = {
        str(asset.get("name")): asset
        for asset in assets
        if isinstance(asset, dict) and asset.get("name")
    }
    candidates = sorted(
        name
        for name in asset_by_name
        if re.fullmatch(r"PortableGit-.*-(?:64-bit|arm64)\.7z\.exe", name)
    )
    if not candidates:
        candidates = sorted(
            name
            for name in asset_by_name
            if re.fullmatch(r"PortableGit-.*-(?:64-bit|arm64)\.7z\.exe", name)
        )
    if not candidates:
        raise SetupError("no supported PortableGit Windows asset was found")
    machine = platform.machine().lower()
    preferred = "arm64" if machine in {"arm64", "aarch64"} else "64"
    archive_name = next(
        (name for name in candidates if f"-{preferred}-bit" in name),
        candidates[-1],
    )
    checksum_asset = asset_by_name.get(WINDOWS_SHA256)
    if not checksum_asset:
        raise SetupError(f"Git for Windows release did not include {WINDOWS_SHA256}")

    install_root = Path.home() / ".local" / "opt" / "git"
    with tempfile.TemporaryDirectory(prefix="git-windows-") as temporary:
        root = Path(temporary)
        archive = root / archive_name
        checksums = root / WINDOWS_SHA256
        reporter.action("Downloading official PortableGit for Windows")
        download(str(asset_by_name[archive_name]["browser_download_url"]), archive)
        download(str(checksum_asset["browser_download_url"]), checksums)
        expected = checksum_for(checksums, archive_name)
        if sha256(archive) != expected:
            raise SetupError("PortableGit archive checksum did not match")
        install_root.parent.mkdir(parents=True, exist_ok=True)
        result = run(
            [archive, "-y", f"-o{install_root}"],
            capture=False,
            timeout=600,
        )
        if result.returncode != 0:
            raise SetupError(f"PortableGit extraction failed ({result.returncode})")

    git_command = install_root / "cmd" / "git.exe"
    if not git_command.is_file():
        candidates = sorted(install_root.rglob("git.exe"))
        if len(candidates) != 1:
            raise SetupError("PortableGit did not produce a usable git.exe")
        git_command = candidates[0]
    return str(git_command.parent)


def install_git_linux(reporter: Reporter) -> None:
    managers: list[tuple[str, list[list[str]], bool]] = [
        (
            "apt-get",
            [
                ["apt-get", "update"],
                ["apt-get", "install", "-y", "git"],
            ],
            True,
        ),
        ("dnf", [["dnf", "install", "-y", "git"]], True),
        ("yum", [["yum", "install", "-y", "git"]], True),
        ("pacman", [["pacman", "-Sy", "--needed", "--noconfirm", "git"]], True),
        ("zypper", [["zypper", "--non-interactive", "install", "git"]], True),
        ("apk", [["apk", "add", "git"]], True),
    ]
    manager = next((item for item in managers if executable(item[0])), None)
    if not manager:
        raise SetupError(
            "Git is missing and no supported Linux package manager was found"
        )
    name, commands, needs_root = manager
    is_root = hasattr(os, "geteuid") and os.geteuid() == 0
    prefix: list[str] = []
    if needs_root and not is_root:
        sudo = executable("sudo")
        if not sudo:
            raise SetupError(f"Git installation with {name} requires root or sudo")
        check = run([sudo, "-n", "true"], timeout=30)
        if check.returncode != 0:
            raise SetupError(
                f"non-interactive sudo is unavailable; install Git with {name}"
            )
        prefix = [sudo]
    for command in commands:
        reporter.action(f"Installing Git with {name}")
        result = run([*prefix, *command], capture=False)
        if result.returncode != 0:
            raise SetupError(f"Git installation failed with {name}")


def install_git(reporter: Reporter) -> str:
    existing = executable("git")
    if existing:
        reporter.info(f"Git is already installed: {existing}")
        return existing

    system = platform.system()
    if system == "Windows":
        winget = executable("winget")
        if winget:
            reporter.action("Installing Git with winget")
            result = run(
                [
                    winget,
                    "install",
                    "--id",
                    "Git.Git",
                    "--exact",
                    "--source",
                    "winget",
                    "--accept-package-agreements",
                    "--accept-source-agreements",
                    "--silent",
                ],
                capture=False,
            )
            if result.returncode == 0:
                for candidate in (
                    Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
                    / "Git"
                    / "cmd"
                    / "git.exe",
                    Path(os.environ.get("LOCALAPPDATA", ""))
                    / "Programs"
                    / "Git"
                    / "cmd"
                    / "git.exe",
                ):
                    if candidate.is_file():
                        ensure_current_path(str(candidate.parent))
                        return str(candidate)
        local_bin = install_portable_git_windows(reporter)
        candidate = Path(local_bin) / "git.exe"
        if candidate.is_file():
            ensure_current_path(local_bin)
            return str(candidate)
        raise SetupError("Git was installed but git.exe could not be located")

    if system == "Darwin":
        brew = executable("brew")
        if brew:
            reporter.action("Installing Git with Homebrew")
            result = run([brew, "install", "git"], capture=False)
            if result.returncode != 0:
                raise SetupError("Homebrew could not install Git")
        else:
            raise SetupError(
                "Git is missing. Run `xcode-select --install`, then rerun this script."
            )
    elif system == "Linux":
        install_git_linux(reporter)
    else:
        raise SetupError(f"unsupported operating system: {system}")

    installed = executable("git")
    if not installed:
        raise SetupError("Git installation finished but git is still not discoverable")
    return installed


def ensure_current_path(directory: str) -> None:
    entries = os.environ.get("PATH", "").split(os.pathsep)
    normalized = {os.path.normcase(os.path.abspath(entry)) for entry in entries if entry}
    target = os.path.normcase(os.path.abspath(directory))
    if target not in normalized:
        os.environ["PATH"] = directory + os.pathsep + os.environ.get("PATH", "")


def ensure_windows_user_path(directory: str, reporter: Reporter) -> None:
    import winreg

    key_path = r"Environment"
    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        key_path,
        0,
        winreg.KEY_READ | winreg.KEY_WRITE,
    ) as key:
        try:
            current, value_type = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current, value_type = "", winreg.REG_EXPAND_SZ
        entries = [entry for entry in str(current).split(";") if entry]
        normalized = {
            os.path.normcase(os.path.expandvars(entry).rstrip("\\"))
            for entry in entries
        }
        target = os.path.normcase(os.path.abspath(directory).rstrip("\\"))
        if target not in normalized:
            entries.append(directory)
            winreg.SetValueEx(key, "Path", 0, value_type, ";".join(entries))
            reporter.action(f"Added {directory} to the persistent user PATH")
    ensure_current_path(directory)


def ensure_posix_path(directory: str, reporter: Reporter) -> None:
    home = str(Path.home())
    marker_start = "# >>> github-onboarding PATH >>>"
    marker_end = "# <<< github-onboarding PATH <<<"
    block = (
        f"{marker_start}\n"
        f'case ":$PATH:" in\n'
        f'  *":{directory}:"*) ;;\n'
        f'  *) export PATH="{directory}:$PATH" ;;\n'
        f"esac\n"
        f"{marker_end}\n"
    )
    profile_names = [".profile", ".bashrc"]
    if "zsh" in os.environ.get("SHELL", ""):
        profile_names.append(".zshrc")
    for name in profile_names:
        profile = Path(home) / name
        content = profile.read_text(encoding="utf-8") if profile.exists() else ""
        if marker_start in content:
            continue
        profile.parent.mkdir(parents=True, exist_ok=True)
        with profile.open("a", encoding="utf-8") as target:
            if content and not content.endswith("\n"):
                target.write("\n")
            target.write(block)
        reporter.action(f"Added {directory} to {profile}")
    ensure_current_path(directory)


def ensure_path(directory: str, reporter: Reporter) -> None:
    if platform.system() == "Windows":
        ensure_windows_user_path(directory, reporter)
    else:
        ensure_posix_path(directory, reporter)


def install_gh(reporter: Reporter) -> str:
    existing = executable("gh")
    if existing:
        reporter.info(f"GitHub CLI is already installed: {existing}")
        return existing
    installer = Path(__file__).with_name("install_gh.py")
    reporter.action("Installing the latest official GitHub CLI")
    result = run([sys.executable, installer], capture=False)
    if result.returncode != 0:
        raise SetupError("GitHub CLI installation failed")
    suffix = ".exe" if platform.system() == "Windows" else ""
    destination = Path.home() / ".local" / "bin" / f"gh{suffix}"
    ensure_path(str(destination.parent), reporter)
    if not destination.is_file():
        found = executable("gh")
        if not found:
            raise SetupError("GitHub CLI installation finished but gh was not found")
        return found
    return str(destination)


def configure_git(reporter: Reporter) -> None:
    git = executable("git")
    if not git:
        raise SetupError("Git is not available")
    result = run([git, "config", "--global", "init.defaultBranch", "main"], timeout=30)
    if result.returncode != 0:
        raise SetupError("could not set Git's default branch")
    reporter.action("Configured Git default branch as main")


def github_status(gh: str) -> tuple[bool, str | None]:
    result = run(
        [gh, "auth", "status", "--hostname", "github.com"],
        timeout=30,
    )
    if result.returncode != 0:
        return False, None
    user = run([gh, "api", "user", "--jq", ".login"], timeout=30)
    login = user.stdout.strip() if user.returncode == 0 else ""
    return True, login or None


def authenticate(
    gh: str,
    reporter: Reporter,
    login_web: bool,
    *,
    configure: bool,
) -> tuple[bool, str | None]:
    authenticated, login = github_status(gh)
    if not authenticated and login_web:
        reporter.action("Starting GitHub browser/device login")
        result = run(
            [gh, "auth", "login", "--hostname", "github.com", "--git-protocol", "https", "--web"],
            capture=False,
        )
        if result.returncode != 0:
            raise SetupError("GitHub browser/device login did not complete")
        authenticated, login = github_status(gh)
    if authenticated and configure:
        result = run(
            [gh, "auth", "setup-git", "--hostname", "github.com"],
            timeout=30,
        )
        if result.returncode != 0:
            raise SetupError("could not configure Git HTTPS credentials")
        reporter.action("Configured Git HTTPS authentication for github.com")
    return authenticated, login


def verify_git(git: str) -> dict[str, str]:
    version = command_version(git, "--version")
    with tempfile.TemporaryDirectory(prefix="github-onboarding-check-") as temporary:
        result = run([git, "init", "--quiet", temporary], timeout=30)
        if result.returncode != 0:
            raise SetupError("git init verification failed")
        inside = run(
            [git, "-C", temporary, "rev-parse", "--is-inside-work-tree"],
            timeout=30,
        )
        if inside.returncode != 0 or inside.stdout.strip() != "true":
            raise SetupError("git init did not produce a valid repository")
    return {"path": git, "version": version, "init": "ok"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Install Git and GitHub CLI, persist their user-level PATH, "
            "configure HTTPS authentication, and verify git init."
        )
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="only inspect status; do not install or change configuration",
    )
    parser.add_argument(
        "--login-web",
        action="store_true",
        help="start GitHub's browser/device login when not authenticated",
    )
    parser.add_argument("--json", action="store_true", help="emit a JSON summary")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    reporter = Reporter(args.json)
    try:
        git = executable("git")
        gh = executable("gh")
        if args.check:
            if not git:
                raise SetupError("Git is not installed")
            if not gh:
                raise SetupError("GitHub CLI is not installed")
        else:
            git = install_git(reporter)
            gh = install_gh(reporter)
            configure_git(reporter)

        authenticated, login = authenticate(
            gh,
            reporter,
            args.login_web and not args.check,
            configure=not args.check,
        )
        summary = {
            "ready": authenticated,
            "authenticated": authenticated,
            "account": login,
            "git": verify_git(git),
            "gh": {"path": gh, "version": command_version(gh, "--version")},
            "actions": reporter.actions,
        }
        if args.json:
            print(json.dumps(summary, indent=2, sort_keys=True))
        else:
            reporter.info("")
            reporter.info(f"Git: {summary['git']['version']} ({git})")
            reporter.info(f"GitHub CLI: {summary['gh']['version']} ({gh})")
            if authenticated:
                reporter.info(f"GitHub: authenticated as {login or 'unknown account'}")
                reporter.info("Verification: git init succeeded")
                reporter.info("GitHub toolchain is ready.")
            else:
                reporter.info("GitHub: login is still required")
                reporter.info(
                    "Run this script with --login-web and complete the browser/device flow."
                )
        return 0 if authenticated else 2
    except (SetupError, OSError, ValueError, KeyError) as error:
        if args.json:
            print(
                json.dumps(
                    {"ready": False, "error": str(error), "actions": reporter.actions},
                    indent=2,
                    sort_keys=True,
                )
            )
        else:
            print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
