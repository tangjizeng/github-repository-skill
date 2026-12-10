---
name: github-repository
description: Create and publish a local project as a new GitHub repository. Use when the user asks to initialize, create, upload, or push a project to GitHub, including organization-owned repositories.
---

# GitHub Repository

Create a new GitHub repository and optionally publish the current project. Use
`scripts/create_repo.py` for the workflow so repository checks stay consistent.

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

Resolve `gh` from `PATH` or `$HOME/.local/bin/gh`. If it is absent, run
`python3 scripts/install_gh.py`. The installer downloads the latest official GitHub
CLI release into `$HOME/.local/bin` and verifies its published SHA-256 checksum. If
GitHub CLI is not authenticated, run:

```bash
gh auth login --hostname github.com --git-protocol https --web
```

Do not ask the user to paste a token. Let browser or device authentication complete.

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
