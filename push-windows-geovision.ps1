<#
  push-windows-geovision.ps1

  Publishes the CURRENT working state of the Windows GeoVision demo to

      https://github.com/harshithastem2303-eng/GeoVisionAI.git
      branch: windows-geovision

  as a fresh ORPHAN branch containing source code only.

  SAFETY - what this script does NOT do:
    * never runs reset, revert, pull, rebase, merge, stash, clean or checkout
    * never modifies your working tree - not one file is written or restored
    * never modifies .git/index - it builds the commit in a TEMPORARY index
    * never force-pushes, and aborts if the remote branch already exists
    * never touches main or feature/wastraq-worker-tracking
    * commits only the explicit allow-list of paths in $Paths below

  Because it uses a temporary index, your uncommitted STEP 1 / RFID / WASTRAQ /
  evidence work stays exactly as it is on feature/wastraq-worker-tracking, while
  a clean copy of that same working state is pushed to the new branch.

  Run from a normal PowerShell window (not as admin).
#>

$Repo         = 'C:\Users\ryura\OneDrive\Desktop\GeoVision'
$RemoteName   = 'geovisionai'
$RemoteUrl    = 'https://github.com/harshithastem2303-eng/GeoVisionAI.git'
$TargetBranch = 'windows-geovision'

$ErrorActionPreference = 'Continue'

function Fail($msg) { Write-Host ""; Write-Host "ABORTED: $msg" -ForegroundColor Red; Cleanup; exit 1 }
function Cleanup {
    if ($env:GIT_INDEX_FILE) {
        $p = $env:GIT_INDEX_FILE
        Remove-Item Env:\GIT_INDEX_FILE -ErrorAction SilentlyContinue
        if (Test-Path $p) { Remove-Item $p -Force -ErrorAction SilentlyContinue }
    }
}
function Head($t) { Write-Host ""; Write-Host "=== $t ===" -ForegroundColor Cyan }

Set-Location $Repo

# ---------------------------------------------------------------- 1. INSPECT
Head "1. git status"
git status
Head "1b. git branch -vv"
git branch -vv
Head "1c. git remote -v"
git remote -v
Head "1d. git log --oneline --decorate --graph --all -15"
git log --oneline --decorate --graph --all --max-count=15

$startBranch = (git rev-parse --abbrev-ref HEAD).Trim()
$startHead   = (git rev-parse HEAD).Trim()
Write-Host ""
Write-Host "Starting branch : $startBranch"
Write-Host "Starting HEAD   : $startHead"

# ------------------------------------------------- 2. IGNORE / EXCLUSION CHECK
Head "2. Confirming private + generated paths are ignored"
$mustIgnore = @(
    'backend/.env', '.env',
    'frontend/.env.local',
    'backend/evidence_clips/', 'evidence_clips/',
    'backend/dataset/', 'backend/person_crops/',
    'backend/captured_frames/', 'backend/runs/',
    'backend/models/', 'backend/weights/',
    '.venv/', 'backend/venv/', 'frontend/node_modules/', 'frontend/dist/',
    'yolo11n.pt', 'backend/yolo11n.pt'
)
foreach ($p in $mustIgnore) {
    git check-ignore -q -- $p
    if ($LASTEXITCODE -eq 0) { Write-Host ("  IGNORED   {0}" -f $p) -ForegroundColor Green }
    else                     { Write-Host ("  NOT IGNORED  {0}   <-- review" -f $p) -ForegroundColor Yellow }
}

# ------------------------------------------------------------- 3. LOCAL BRANCH
git show-ref --verify --quiet "refs/heads/$TargetBranch"
if ($LASTEXITCODE -eq 0) { Fail "local branch '$TargetBranch' already exists. Inspect it, then delete or rename it before re-running." }

# ------------------------------------------------------------------ 4. REMOTE
Head "4. Remote '$RemoteName'"
$existing = (git remote get-url $RemoteName 2>$null)
if ($LASTEXITCODE -ne 0) {
    git remote add $RemoteName $RemoteUrl
    if ($LASTEXITCODE -ne 0) { Fail "could not add remote '$RemoteName'." }
    Write-Host "  added $RemoteName -> $RemoteUrl"
} elseif ($existing.Trim() -ne $RemoteUrl) {
    Fail "remote '$RemoteName' already points at '$($existing.Trim())', not '$RemoteUrl'. Resolve manually."
} else {
    Write-Host "  already present -> $RemoteUrl"
}

Head "5. git fetch $RemoteName"
git fetch $RemoteName
if ($LASTEXITCODE -ne 0) { Fail "fetch failed - check network / GitHub credentials / repo access." }

git rev-parse --verify --quiet "refs/remotes/$RemoteName/$TargetBranch" > $null
if ($LASTEXITCODE -eq 0) {
    Fail "$RemoteName/$TargetBranch already exists on the remote. This script only creates a NEW branch and will not force-push over an existing one."
}
Write-Host "  ok - $RemoteName/$TargetBranch does not exist yet"

# ------------------------------------------- 6. BUILD COMMIT IN TEMPORARY INDEX
$Paths = @(
    'README.md'
    '.gitignore'
    'docs/WASTRAQ_INTEGRATION.md'

    'backend/.gitignore'
    'backend/.env.example'
    'backend/requirements.txt'
    'backend/app.py'
    'backend/camera.py'
    'backend/config.py'
    'backend/database.py'
    'backend/gps.py'
    'backend/legacy_property_match.py'
    'backend/prepare_normal_dataset.py'
    'backend/schemas.py'
    'backend/services.py'
    'backend/stream.py'
    'backend/test_gps.py'
    'backend/test_property.py'
    'backend/yolo_model.py'
    'backend/evidence'
    'backend/integration'
    'backend/location'
    'backend/routes'
    'backend/tests'
    'backend/vision'

    'frontend/.gitignore'
    'frontend/.env.example'
    'frontend/README.md'
    'frontend/eslint.config.js'
    'frontend/index.html'
    'frontend/package.json'
    'frontend/package-lock.json'
    'frontend/vite.config.js'
    'frontend/public'
    'frontend/src'
)

Head "6. Staging allow-list into a TEMPORARY index (working tree untouched)"
$env:GIT_INDEX_FILE = Join-Path $Repo '.git\wg-push-index.tmp'
if (Test-Path $env:GIT_INDEX_FILE) { Remove-Item $env:GIT_INDEX_FILE -Force }

git read-tree --empty
if ($LASTEXITCODE -ne 0) { Fail "could not initialise temporary index." }

git add -- $Paths
if ($LASTEXITCODE -ne 0) { Fail "git add failed." }

$staged = @(git ls-files)

# ------------------------------------------------------------- 7. SAFETY GATE
$forbidden = $staged | Where-Object {
    $_ -match '(^|/)\.env$' -or
    $_ -match '(^|/)\.env\.local$' -or
    $_ -match '(^|/)(person_crops|dataset|evidence_clips|captured_frames|runs|models|weights|__pycache__|node_modules|dist|venv|\.venv)/' -or
    $_ -match '\.(pt|onnx|pth|engine|mp4|avi|mov|mkv|jpg|jpeg|db|sqlite3?)$'
}
if ($forbidden) {
    Write-Host ""
    Write-Host "Forbidden paths reached the staged set:" -ForegroundColor Red
    $forbidden | ForEach-Object { Write-Host "   $_" -ForegroundColor Red }
    Fail "nothing was committed."
}

Head "7. Staged set - $($staged.Count) files"
$staged | Group-Object {
        $parts = $_ -split '/'
        if ($parts.Count -le 1) { '(repo root)' }
        elseif ($parts.Count -eq 2) { $parts[0] }
        else { $parts[0] + '/' + $parts[1] }
    } | Sort-Object Name | Format-Table @{n='files';e={$_.Count}}, Name -AutoSize
Write-Host "Full list:"
$staged | ForEach-Object { Write-Host "   $_" }

Write-Host ""
$ans = Read-Host "Create the commit and push to $RemoteName/$TargetBranch ? (yes/no)"
if ($ans -ne 'yes') { Fail "cancelled by user - no commit, no push." }

# ---------------------------------------------------------------- 8. COMMIT
$msg = @"
Windows GeoVision demo checkpoint - RealSense D455, YOLO tracking, RFID, WASTRAQ, evidence

Source-only snapshot of the working Windows demo, published as a standalone
branch for the GeoVisionAI repository.

Includes:
  - RealSense D455 camera integration and depth-based positioning
  - YOLO person detection and track history
  - RFID binding, contextual matching and collector lock
  - episode registry and active episode mirror
  - WASTRAQ integration client, events and publisher
  - evidence buffering, clip store and serving routes
  - backend tests, frontend dashboard source, docs and .env examples

Excludes all generated and private artefacts: person crops, training images,
evidence clips, captured frames, model weights, virtualenvs and .env files.
"@

$tree = (git write-tree).Trim()
if ($LASTEXITCODE -ne 0 -or -not $tree) { Fail "git write-tree failed." }
$msgFile = Join-Path $env:TEMP 'wg-push-msg.txt'
Set-Content -Path $msgFile -Value $msg -Encoding UTF8
$commit = (git commit-tree $tree -F $msgFile).Trim()
Remove-Item $msgFile -Force -ErrorAction SilentlyContinue
if ($LASTEXITCODE -ne 0 -or -not $commit) { Fail "git commit-tree failed." }

git branch $TargetBranch $commit
if ($LASTEXITCODE -ne 0) { Fail "could not create branch $TargetBranch." }

Cleanup
Write-Host ""
Write-Host "Created $TargetBranch at $commit" -ForegroundColor Green

# ------------------------------------------------------------------ 9. PUSH
Head "9. git push $RemoteName ${TargetBranch}:${TargetBranch}"
git push $RemoteName "${TargetBranch}:${TargetBranch}"
if ($LASTEXITCODE -ne 0) {
    Write-Host "Push failed. The local branch $TargetBranch is kept so you can retry." -ForegroundColor Yellow
    exit 1
}

# ---------------------------------------------------------------- 10. VERIFY
Head "10a. git status  (must be identical to step 1)"
git status
Head "10b. git log --oneline -5   (current branch - unchanged)"
git log --oneline -5
Head "10c. git log --oneline -5 $TargetBranch"
git log --oneline -5 $TargetBranch
Head "10d. git ls-tree -r --name-only $TargetBranch | measure"
(git ls-tree -r --name-only $TargetBranch).Count
Head "10e. git remote -v"
git remote -v

$endBranch = (git rev-parse --abbrev-ref HEAD).Trim()
$endHead   = (git rev-parse HEAD).Trim()
Write-Host ""
if ($endBranch -eq $startBranch -and $endHead -eq $startHead) {
    Write-Host "Working branch unchanged: $endBranch @ $endHead" -ForegroundColor Green
} else {
    Write-Host "WARNING: branch/HEAD changed ($startBranch@$startHead -> $endBranch@$endHead)" -ForegroundColor Red
}
Write-Host ""
Write-Host "Done. Pushed $TargetBranch -> $RemoteUrl" -ForegroundColor Green
Write-Host "Commit: $commit"
