#!/usr/bin/env python3
"""Install the latest official GitHub CLI binary into ~/.local/bin."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path


RELEASE_API = "https://api.github.com/repos/cli/cli/releases/latest"


class InstallError(RuntimeError):
    pass


def release_data() -> dict[str, object]:
    request = urllib.request.Request(
        RELEASE_API,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "codex-gh-installer"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def asset_platform() -> tuple[str, str]:
    system = platform.system()
    machine = platform.machine().lower()
    if machine in {"x86_64", "amd64"}:
        arch = "amd64"
    elif machine in {"arm64", "aarch64"}:
        arch = "arm64"
    else:
        raise InstallError(f"unsupported architecture: {platform.machine()}")
    if system == "Darwin":
        return "macOS", arch
    if system == "Linux":
        return "linux", arch
    if system == "Windows":
        return "windows", arch
    raise InstallError(f"unsupported operating system: {system}")


def find_asset(
    assets: list[dict[str, object]],
    name: str,
) -> dict[str, object]:
    for asset in assets:
        if asset.get("name") == name:
            return asset
    raise InstallError(f"release asset not found: {name}")


def download(url: str, destination: Path) -> None:
    curl = shutil.which("curl")
    if not curl:
        urllib.request.urlretrieve(url, destination)
        return
    result = subprocess.run(
        [
            curl,
            "-4",
            "--http1.1",
            "-fL",
            "--connect-timeout",
            "15",
            "--retry",
            "3",
            "--retry-delay",
            "1",
            url,
            "-o",
            str(destination),
        ],
        check=False,
    )
    if result.returncode != 0:
        raise InstallError(f"download failed: {url}")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_checksum(
    archive: Path,
    checksum_file: Path,
    archive_name: str,
) -> None:
    expected = None
    for line in checksum_file.read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1].lstrip("*") == archive_name:
            expected = fields[0]
            break
    if not expected:
        raise InstallError(f"checksum entry not found for {archive_name}")
    actual = sha256(archive)
    if actual != expected:
        raise InstallError("GitHub CLI archive checksum did not match")


def extract_binary(
    archive: Path,
    destination: Path,
    version: str,
    os_name: str,
    arch: str,
) -> None:
    with tempfile.TemporaryDirectory(prefix="gh-extract-") as temporary:
        root = Path(temporary)
        if archive.suffix == ".zip":
            with zipfile.ZipFile(archive) as package:
                package.extractall(root)
        else:
            with tarfile.open(archive, "r:gz") as package:
                package.extractall(root)
        folder = f"gh_{version}_{os_name}_{arch}"
        binary_name = "gh.exe" if os_name == "windows" else "gh"
        binary = root / folder / "bin" / binary_name
        if not binary.is_file():
            candidates = sorted(path for path in root.rglob(binary_name) if path.is_file())
            if len(candidates) != 1:
                raise InstallError(
                    f"the downloaded archive did not contain exactly one {binary_name}"
                )
            binary = candidates[0]
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(binary, destination)
        destination.chmod(0o755)


def main() -> int:
    existing = shutil.which("gh")
    binary_name = "gh.exe" if platform.system() == "Windows" else "gh"
    local_binary = Path.home() / ".local" / "bin" / binary_name
    if existing:
        print(f"GitHub CLI is already installed: {existing}")
        return 0
    if local_binary.is_file():
        print(f"GitHub CLI is already installed: {local_binary}")
        return 0

    try:
        os_name, arch = asset_platform()
        release = release_data()
        version = str(release["tag_name"]).removeprefix("v")
        assets = release.get("assets")
        if not isinstance(assets, list):
            raise InstallError("GitHub release response did not include assets")
        extension = "zip" if os_name in {"macOS", "windows"} else "tar.gz"
        archive_name = f"gh_{version}_{os_name}_{arch}.{extension}"
        archive_asset = find_asset(assets, archive_name)
        checksum_asset = find_asset(assets, f"gh_{version}_checksums.txt")
        with tempfile.TemporaryDirectory(prefix="gh-install-") as temporary:
            root = Path(temporary)
            archive = root / archive_name
            checksum_file = root / "checksums.txt"
            download(str(archive_asset["browser_download_url"]), archive)
            download(str(checksum_asset["browser_download_url"]), checksum_file)
            verify_checksum(archive, checksum_file, archive_name)
            extract_binary(
                archive,
                local_binary,
                version,
                os_name,
                arch,
            )
        result = subprocess.run(
            [str(local_binary), "--version"],
            check=True,
            capture_output=True,
            text=True,
        )
        print(result.stdout.splitlines()[0])
        print(f"Installed to {local_binary}")
        path_entries = {
            os.path.normcase(os.path.abspath(entry))
            for entry in os.environ.get("PATH", "").split(os.pathsep)
            if entry
        }
        local_dir = os.path.normcase(os.path.abspath(local_binary.parent))
        if local_dir not in path_entries:
            print(f"Add {local_binary.parent} to PATH if it is not already managed.")
        return 0
    except (InstallError, OSError, KeyError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
