---
name: github-repository
description: Install and configure Git and GitHub CLI, or create and publish a local project as a new GitHub repository. Use when a machine needs GitHub setup, or when the user asks to initialize, create, upload, or push a project to GitHub, including organization-owned repositories.
---

# GitHub Repository

Install the Git/GitHub toolchain, or create a new GitHub repository and publish the
current project.

## Install and configure the toolchain

Use `scripts/setup_github.py` when Git, GitHub CLI, PATH, authentication, or T3 project
creation is not ready. It is idempotent and supports macOS, Linux, and Windows.

```bash
python3 scripts/setup_github.py
python3 scripts/setup_github.py --check --json
python3 scripts/setup_github.py --login-web
```

The setup script:

- installs Git when missing, using the platform package manager;
- falls back to checksum-verified user-level PortableGit on Windows;
- installs the latest official GitHub CLI and verifies its published checksum;
- persists the user-level binary directory in PATH without replacing existing entries;
- sets `init.defaultBranch` to `main`;
- runs `gh auth setup-git` when already authenticated;
- verifies `git init` and reports the GitHub account.

Never paste a token into chat or logs. If login is needed, use the browser/device flow,
or reuse an existing authenticated credential through an encrypted or one-time local
channel. Do not ask for a long-lived token unless the user explicitly chooses that
method.

If T3 still reports that Git is missing after installation, current T3 processes may
hold the pre-install environment. Read
[references/t3-path-refresh.md](references/t3-path-refresh.md) before restarting T3.

## Create a repository

Use `scripts/create_repo.py` for repository checks and publishing.

## Infer the request

- Use the project directory from the request, or the current workspace.
- Use the directory name as the repository name unless the user supplies one.
- Use the authenticated GitHub account unless the user names an organization or owner.
- Use private visibility when the user does not specify it, and report that choice.
- Use the existing branch when the directory is already a Git repository. For a new
  repository, use `main` unless requested otherwise.
- Treat an explicit request to create the repository as authorization to create the
  remote repository and push when the user's words also ask to publish or upload the
  project. If they only ask for an empty remote, skip the local commit and push.
- Do not add a README, license, or `.gitignore` merely because a repository is being
  created. Add them only when requested or needed by the project.

Run the helper without `--yes` for a discussion or plan. Add `--yes` only when the
user has explicitly requested the repository creation.

```bash
python3 scripts/create_repo.py --path /path/to/project --name project-name --visibility private
python3 scripts/create_repo.py --path /path/to/project --name project-name --visibility private --yes
```

Use `--owner ORGANIZATION` for an organization and `--description TEXT` when a
description is available.

## Preflight

Run `python3 scripts/setup_github.py --check --json`. If it is not ready, run
`python3 scripts/setup_github.py`. If authentication is the only missing item, run the
script with `--login-web`.

Before publishing an existing project, inspect `git status`. The helper stages all
current changes for the initial or next commit, so leave out generated files and
obvious secrets such as `.env`, private keys, and credential files by updating
`.gitignore`. Do not use the helper if the user did not intend those local changes to
become part of the repository.

Never overwrite an existing Git remote. If the target repository already exists,
reuse it only when it is clearly the intended remote and the user asked to publish
there; otherwise report the conflict. Never delete or replace a GitHub repository to
resolve a name collision.

## Complete and report

After execution, verify the repository with `gh repo view OWNER/NAME` and report the
visibility, branch, and clickable GitHub URL. If repository creation succeeds but
the push fails, preserve the remote URL, diagnose authentication or branch issues,
and retry without recreating the repository.
