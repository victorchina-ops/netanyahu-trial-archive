<#
.SYNOPSIS
    Publishes the static archive site to GitHub (main branch + GitHub Pages)
    and uploads all 784 official PDFs into 6 GitHub Releases.

.PARAMETER Repo
    Target GitHub repository in owner/name format, e.g. "victorchina-ops/netanyahu-trial-archive".

.PARAMETER Branch
    Git branch to push (default: main).

.PARAMETER SkipReleases
    Push the website only without creating/uploading GitHub Releases.
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$Repo,

    [string]$Branch = "main",

    [switch]$SkipReleases
)

# Use Continue so native git/gh stderr status lines do not raise NativeCommandError in PowerShell 5.1;
# every critical command checks $LASTEXITCODE explicitly.
$ErrorActionPreference = "Continue"
$Root = "d:\netanyahu_trails"
Set-Location $Root

Write-Host "=== 1. Pre-flight tool checks ===" -ForegroundColor Cyan
foreach ($tool in @("git", "gh", "python")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "Required CLI '$tool' was not found on PATH."
    }
}

gh auth status | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "GitHub CLI is not authenticated. Run 'gh auth login' first."
}

if ($Repo -notmatch "^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$") {
    throw "Invalid -Repo format '$Repo'. Expected 'owner/repo-name'."
}

Write-Host "=== 2. Updating site/js/config.js with target repo '$Repo' ===" -ForegroundColor Cyan
$configPath = Join-Path $Root "site\js\config.js"
$configContent = Get-Content -Path $configPath -Raw -Encoding UTF8
$updatedConfig = [regex]::Replace(
    $configContent,
    'githubRepo:\s*"[^"]*"',
    "githubRepo: `"$Repo`""
)
Set-Content -Path $configPath -Value $updatedConfig -Encoding UTF8 -NoNewline

Write-Host "=== 3. Verifying deliverables & staged manifests ===" -ForegroundColor Cyan
python (Join-Path $Root "scripts\verify_final_deliverables.py")
if ($LASTEXITCODE -ne 0) { throw "verify_final_deliverables.py failed." }

$manifestPath = Join-Path $Root "releases_staging\releases_manifest.json"
if (-not (Test-Path $manifestPath)) {
    python (Join-Path $Root "scripts\prepare_releases.py")
    if ($LASTEXITCODE -ne 0) { throw "prepare_releases.py failed." }
}

Write-Host "=== 4. Initializing Git and pushing site (~192 MB) to GitHub ===" -ForegroundColor Cyan
if (-not (Test-Path (Join-Path $Root ".git"))) {
    git init
    if ($LASTEXITCODE -ne 0) { throw "git init failed." }
}
git config http.postBuffer 524288000
if ($LASTEXITCODE -ne 0) { throw "git config http.postBuffer failed." }

git branch -M $Branch
if ($LASTEXITCODE -ne 0) { throw "git branch failed." }

$existingOrigin = git remote get-url origin 2>$null
if ($LASTEXITCODE -ne 0 -or -not $existingOrigin) {
    gh repo view $Repo 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Creating public GitHub repository '$Repo'..." -ForegroundColor Yellow
        gh repo create $Repo --public --source . --remote origin
        if ($LASTEXITCODE -ne 0) { throw "gh repo create failed." }
    } else {
        git remote add origin "https://github.com/$Repo.git"
        if ($LASTEXITCODE -ne 0) { throw "git remote add failed." }
    }
} else {
    git remote set-url origin "https://github.com/$Repo.git"
    if ($LASTEXITCODE -ne 0) { throw "git remote set-url failed." }
}

git add .
if ($LASTEXITCODE -ne 0) { throw "git add failed." }

$pending = git status --porcelain
if ($pending) {
    git commit -m "Publish archival site, simulated verdict, syntheses, and 784 extracted texts"
    if ($LASTEXITCODE -ne 0) { throw "git commit failed." }
}

git push -u origin $Branch
if ($LASTEXITCODE -ne 0) { throw "git push failed." }

Write-Host "=== 5. Enabling GitHub Pages (GitHub Actions workflow) ===" -ForegroundColor Cyan
gh api -X POST "repos/$Repo/pages" -f build_type=workflow 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    gh api -X PUT "repos/$Repo/pages" -f build_type=workflow 2>$null | Out-Null
}

if (-not $SkipReleases) {
    Write-Host "=== 6. Creating 6 GitHub Releases & uploading 784 official PDFs ===" -ForegroundColor Cyan
    python (Join-Path $Root "scripts\upload_github_releases.py") --repo $Repo
    if ($LASTEXITCODE -ne 0) { throw "upload_github_releases.py failed." }
}

$owner, $repoName = $Repo.Split("/")
Write-Host "`nDONE!" -ForegroundColor Green
Write-Host "GitHub Repo:   https://github.com/$Repo"
Write-Host "GitHub Pages:  https://$owner.github.io/$repoName/"
Write-Host "Releases Hub:  https://github.com/$Repo/releases"
