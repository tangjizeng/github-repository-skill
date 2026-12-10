$ErrorActionPreference = "Stop"

$Repository = "tangjizeng/github-repository-skill"
$Branch = "main"
$SkillName = "github-repository"
$CodexRoot = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME ".codex" }
$SkillsRoot = Join-Path $CodexRoot "skills"
$Destination = Join-Path $SkillsRoot $SkillName
$DownloadUrl = "https://codeload.github.com/$Repository/tar.gz/refs/heads/$Branch"

$TempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("github-repository-skill." + [guid]::NewGuid().ToString("N"))

try {
    New-Item -ItemType Directory -Path $TempRoot | Out-Null
    $Archive = Join-Path $TempRoot "repository.tar.gz"
    $DownloadRoot = Join-Path $TempRoot "download"
    New-Item -ItemType Directory -Path $DownloadRoot | Out-Null

    Write-Host "Downloading $Repository..."
    Invoke-WebRequest -UseBasicParsing -Uri $DownloadUrl -OutFile $Archive
    & tar -xzf $Archive -C $DownloadRoot --strip-components=1
    if ($LASTEXITCODE -ne 0) {
        throw "Could not extract the downloaded repository."
    }

    if (-not (Test-Path (Join-Path $DownloadRoot "SKILL.md"))) {
        throw "The downloaded repository does not contain SKILL.md."
    }

    New-Item -ItemType Directory -Path $SkillsRoot -Force | Out-Null
    $StagedSkill = Join-Path $SkillsRoot (".github-repository." + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $StagedSkill | Out-Null
    Copy-Item -LiteralPath (Join-Path $DownloadRoot "SKILL.md") -Destination (Join-Path $StagedSkill "SKILL.md")
    Copy-Item -LiteralPath (Join-Path $DownloadRoot "agents") -Destination $StagedSkill -Recurse
    Copy-Item -LiteralPath (Join-Path $DownloadRoot "scripts") -Destination $StagedSkill -Recurse

    if (Test-Path $Destination) {
        $Backup = "$Destination.backup.$(Get-Date -Format 'yyyyMMdd-HHmmss').$PID"
        Move-Item -LiteralPath $Destination -Destination $Backup
        Write-Host "Existing installation backed up to $Backup"
    }

    Move-Item -LiteralPath $StagedSkill -Destination $Destination
    Write-Host "Installed skill to $Destination"

    $Python = Get-Command python -ErrorAction SilentlyContinue
    if (-not $Python) {
        $Python = Get-Command python3 -ErrorAction SilentlyContinue
    }
    if (-not $Python) {
        throw "Python 3 is required to install GitHub CLI."
    }

    Write-Host "Checking GitHub CLI..."
    & $Python.Source (Join-Path $Destination "scripts\install_gh.py")
    if ($LASTEXITCODE -ne 0) {
        throw "GitHub CLI installation failed."
    }

    $GhCommand = Get-Command gh -ErrorAction SilentlyContinue
    $GhPath = if ($GhCommand) {
        $GhCommand.Source
    } else {
        Join-Path $HOME ".local\bin\gh.exe"
    }

    & $GhPath auth status --hostname github.com *> $null
    if ($LASTEXITCODE -eq 0) {
        $GhUser = & $GhPath api user --jq .login 2>$null
        Write-Host "GitHub CLI is authenticated$(if ($GhUser) { " as $GhUser" })."
        & $GhPath auth setup-git --hostname github.com
        if ($LASTEXITCODE -eq 0) {
            Write-Host "Git HTTPS authentication is configured."
        } else {
            Write-Warning "Could not configure Git HTTPS authentication."
        }
    } else {
        Write-Host ""
        Write-Host "GitHub login is still needed on this computer. Run these once:"
        Write-Host "  `"$GhPath`" auth login --hostname github.com --git-protocol https --web"
        Write-Host "  `"$GhPath`" auth setup-git --hostname github.com"
    }

    Write-Host ""
    Write-Host "Installation complete. If Codex does not discover the skill immediately, start a new conversation."
} finally {
    if (Test-Path $TempRoot) {
        Remove-Item -LiteralPath $TempRoot -Recurse -Force
    }
}
