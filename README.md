# GitHub Repository Skill

一个可直接安装的 Codex skill，用来从零安装和配置 Git、GitHub CLI 与登录环境，
也可以把本地项目创建成 GitHub 仓库，并完成 Git 初始化、提交、remote 配置和推送。

它支持公开或私有仓库、个人账户或组织账户，并会在提交前检查常见凭据文件，避免
误传 `.env`、私钥等内容。

## 一键安装

macOS 或 Linux 在另一台电脑上运行：

```bash
curl -fsSL https://raw.githubusercontent.com/tangjizeng/github-repository-skill/main/install.sh | bash
```

Windows PowerShell 运行：

```powershell
irm https://raw.githubusercontent.com/tangjizeng/github-repository-skill/main/install.ps1 | iex
```

安装脚本会把 skill 放到：

```text
${CODEX_HOME:-$HOME/.codex}/skills/github-repository
```

如果该目录已经存在，旧版本会保留为带时间戳的备份，不会直接删除。

安装脚本会自动完成 Git/GitHub CLI 安装、PATH 持久化、默认分支和登录状态检查。
如果当前 Codex 会话还没有识别这个 skill，新开一个会话即可。

## 登录 GitHub

如果安装后还没有登录，可让安装脚本启动 GitHub 浏览器/设备码流程：

```bash
python3 "${CODEX_HOME:-$HOME/.codex}/skills/github-repository/scripts/setup_github.py" --login-web
```

Windows PowerShell：

```powershell
python "$HOME\.codex\skills\github-repository\scripts\setup_github.py" --login-web
```

请使用浏览器或设备码登录，不要把 token 粘贴到对话里。登录信息保存在本机系统
凭据存储中，通常只需要做一次。

## 检查安装

```bash
python3 "${CODEX_HOME:-$HOME/.codex}/skills/github-repository/scripts/setup_github.py" --check --json
```

检查结果包含 Git 路径和版本、GitHub CLI 路径和版本、当前登录账户以及
`git init` 验证结果。

## 使用

在 Codex 中打开要发布的项目，然后用自然语言提出请求，例如：

> 把这个项目创建成 GitHub 私有仓库并推送。

> 把这个项目创建成公开仓库，仓库名改成 `my-project`。

> 把这个项目发布到我的 GitHub 组织。

skill 会根据当前登录账户创建仓库。用户没有指定可见性时默认创建私有仓库；明确
说了“公开”才会创建公开仓库。

也可以直接运行底层脚本：

```bash
python3 "${CODEX_HOME:-$HOME/.codex}/skills/github-repository/scripts/create_repo.py" \
  --path /path/to/project \
  --name my-project \
  --visibility public \
  --description "Project description" \
  --yes
```

去掉 `--yes` 可以先查看执行计划，不会创建仓库或推送代码。

## 安装脚本做了什么

- 从公开仓库下载或复制 skill 文件。
- 安全替换已有安装，并保留备份。
- 安装 Git：Linux 使用系统包管理器，macOS 使用现有 Git 或 Homebrew，Windows
  优先 `winget`，失败时使用官方校验和验证过的用户级 PortableGit。
- 检查并安装官方 GitHub CLI。
- 把用户级工具目录持久加入 PATH，并刷新当前进程的 PATH。
- 设置 Git 默认分支为 `main`，配置 GitHub HTTPS 凭据，并验证 `git init`。
- 检查 GitHub 登录状态；未登录时给出浏览器/设备码登录命令。

安装脚本需要 `bash` 或 PowerShell、Python 3、`tar`（远程安装时）和正常网络访问。
优先使用 `curl` 下载；`curl` 不在 PATH 时会自动回退到 Python。Git 本身并不需要
预先安装。

## 目录结构

```text
github-repository-skill/
├── SKILL.md
├── agents/
│   └── openai.yaml
├── scripts/
│   ├── create_repo.py
│   ├── install_gh.py
│   └── setup_github.py
├── references/
│   └── t3-path-refresh.md
├── install.sh
├── install.ps1
└── README.md
```
