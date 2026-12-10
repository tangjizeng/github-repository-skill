# GitHub Repository Skill

一个可直接安装的 Codex skill，用来把本地项目创建成 GitHub 仓库，并完成 Git
初始化、提交、remote 配置和推送。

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

安装完成后，如果当前 Codex 会话还没有识别这个 skill，新开一个会话即可。

## 登录 GitHub

skill 文件和脚本可以从公开仓库同步，但 GitHub 登录不会跟着账户自动出现在另一台
电脑上。每台电脑首次使用时需要登录一次：

```bash
~/.local/bin/gh auth login --hostname github.com --git-protocol https --web
~/.local/bin/gh auth setup-git --hostname github.com
```

如果 `gh` 已经在 `PATH` 中，也可以直接运行：

```bash
gh auth login --hostname github.com --git-protocol https --web
gh auth setup-git --hostname github.com
```

Windows 上官方 CLI 安装到 `$HOME\.local\bin\gh.exe`。

请使用浏览器或设备码登录，不要把 token 粘贴到对话里。登录信息保存在本机系统
凭据存储中，通常只需要做一次。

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
- 检查并安装官方 GitHub CLI。
- 检查 GitHub 登录状态，并给出一次性的浏览器登录命令。

安装脚本需要 `bash`、`python3`、`git`、`curl`、`tar` 和正常的网络访问。

## 目录结构

```text
github-repository-skill/
├── SKILL.md
├── agents/
│   └── openai.yaml
├── scripts/
│   ├── create_repo.py
│   └── install_gh.py
├── install.sh
├── install.ps1
└── README.md
```
