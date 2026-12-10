#!/usr/bin/env python3
"""Create a GitHub repository and optionally publish a local project."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


class CreateRepoError(RuntimeError):
    pass


def run(
    command: Sequence[str],
    *,
    cwd: Path | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        list(command),
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
    )
    if check and result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        rendered = shlex.join(command)
        raise CreateRepoError(f"command failed: {rendered}\n{detail}")
    return result


def git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return run(["git", "-C", str(root), *args], check=check)


def find_gh() -> str:
    gh = shutil.which("gh")
    if gh:
        return gh
    local_gh = Path.home() / ".local" / "bin" / "gh"
    if local_gh.is_file():
        return str(local_gh)
    installer = Path(__file__).with_name("install_gh.py")
    raise CreateRepoError(
        "GitHub CLI is not installed. Run "
        f"`python3 {installer}`, then retry."
    )


def normalize_name(value: str) -> str:
    value = value.strip().replace(" ", "-")
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", value)
    value = re.sub(r"-{2,}", "-", value).strip(".-")
    if not value:
        raise CreateRepoError("repository name is empty after normalization")
    if len(value) > 100:
        raise CreateRepoError("repository names must be 100 characters or fewer")
    return value


def project_root(path: Path) -> tuple[Path, bool]:
    candidate = path.expanduser().resolve()
    if not candidate.is_dir():
        raise CreateRepoError(f"project directory does not exist: {candidate}")
    result = run(
        ["git", "-C", str(candidate), "rev-parse", "--show-toplevel"],
        check=False,
    )
    if result.returncode == 0:
        return Path(result.stdout.strip()).resolve(), True
    return candidate, False


def config_value(root: Path, key: str) -> str | None:
    result = git(root, "config", "--get", key, check=False)
    value = result.stdout.strip()
    return value or None


def current_branch(root: Path) -> str | None:
    result = git(root, "branch", "--show-current", check=False)
    return result.stdout.strip() or None


def gh_auth_user(gh: str) -> dict[str, str | int]:
    auth = run([gh, "auth", "status"], check=False)
    if auth.returncode != 0:
        detail = auth.stderr.strip() or auth.stdout.strip()
        raise CreateRepoError(
            "GitHub CLI is not authenticated. Run "
            "`gh auth login --hostname github.com --git-protocol https --web`.\n"
            f"{detail}"
        )
    result = run(
        [gh, "api", "user", "--jq", "[.id, .login, .name] | @tsv"]
    )
    parts = result.stdout.rstrip("\n").split("\t")
    if len(parts) != 3 or not parts[0] or not parts[1]:
        raise CreateRepoError("could not read the authenticated GitHub account")
    user_id, login, name = parts
    if not user_id.isdigit():
        raise CreateRepoError("GitHub returned an invalid account ID")
    return {"id": int(user_id), "login": login, "name": name}


def repo_exists(gh: str, full_name: str) -> bool:
    result = run(
        [gh, "repo", "view", full_name, "--json", "name"],
        check=False,
    )
    return result.returncode == 0


def validate_owner(owner: str) -> str:
    owner = owner.strip()
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", owner):
        raise CreateRepoError(
            f"invalid GitHub owner {owner!r}; expected a user or organization login"
        )
    return owner


def sensitive_untracked_files(root: Path) -> list[str]:
    untracked_result = git(
        root,
        "ls-files",
        "--others",
        "--exclude-standard",
        "-z",
    )
    changed_result = git(root, "diff", "--name-only", "-z")
    staged_result = git(root, "diff", "--cached", "--name-only", "-z")
    names = {
        name
        for result in (untracked_result, changed_result, staged_result)
        for name in result.stdout.split("\0")
        if name
    }
    blocked: list[str] = []
    for name in names:
        basename = Path(name).name.lower()
        if basename.startswith(".env.") and basename.endswith(
            (".example", ".sample", ".template")
        ):
            continue
        if (
            basename == ".env"
            or basename.startswith(".env.")
            or basename in {
                "credentials.json",
                "secrets.json",
                "id_rsa",
                "id_dsa",
                "id_ecdsa",
                "id_ed25519",
                ".npmrc",
                ".pypirc",
            }
            or basename.endswith(
                (".pem", ".key", ".p12", ".pfx", ".jks", ".keystore")
            )
        ):
            blocked.append(name)
    return sorted(blocked)


@dataclass
class RepoSetup:
    gh: str
    root: Path
    tracked_git_repo: bool
    owner: str
    repository: str
    visibility: str
    branch: str
    remote: str
    description: str | None
    commit_message: str
    gh_user: dict[str, str | int]
    git_name: str | None
    git_email: str | None
    allow_sensitive_files: bool

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.repository}"

    @property
    def visibility_flag(self) -> str:
        return f"--{self.visibility}"


def prepare(args: argparse.Namespace) -> RepoSetup:
    root, tracked_git_repo = project_root(args.path)
    gh = find_gh()
    user = gh_auth_user(gh)
    owner = validate_owner(args.owner or str(user["login"]))
    repository = normalize_name(args.name or root.name)
    if repo_exists(gh, f"{owner}/{repository}"):
        raise CreateRepoError(
            f"repository {owner}/{repository} already exists; nothing was changed"
        )
    if tracked_git_repo:
        remotes = git(root, "remote").stdout.splitlines()
        if remotes:
            details = git(root, "remote", "-v").stdout.strip()
            raise CreateRepoError(
                "the project already has a Git remote, so the helper will not "
                "overwrite it. Inspect it with `git remote -v`:\n"
                f"{details}"
            )
    branch = current_branch(root) if tracked_git_repo else None
    branch = args.branch if not branch else branch
    return RepoSetup(
        gh=gh,
        root=root,
        tracked_git_repo=tracked_git_repo,
        owner=owner,
        repository=repository,
        visibility=args.visibility,
        branch=branch,
        remote=args.remote,
        description=args.description,
        commit_message=args.commit_message,
        gh_user=user,
        git_name=args.git_name,
        git_email=args.git_email,
        allow_sensitive_files=args.allow_sensitive_files,
    )


def print_plan(setup: RepoSetup) -> None:
    description = (
        f" with description {setup.description!r}" if setup.description else ""
    )
    if setup.tracked_git_repo:
        git_line = f"Use the existing Git repository at {setup.root}"
    else:
        git_line = f"Initialize {setup.root} with branch {setup.branch}"
    print(f"Repository: {setup.full_name} ({setup.visibility}{description})")
    print(git_line)
    print(f"Configure remote {setup.remote!r} and push branch {setup.branch!r}")
    print("Run again with --yes to apply these changes.")


def ensure_identity(setup: RepoSetup) -> None:
    if config_value(setup.root, "user.name") is None:
        name = setup.git_name or str(setup.gh_user["name"] or setup.gh_user["login"])
        git(setup.root, "config", "--local", "user.name", name)
    if config_value(setup.root, "user.email") is None:
        fallback = (
            f"{setup.gh_user['id']}+{setup.gh_user['login']}"
            "@users.noreply.github.com"
        )
        email = setup.git_email or fallback
        git(setup.root, "config", "--local", "user.email", email)


def has_head_commit(root: Path) -> bool:
    result = git(root, "rev-parse", "--verify", "HEAD", check=False)
    return result.returncode == 0


def commit_local_changes(setup: RepoSetup) -> bool:
    status = git(setup.root, "status", "--porcelain", "-uall").stdout
    if not status:
        return False
    blocked = sensitive_untracked_files(setup.root)
    if blocked and not setup.allow_sensitive_files:
        rendered = "\n".join(f"  {name}" for name in blocked)
        raise CreateRepoError(
            "refusing to commit files that commonly contain credentials:\n"
            f"{rendered}\n"
            "Remove them from the project or add them to .gitignore. Use "
            "`--allow-sensitive-files` only when their inclusion is intentional."
        )
    ensure_identity(setup)
    git(setup.root, "add", "--all")
    staged = git(setup.root, "diff", "--cached", "--quiet", check=False)
    if staged.returncode == 0:
        return False
    git(setup.root, "commit", "-m", setup.commit_message)
    return True


def repository_clone_url(setup: RepoSetup) -> str:
    result = run(
        [
            setup.gh,
            "repo",
            "view",
            setup.full_name,
            "--json",
            "url,sshUrl",
        ]
    )
    data = json.loads(result.stdout)
    protocol = run(
        [setup.gh, "config", "get", "git_protocol"],
        check=False,
    ).stdout.strip()
    if protocol == "ssh" and data.get("sshUrl"):
        return str(data["sshUrl"])
    return str(data["url"])


def create_and_push(setup: RepoSetup) -> dict[str, object]:
    if not setup.tracked_git_repo:
        git(setup.root, "init", "-b", setup.branch)
    else:
        actual_branch = current_branch(setup.root)
        if not actual_branch:
            if has_head_commit(setup.root):
                raise CreateRepoError("the project is in detached HEAD state")
            git(setup.root, "symbolic-ref", "HEAD", f"refs/heads/{setup.branch}")
            actual_branch = setup.branch
        setup.branch = actual_branch

    committed = commit_local_changes(setup)
    create_command = [
        setup.gh,
        "repo",
        "create",
        setup.full_name,
        setup.visibility_flag,
    ]
    if setup.description:
        create_command.extend(["--description", setup.description])
    run(create_command)

    clone_url = repository_clone_url(setup)
    git(setup.root, "remote", "add", setup.remote, clone_url)
    pushed = has_head_commit(setup.root)
    if pushed:
        git(setup.root, "push", "--set-upstream", setup.remote, setup.branch)

    verify = run(
        [
            setup.gh,
            "repo",
            "view",
            setup.full_name,
            "--json",
            "url,visibility,defaultBranchRef,isPrivate",
        ]
    )
    details = json.loads(verify.stdout)
    details["localPath"] = str(setup.root)
    details["branch"] = setup.branch
    details["committedLocalChanges"] = committed
    details["pushed"] = pushed
    return details


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Create a new GitHub repository, initialize Git when needed, commit "
            "the local project, add the remote, and push."
        )
    )
    parser.add_argument(
        "--path",
        type=Path,
        default=Path.cwd(),
        help="project directory (default: current directory)",
    )
    parser.add_argument("--name", help="repository name (default: directory name)")
    parser.add_argument("--owner", help="GitHub owner or organization")
    parser.add_argument(
        "--visibility",
        choices=("private", "public"),
        default="private",
        help="repository visibility (default: private)",
    )
    parser.add_argument("--description", help="GitHub repository description")
    parser.add_argument(
        "--branch",
        default="main",
        help="initial branch for a new Git repository (default: main)",
    )
    parser.add_argument(
        "--remote",
        default="origin",
        help="remote name (default: origin)",
    )
    parser.add_argument(
        "--commit-message",
        default="Initial commit",
        help="message used when local changes are committed",
    )
    parser.add_argument("--git-name", help="local Git author name if none is configured")
    parser.add_argument("--git-email", help="local Git author email if none is configured")
    parser.add_argument(
        "--allow-sensitive-files",
        action="store_true",
        help="allow committing files commonly used for credentials",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="apply the changes; without this flag, print the plan only",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        setup = prepare(args)
        print_plan(setup)
        if not args.yes:
            return 0
        details = create_and_push(setup)
        print(json.dumps(details, indent=2, sort_keys=True))
        return 0
    except CreateRepoError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
