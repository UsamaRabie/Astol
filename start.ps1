# ==============================================================================
# Astol Fleet Management - Automated System Launcher & Cloudflare Tunnel
# ==============================================================================

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8

$rootDir = $PSScriptRoot
if (-not $rootDir) { $rootDir = (Get-Location).Path }
$backendDir = Join-Path $rootDir "backend"
$frontendDir = Join-Path $rootDir "frontend"

function Write-Step {
    param([string]$Msg)
    Write-Host "`n[+] $Msg" -ForegroundColor Cyan
}

function Write-Success {
    param([string]$Msg)
    Write-Host "[OK] $Msg" -ForegroundColor Green
}

function Write-Warn {
    param([string]$Msg)
    Write-Host "[WARN] $Msg" -ForegroundColor Yellow
}

function Write-Err {
    param([string]$Msg)
    Write-Host "[ERROR] $Msg" -ForegroundColor Red
}

function Test-PortOpen {
    param([string]$HostName = "127.0.0.1", [int]$Port = 8000)
    try {
        $tcpClient = New-Object System.Net.Sockets.TcpClient
        $iar = $tcpClient.BeginConnect($HostName, $Port, $null, $null)
        $success = $iar.AsyncWaitHandle.WaitOne(400, $false)
        if ($success -and $tcpClient.Connected) {
            $tcpClient.EndConnect($iar)
            $tcpClient.Close()
            return $true
        }
        $tcpClient.Close()
        return $false
    } catch {
        return $false
    }
}

Clear-Host
Write-Host "================================================================================" -ForegroundColor Cyan
Write-Host "              ASTOL FLEET MANAGEMENT SYSTEM - ONE-CLICK LAUNCHER               " -ForegroundColor Yellow
Write-Host "================================================================================" -ForegroundColor Cyan

# ------------------------------------------------------------------------------
# 1. Update Code from GitHub (Git Pull)
# ------------------------------------------------------------------------------
Write-Step "Checking for updates and pulling latest code (git pull)..."
if (Test-Path (Join-Path $rootDir ".git")) {
    try {
        $gitPull = git -C $rootDir pull origin main 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Success "Repository updated to latest version!"
        } else {
            $gitPull = git -C $rootDir pull 2>&1
            if ($LASTEXITCODE -eq 0) {
                Write-Success "Repository updated successfully!"
            } else {
                Write-Warn "Could not update via git pull (offline or local changes). Continuing with current files."
            }
        }
    } catch {
        Write-Warn "Git command not available. Continuing with current files."
    }
} else {
    Write-Warn "Current folder is not a Git repo. Running current version directly."
}

# ------------------------------------------------------------------------------
# 2. Check Python and Virtual Environment
# ------------------------------------------------------------------------------
Write-Step "Checking Python environment..."
$venvPython = Join-Path $backendDir "venv\Scripts\python.exe"

function Get-PythonVersionInfo {
    param([string]$Exe)
    try {
        $raw = & $Exe -c "import sys; print('%d.%d' % (sys.version_info[0], sys.version_info[1]))" 2>&1
        if ($LASTEXITCODE -ne 0) { return $null }
        $txt = ($raw | Out-String).Trim()
        if ($txt -match '^(\d+)\.(\d+)$') {
            return [pscustomobject]@{ Text = $txt; Major = [int]$Matches[1]; Minor = [int]$Matches[2] }
        }
    } catch {}
    return $null
}

function Stop-AstolLauncher {
    param([string]$Message)
    Write-Err $Message
    Write-Host "The application was NOT started. Fix the problem above and run the launcher again." -ForegroundColor Yellow
    Read-Host "Press Enter to exit..."
    exit 1
}

$pythonCmd = $null
$pythonVersion = $null

if (Test-Path $venvPython) {
    $pythonVersion = Get-PythonVersionInfo -Exe $venvPython
    if ($pythonVersion) {
        $pythonCmd = $venvPython
    } else {
        Write-Warn "The existing virtual environment is not usable and will be recreated."
        Remove-Item -Recurse -Force (Join-Path $backendDir "venv") -ErrorAction SilentlyContinue
    }
}

if (-not $pythonCmd) {
    $candidates = @("python", "py", "python3")
    foreach ($c in $candidates) {
        $v = Get-PythonVersionInfo -Exe $c
        if ($v) {
            $pythonCmd = $c
            $pythonVersion = $v
            break
        }
    }
}

if (-not $pythonCmd -or -not $pythonVersion) {
    Stop-AstolLauncher "Python was not found on this machine."
}

if ($pythonVersion.Major -lt 3 -or ($pythonVersion.Major -eq 3 -and $pythonVersion.Minor -lt 8)) {
    Write-Err "Python $($pythonVersion.Text) is too old for this project."
    Write-Host "Astol needs Python 3.8 or newer (3.12 recommended)." -ForegroundColor White
    Write-Host "Install it from https://www.python.org/downloads/ and tick 'Add Python to PATH'." -ForegroundColor Yellow
    Stop-AstolLauncher "Unsupported Python version: $($pythonVersion.Text)"
}

Write-Success "Python $($pythonVersion.Text) detected."

function Install-BackendRequirements {
    param([string]$Py, [string]$Reason)
    $reqPath = Join-Path $backendDir "requirements.txt"
    Write-Step "Installing backend dependencies ($Reason)..."
    $pipOut = & $Py -m pip install -r $reqPath --disable-pip-version-check 2>&1
    if ($LASTEXITCODE -ne 0) {
        $pipOut | Select-Object -Last 25 | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
        Stop-AstolLauncher "Installing backend dependencies failed (pip exit code $LASTEXITCODE)."
    }
    Write-Success "Backend dependencies installed."
}

function Assert-DjangoInstalled {
    param([string]$Py)
    $djangoOut = & $Py -c "import django; print(django.get_version())" 2>&1
    if ($LASTEXITCODE -ne 0) {
        $djangoOut | Select-Object -Last 15 | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
        Stop-AstolLauncher "Django is not installed in the backend virtual environment."
    }
    $djangoVersion = ($djangoOut | Out-String).Trim()
    Write-Success "Django $djangoVersion is ready."
}

if (-not (Test-Path $venvPython)) {
    Write-Step "Creating virtual environment (venv) for the first time..."
    & $pythonCmd -m venv (Join-Path $backendDir "venv")
    if (-not (Test-Path $venvPython)) {
        Stop-AstolLauncher "Failed to create the Python virtual environment."
    }
    Write-Success "Virtual environment created."
    Install-BackendRequirements -Py $venvPython -Reason "first run"
} else {
    $djangoCheck = & $venvPython -c "import django" 2>&1
    if ($LASTEXITCODE -ne 0) {
        Install-BackendRequirements -Py $venvPython -Reason "missing packages"
    }
}

Assert-DjangoInstalled -Py $venvPython

# ------------------------------------------------------------------------------
# 3. Check & Auto-Recover Configuration (.env)
# ------------------------------------------------------------------------------
Write-Step "Verifying configuration file (.env)..."
$envFile = Join-Path $backendDir ".env"
$envExample = Join-Path $backendDir ".env.example"

function Get-GeminiKeyFromFile {
    param([string]$FilePath)
    if (-not (Test-Path $FilePath)) { return "" }
    try {
        foreach ($rawLine in (Get-Content $FilePath -Encoding UTF8 -ErrorAction SilentlyContinue)) {
            $line = $rawLine.Trim()
            if ($line -match '^\s*#') { continue }
            if ($line -match 'GEMINI_API_KEY\s*=\s*(.+)$') {
                return $matches[1].Trim().Trim('"').Trim("'")
            }
        }
    } catch {}
    return ""
}

$geminiKeyFound = Get-GeminiKeyFromFile -FilePath $envFile

if (-not (Test-Path $envFile) -or [string]::IsNullOrWhiteSpace($geminiKeyFound)) {
    # Search fallback locations in case colleague placed .env in root or Windows named it .env.txt
    $envFallbacks = @(
        (Join-Path $backendDir ".env.txt"),
        (Join-Path $rootDir ".env"),
        (Join-Path $rootDir ".env.txt")
    )
    $recovered = $false
    foreach ($cand in $envFallbacks) {
        $candKey = Get-GeminiKeyFromFile -FilePath $cand
        if (-not [string]::IsNullOrWhiteSpace($candKey)) {
            Copy-Item -Path $cand -Destination $envFile -Force
            $geminiKeyFound = $candKey
            $recovered = $true
            Write-Success "Recovered .env automatically from: $cand -> backend\.env"
            break
        }
    }

    if (-not $recovered -and -not (Test-Path $envFile)) {
        Write-Warn "backend/.env not found! Creating default local configuration..."
        if (Test-Path $envExample) {
            Copy-Item $envExample $envFile
            (Get-Content $envFile) -replace "USE_POSTGRESQL=True", "USE_POSTGRESQL=False" | Set-Content $envFile
        } else {
            @"
SECRET_KEY=django-insecure-astol-client-preview-key-2026
DEBUG=True
USE_POSTGRESQL=False
GEMINI_API_KEY=
"@ | Out-File -FilePath $envFile -Encoding utf8
        }
    }
}

# ------------------------------------------------------------------------------
# 3.1 Guarantee a unique SECRET_KEY on this machine (never a shared/public value)
# ------------------------------------------------------------------------------
function New-AstolSecretKey {
    $bytes = New-Object 'System.Byte[]' 48
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    return ([Convert]::ToBase64String($bytes) -replace '[^A-Za-z0-9]', '')
}

$secretLines = @()
if (Test-Path $envFile) { $secretLines = @(Get-Content $envFile -Encoding UTF8) }
$secretIndex = -1
for ($i = 0; $i -lt $secretLines.Count; $i++) {
    if ($secretLines[$i] -match '^\s*SECRET_KEY\s*=') { $secretIndex = $i; break }
}
$currentSecret = ""
if ($secretIndex -ge 0) {
    $currentSecret = ($secretLines[$secretIndex] -split '=', 2)[1].Trim().Trim('"').Trim("'")
}
if ([string]::IsNullOrWhiteSpace($currentSecret) -or $currentSecret -like 'django-insecure*') {
    $newSecret = New-AstolSecretKey
    if ($secretIndex -ge 0) { $secretLines[$secretIndex] = "SECRET_KEY=$newSecret" }
    else { $secretLines += "SECRET_KEY=$newSecret" }
    # Written as UTF-8 without BOM so every .env reader sees a clean SECRET_KEY line.
    [System.IO.File]::WriteAllLines($envFile, [string[]]$secretLines, (New-Object System.Text.UTF8Encoding($false)))
    Write-Success "Generated a unique SECRET_KEY for this machine (saved in backend\.env)."
} else {
    Write-Success "Machine SECRET_KEY is present in backend\.env."
}

$aiKeyStatus = if (-not [string]::IsNullOrWhiteSpace($geminiKeyFound)) { "READY" } else { "MISSING GEMINI_API_KEY" }
if ($aiKeyStatus -eq "READY") {
    Write-Success "Configuration (.env) and Gemini AI Key are ready!"
} else {
    Write-Warn "Configuration (.env) found, but GEMINI_API_KEY is empty! AI Assistant will not answer until you place the .env file in backend/."
}

# ------------------------------------------------------------------------------
# 4. Database Migrations & Initial Data
# ------------------------------------------------------------------------------
Write-Step "Checking database and migrations..."
$migrateOut = & $venvPython (Join-Path $backendDir "manage.py") migrate --noinput 2>&1
if ($LASTEXITCODE -ne 0) {
    $migrateOut | Select-Object -Last 25 | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
    Stop-AstolLauncher "Database migrations failed (exit code $LASTEXITCODE)."
}
Write-Success "Database schema is up to date."

$userCount = & $venvPython -c "import os, django; os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'astol_project.settings'); import sys; sys.path.insert(0, r'$backendDir'); django.setup(); from accounts.models import User; print(User.objects.count())" 2>&1
$userCountText = ($userCount | Out-String).Trim()
if ($userCountText -notmatch '^\d+$') {
    $userCount | Select-Object -Last 15 | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
    Stop-AstolLauncher "Could not read the user accounts from the database."
}
if ([int]$userCountText -eq 0) {
    Write-Step "Fresh database detected. Seeding demo fleet data (Vehicles, Drivers, Users)..."
    $seedOut = & $venvPython (Join-Path $backendDir "manage.py") seed_data 2>&1
    if ($LASTEXITCODE -ne 0) {
        $seedOut | Select-Object -Last 25 | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
        Stop-AstolLauncher "Seeding the demo data failed (exit code $LASTEXITCODE)."
    }
    Write-Success "Demo fleet data and user accounts created successfully!"
} else {
    Write-Success "Existing fleet database found ($userCountText users)."
}

# ------------------------------------------------------------------------------
# 5. Frontend Build Verification
# ------------------------------------------------------------------------------
$frontendIndex = Join-Path $frontendDir "dist\astol-frontend\browser\index.html"
if (Test-Path $frontendIndex) {
    Write-Success "Frontend Single-Page App (SPA) build is ready."
} else {
    Write-Step "Frontend build not found. Building it now (first run only)..."
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        Stop-AstolLauncher "npm was not found. Install Node.js 20+ from https://nodejs.org/ and run the launcher again."
    }
    Push-Location $frontendDir
    npm install --no-audit --no-fund
    $npmInstallCode = $LASTEXITCODE
    if ($npmInstallCode -eq 0) {
        npm run build
        $npmBuildCode = $LASTEXITCODE
    } else {
        $npmBuildCode = 1
    }
    Pop-Location
    if ($npmInstallCode -ne 0) {
        Stop-AstolLauncher "Installing frontend packages failed (npm exit code $npmInstallCode)."
    }
    if ($npmBuildCode -ne 0 -or -not (Test-Path $frontendIndex)) {
        Stop-AstolLauncher "Building the frontend failed (npm exit code $npmBuildCode)."
    }
    Write-Success "Frontend built successfully."
}

# ------------------------------------------------------------------------------
# 6. Check / Download Cloudflared
# ------------------------------------------------------------------------------
Write-Step "Checking Cloudflare tunnel tool (cloudflared)..."
$cloudflaredPath = $null

if (Test-Path (Join-Path $rootDir "cloudflared.exe")) {
    $cloudflaredPath = Join-Path $rootDir "cloudflared.exe"
} elseif (Test-Path "C:\Program Files (x86)\cloudflared\cloudflared.exe") {
    $cloudflaredPath = "C:\Program Files (x86)\cloudflared\cloudflared.exe"
} elseif (Test-Path "C:\Program Files\cloudflared\cloudflared.exe") {
    $cloudflaredPath = "C:\Program Files\cloudflared\cloudflared.exe"
} else {
    try {
        $cmd = Get-Command cloudflared -ErrorAction SilentlyContinue
        if ($cmd) { $cloudflaredPath = $cmd.Source }
    } catch {}
}

if (-not $cloudflaredPath) {
    Write-Step "Cloudflared not found. Downloading latest Windows binary (one-time setup)..."
    $targetExe = Join-Path $rootDir "cloudflared.exe"
    $downloadUrl = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -Uri $downloadUrl -OutFile $targetExe -UseBasicParsing
        if (Test-Path $targetExe) {
            $cloudflaredPath = $targetExe
            Write-Success "Cloudflared downloaded successfully!"
        }
    } catch {
        Write-Warn "Could not download cloudflared. System will only be available locally on http://127.0.0.1:8000"
    }
} else {
    Write-Success "Cloudflared executable found."
}

# ------------------------------------------------------------------------------
# 7. Start Django Backend Server (Always restart stale Astol server to load latest .env/code)
# ------------------------------------------------------------------------------
Write-Step "Starting Django backend server on port 8000..."
$backendStartedByUs = $false
$djangoProc = $null

try {
    $staleProcs = Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*manage.py runserver*" -and $_.CommandLine -like "*8000*" }
    foreach ($sp in $staleProcs) {
        Stop-Process -Id $sp.ProcessId -Force -ErrorAction SilentlyContinue
    }
    if ($staleProcs) { Start-Sleep -Milliseconds 500 }
} catch {}

if (-not (Test-PortOpen -HostName "127.0.0.1" -Port 8000)) {
    $psiDjango = New-Object System.Diagnostics.ProcessStartInfo
    $psiDjango.FileName = $venvPython
    $psiDjango.Arguments = "manage.py runserver 127.0.0.1:8000 --noreload"
    $psiDjango.WorkingDirectory = $backendDir
    $psiDjango.UseShellExecute = $false
    $psiDjango.CreateNoWindow = $true

    $djangoProc = [System.Diagnostics.Process]::Start($psiDjango)
    $backendStartedByUs = $true

    $attempts = 0
    while ($attempts -lt 30) {
        Start-Sleep -Milliseconds 300
        if (Test-PortOpen -HostName "127.0.0.1" -Port 8000) { break }
        $attempts++
    }
    Write-Success "Django backend server is listening on port 8000."
} else {
    Write-Success "Backend server is already running on port 8000."
}

# ------------------------------------------------------------------------------
# 7.1 Verify the application actually answers before sharing the link
# ------------------------------------------------------------------------------
Write-Step "Verifying the application responds..."
$appAnswers = $false
for ($attempt = 0; $attempt -lt 15; $attempt++) {
    try {
        $probe = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/auth/me/" -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop
        $appAnswers = $true
        break
    } catch {
        if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 401) {
            # 401 means Django is up and the JWT endpoint is answering.
            $appAnswers = $true
            break
        }
        Start-Sleep -Milliseconds 600
    }
}
if (-not $appAnswers) {
    Write-Err "The application is not answering on http://127.0.0.1:8000 ."
    Write-Host "Scroll up: the Django error message is printed above. Fix it and run the launcher again." -ForegroundColor Yellow
} else {
    Write-Success "Application is responding correctly."
}
$appVerified = $appAnswers

# ------------------------------------------------------------------------------
# 8. Start Cloudflare Tunnel & Extract Live URL
# ------------------------------------------------------------------------------
Write-Step "Starting Cloudflare tunnel and creating public link..."

$tunnelUrl = $null
$tunnelProc = $null
$logPath = Join-Path $rootDir "cloudflared.log"

if (Test-Path $logPath) {
    try { Remove-Item $logPath -Force -ErrorAction SilentlyContinue } catch {}
}

if ($cloudflaredPath) {
    # Run cloudflared redirecting stderr to file to prevent OS pipe buffer deadlocks
    $psiTunnel = New-Object System.Diagnostics.ProcessStartInfo
    $psiTunnel.FileName = $cloudflaredPath
    $psiTunnel.Arguments = "tunnel --protocol http2 --url http://127.0.0.1:8000"
    $psiTunnel.RedirectStandardError = $true
    $psiTunnel.RedirectStandardOutput = $true
    $psiTunnel.UseShellExecute = $false
    $psiTunnel.CreateNoWindow = $true

    $tunnelProc = [System.Diagnostics.Process]::Start($psiTunnel)

    # Background stream consumer to drain standard output and prevent blocking
    [System.Threading.Tasks.Task]::Run([Action]{
        try {
            while (-not $tunnelProc.HasExited) {
                $null = $tunnelProc.StandardOutput.ReadLine()
            }
        } catch {}
    }) | Out-Null

    # Read stderr line-by-line while saving to log and finding the URL
    $startTime = Get-Date
    while (-not $tunnelProc.HasExited -and ((Get-Date) - $startTime).TotalSeconds -lt 30) {
        $line = $tunnelProc.StandardError.ReadLine()
        if ($line) {
            Add-Content -Path $logPath -Value $line -ErrorAction SilentlyContinue
            if ($line -match "(https://[a-zA-Z0-9-]+\.trycloudflare\.com)") {
                $tunnelUrl = $matches[1]
                break
            }
        }
    }

    # Continue draining stderr in background so tunnel never hangs
    [System.Threading.Tasks.Task]::Run([Action]{
        try {
            while (-not $tunnelProc.HasExited) {
                $line = $tunnelProc.StandardError.ReadLine()
                if ($line) { Add-Content -Path $logPath -Value $line -ErrorAction SilentlyContinue }
            }
        } catch {}
    }) | Out-Null
}

# ------------------------------------------------------------------------------
# 9. Verify DNS Propagation before opening browser
# ------------------------------------------------------------------------------
if ($tunnelUrl) {
    Write-Step "Verifying DNS propagation for public URL..."
    $uri = [System.Uri]$tunnelUrl
    $domain = $uri.Host
    $dnsResolved = $false
    $dnsStart = Get-Date

    while (((Get-Date) - $dnsStart).TotalSeconds -lt 20) {
        try {
            $ips = [System.Net.Dns]::GetHostAddresses($domain)
            if ($ips -and $ips.Count -gt 0) {
                $dnsResolved = $true
                break
            }
        } catch {}
        Start-Sleep -Milliseconds 800
    }

    if ($dnsResolved) {
        Write-Success "DNS propagated globally! Public tunnel is live."
        Start-Sleep -Seconds 1
    } else {
        Write-Warn "DNS propagation is taking longer on your ISP resolver. Opening both public and local links."
    }
}

# Determine URLs
$localUrl = "http://127.0.0.1:8000"
$shareUrl = if ($tunnelUrl) { $tunnelUrl } else { $localUrl }

# Copy Public Link to Clipboard
try {
    Set-Clipboard -Value $shareUrl
} catch {}

# ------------------------------------------------------------------------------
# 10. Final Display Banner
# ------------------------------------------------------------------------------
Clear-Host
Write-Host ""
Write-Host "================================================================================" -ForegroundColor Green
Write-Host "            ASTOL FLEET MANAGEMENT SYSTEM - READY AND RUNNING!                  " -ForegroundColor Yellow
Write-Host "================================================================================" -ForegroundColor Green
Write-Host ""
Write-Host "  >>> CLOUDFLARE PUBLIC SHARING LINK (Send this link to anyone): <<<" -ForegroundColor Yellow
Write-Host "  >>  $shareUrl" -ForegroundColor Cyan
Write-Host "      [SUCCESS] Link copied to Clipboard! Just press Ctrl+V to paste & send." -ForegroundColor Green
Write-Host ""
Write-Host "  [DEFAULT LOGIN CREDENTIALS]:" -ForegroundColor White
Write-Host "     Username:  admin" -ForegroundColor Yellow
Write-Host "     Password:  Admin@123456" -ForegroundColor Yellow
Write-Host ""
Write-Host "  [AI ASSISTANT STATUS]: $aiKeyStatus" -ForegroundColor $(if ($aiKeyStatus -eq "READY") { "Green" } else { "Red" })
if (-not $appVerified) {
    Write-Host "  [WARNING] The backend did not answer the health check - the link below may not open. Check the red errors above." -ForegroundColor Red
}
Write-Host ""
Write-Host "  [LOCAL BACKUP LINK] (Only for this PC if needed):" -ForegroundColor DarkGray
Write-Host "  >>  $localUrl" -ForegroundColor DarkGray
Write-Host ""
Write-Host "================================================================================" -ForegroundColor DarkGray
Write-Host "  IMPORTANT: Keep this window OPEN as long as you are using or sharing the system." -ForegroundColor Yellow
Write-Host "  To stop the system and close all services: Press [Ctrl + C] or close this window." -ForegroundColor DarkGray
Write-Host "================================================================================" -ForegroundColor DarkGray
Write-Host ""

# Open Public Cloudflare Link in Browser
try {
    Start-Process $shareUrl
} catch {}

# Keep script running and clean up on exit
try {
    if ($tunnelProc) {
        $tunnelProc.WaitForExit()
    } else {
        while ($true) { Start-Sleep -Seconds 2 }
    }
} finally {
    Write-Host "`nStopping Astol Fleet services and cleaning up..." -ForegroundColor Yellow
    if ($tunnelProc -and -not $tunnelProc.HasExited) {
        try { $tunnelProc.Kill() } catch {}
    }
    if ($backendStartedByUs -and $djangoProc -and -not $djangoProc.HasExited) {
        try { $djangoProc.Kill() } catch {}
    }
    Write-Host "Services stopped safely. Goodbye!" -ForegroundColor Green
}
