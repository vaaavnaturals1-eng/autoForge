<#
.SYNOPSIS
    Installs AutoForge Windows Worker and n8n as scheduled tasks.

.DESCRIPTION
    Creates two Windows Task Scheduler tasks:
    1. AutoForge-n8n: Runs at user logon to start Docker Desktop and n8n container
    2. AutoForgeWindowsWorker: Runs daily at 8:00 AM IST to scrape LinkedIn and feed Neon DB

.PARAMETER ScheduleTime
    Time to run the worker daily (24-hour format). Default: "08:00" (8 AM IST).

.PARAMETER PythonPath
    Path to Python executable in the virtual environment. 
    Default: Auto-detects .venv/Scripts/python.exe in the repo root.

.PARAMETER RepoPath
    Path to the AutoForge repository. Default: Current directory.

.PARAMETER LogPath
    Path for Task Scheduler operational logs. Default: %LOCALAPPDATA%\AutoForge\Logs

.EXAMPLE
    .\scripts\install_windows_worker.ps1

.EXAMPLE
    .\scripts\install_windows_worker.ps1 -ScheduleTime "07:30" -PythonPath "C:\Python312\python.exe"

.NOTES
    - Requires Administrator privileges to register the scheduled task.
    - Docker Desktop must be installed and configured to start on login.
    - The n8n task runs at user logon with highest privileges.
    - Configure Windows power settings to prevent sleep during scheduled time.
#>

param(
    [Parameter(Mandatory=$false)]
    [string]$ScheduleTime = "08:00",
    
    [Parameter(Mandatory=$false)]
    [string]$PythonPath = "",
    
    [Parameter(Mandatory=$false)]
    [string]$RepoPath = "",
    
    [Parameter(Mandatory=$false)]
    [string]$LogPath = ""
)

# Require admin
if (-NOT ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Error "This script requires Administrator privileges. Please run PowerShell as Administrator."
    exit 1
}

# Determine paths
if (-not $RepoPath) {
    $RepoPath = (Get-Location).Path
}
$RepoPath = Resolve-Path $RepoPath

if (-not $PythonPath) {
    $PythonPath = Join-Path $RepoPath ".venv\Scripts\python.exe"
    if (-not (Test-Path $PythonPath)) {
        Write-Error "Python not found at $PythonPath. Specify -PythonPath parameter."
        exit 1
    }
}

if (-not $LogPath) {
    $LogPath = Join-Path $env:LOCALAPPDATA "AutoForge\Logs"
}

$WorkerScript = Join-Path $RepoPath "worker\windows_worker.py"
if (-not (Test-Path $WorkerScript)) {
    Write-Error "Worker script not found at $WorkerScript"
    exit 1
}

$ComposeFile = Join-Path $RepoPath "docker-compose.yml"
if (-not (Test-Path $ComposeFile)) {
    Write-Error "docker-compose.yml not found at $ComposeFile"
    exit 1
}

# Create log directory
New-Item -ItemType Directory -Force -Path $LogPath | Out-Null

# ============================================================================
# Task 1: AutoForge-n8n (runs at logon to start Docker Desktop and n8n)
# ============================================================================
$N8nTaskName = "AutoForge-n8n"
$N8nTaskDescription = "AutoForge n8n - Starts Docker Desktop and n8n container at user logon"

# Action: Start Docker Desktop (if not running) then docker compose up -d n8n
$N8nScriptBlock = @"
$ErrorActionPreference = 'Stop'
# Ensure Docker Desktop is running
$dockerProcess = Get-Process -Name 'Docker Desktop' -ErrorAction SilentlyContinue
if (-not $dockerProcess) {
    Write-Host "Starting Docker Desktop..."
    Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe" -WindowStyle Hidden
    # Wait for Docker to be ready
    $timeout = 120
    $elapsed = 0
    while ($elapsed -lt $timeout) {
        try {
            docker version --format '{{.Server.Version}}' 2>$null
            if ($LASTEXITCODE -eq 0) { break }
        } catch { }
        Start-Sleep -Seconds 5
        $elapsed += 5
    }
}
# Start n8n via docker compose
cd $RepoPath
docker compose up -d n8n
Write-Host "n8n started successfully"
"@

$N8nTaskAction = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -Command $N8nScriptBlock" -WorkingDirectory $RepoPath
$N8nTaskTrigger = New-ScheduledTaskTrigger -AtLogOn
$N8nTaskSettings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -MultipleInstancesPolicy IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1)

$N8nTaskPrincipal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Highest

# ============================================================================
# Task 2: AutoForgeWindowsWorker (runs daily at 8 AM IST)
# ============================================================================
$WorkerTaskName = "AutoForgeWindowsWorker"
$WorkerTaskDescription = "AutoForge LinkedIn Scraping Worker - Runs daily to discover jobs and feed Neon DB"

if (-not $PythonPath) {
    $PythonPath = Join-Path $RepoPath ".venv\Scripts\python.exe"
    if (-not (Test-Path $PythonPath)) {
        Write-Error "Python not found at $PythonPath. Specify -PythonPath parameter."
        exit 1
    }
}

$WorkerTaskAction = New-ScheduledTaskAction -Execute $PythonPath -Argument "`"$WorkerScript`"" -WorkingDirectory $RepoPath
$WorkerTaskTrigger = New-ScheduledTaskTrigger -Daily -At $ScheduleTime
$WorkerTaskSettings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -RunOnlyIfNetworkAvailable `
    -MultipleInstancesPolicy IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 10)

$WorkerTaskPrincipal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest

# Register tasks
try {
    # Remove existing tasks if present
    foreach ($taskName in @($N8nTaskName, $WorkerTaskName)) {
        if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
            Write-Host "Removed existing task: $taskName"
        }
    }

    Register-ScheduledTask `
        -TaskName $N8nTaskName `
        -Description $N8nTaskDescription `
        -Action $N8nTaskAction `
        -Trigger $N8nTaskTrigger `
        -Settings $N8nTaskSettings `
        -Principal $N8nTaskPrincipal `
        -Force

    Register-ScheduledTask `
        -TaskName $WorkerTaskName `
        -Description $WorkerTaskDescription `
        -Action $WorkerTaskAction `
        -Trigger $WorkerTaskTrigger `
        -Settings $WorkerTaskSettings `
        -Principal $WorkerTaskPrincipal `
        -Force

    Write-Host "✅ Successfully installed AutoForge tasks:"
    Write-Host "   1. $N8nTaskName - Runs at user logon (starts Docker Desktop + n8n)"
    Write-Host "   2. $WorkerTaskName - Runs daily at $ScheduleTime (scrapes LinkedIn)"
    Write-Host ""
    Write-Host "Configuration:"
    Write-Host "   Repo: $RepoPath"
    Write-Host "   Python: $PythonPath"
    Write-Host "   Worker Script: $WorkerScript"
    Write-Host "   Docker Compose: $ComposeFile"
    Write-Host "   Logs: $LogPath"
    Write-Host ""
    Write-Host "To test n8n startup manually:"
    Write-Host "  Start-ScheduledTask -TaskName $N8nTaskName"
    Write-Host ""
    Write-Host "To test worker manually:"
    Write-Host "  Start-ScheduledTask -TaskName $WorkerTaskName"
    Write-Host ""
    Write-Host "To view task history:"
    Write-Host "  Get-ScheduledTaskInfo -TaskName $N8nTaskName"
    Write-Host "  Get-ScheduledTaskInfo -TaskName $WorkerTaskName"
    Write-Host ""
    Write-Host "⚠️  IMPORTANT: Configure Windows Power Settings:"
    Write-Host "   - Prevent sleep during scheduled time"
    Write-Host "   - Or enable 'Wake the computer to run this task' in task conditions"
    Write-Host ""
    Write-Host "⚠️  Ensure Docker Desktop is set to 'Start Docker Desktop when you log in' (Settings > General)"

} catch {
    Write-Error "Failed to register scheduled task: $_"
    exit 1
}